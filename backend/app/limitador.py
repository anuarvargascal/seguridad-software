"""Limitador de peticiones (rate limit) sobre la librería ``limits``.

Ventana deslizante (moving window): cada clave guarda las marcas de tiempo de
sus peticiones y cuenta solo las que caen dentro de la ventana.

Almacenamiento (config RATELIMIT_STORAGE_URI):

  memory://          Contador en el proceso. Sin servicios extra, pero cada
                     worker de gunicorn lleva su propia cuenta: con workers = 2
                     el límite efectivo es el doble, y se reinicia al reiniciar
                     el contenedor. Sirve para desarrollo y para demostrar el
                     control.

  redis://host:6379  Contador compartido entre procesos y réplicas, y persistente.
                     Es la opción correcta en producción; requiere agregar el
                     servicio redis al docker-compose.yml.

Las rutas internas del robot (``/api/internal/...``) y el chequeo de salud
(``/api/salud``) quedan exentas: el robot consulta cada segundo y el healthcheck
de Docker cada diez, así que limitarlas rompería la aplicación.
"""
from __future__ import annotations

import logging
import os
import re
import time

from flask import current_app, g, jsonify, request
from limits import parse
from limits.storage import storage_from_string
from limits.strategies import MovingWindowRateLimiter

registro = logging.getLogger(__name__)

# Rutas exentas del límite.
EXENTAS = (
    re.compile(r"^/api/salud$"),
    re.compile(r"^/api/internal/"),
)

# Reglas nombradas: nombre -> (límite, ventana en segundos, ¿clave por correo?).
# Los valores por defecto se sobrescriben desde config.py en iniciar().
REGLAS: dict[str, tuple[int, int, bool]] = {
    "login": (10, 300, True),
    "registro": (5, 3600, True),
    "importacion": (10, 3600, False),
    "escritura": (60, 60, False),
    "lectura": (240, 60, False),
}

_UNIDADES = {60: "minute", 3600: "hour", 86400: "day"}


def _texto_limite(limite: int, ventana: int) -> str:
    """Convierte (10, 300) en '10/5 minutes', el formato de ``limits.parse``."""
    if ventana in _UNIDADES:
        return f"{limite}/{_UNIDADES[ventana]}"
    if ventana % 60 == 0:
        return f"{limite}/{ventana // 60} minutes"
    return f"{limite}/{ventana} seconds"


def _exenta() -> bool:
    """Indica si la ruta actual no debe consumir cuota."""
    ruta = request.path or "/"
    return any(patron.match(ruta) for patron in EXENTAS)


def clave_ip() -> str:
    """IP del cliente.

    Detrás de nginx, X-Forwarded-For llega como "lo_que_mando_el_cliente, ip_real"
    porque nginx usa $proxy_add_x_forwarded_for. Se toma el ÚLTIMO elemento, que
    es el que agregó nuestro proxy. Tomar el primero permitiría a un atacante
    falsificar la cabecera y saltarse el límite.
    """
    if current_app.config.get("RATELIMIT_TRUST_PROXY"):
        reenviada = request.headers.get("X-Forwarded-For", "")
        partes = [parte.strip() for parte in reenviada.split(",") if parte.strip()]
        if partes:
            return partes[-1]
    return request.remote_addr or "desconocida"


def clave_email() -> str:
    """Correo de la petición, para frenar el rociado sobre una misma cuenta."""
    datos = request.get_json(silent=True) or {}
    email = datos.get("email") or request.form.get("email")
    if not email:
        return clave_ip()
    return str(email).strip().lower()[:190]


def clave_ip_y_email() -> str:
    """Clave compuesta: la IP y el correo cuentan por separado."""
    return f"{clave_ip()}|{clave_email()}"


# Almacenamiento y estrategia. Se crean al importar porque los decoradores de
# las rutas se aplican en tiempo de importación.
ALMACEN = storage_from_string(os.environ.get("RATELIMIT_STORAGE_URI", "memory://"))
ESTRATEGIA = MovingWindowRateLimiter(ALMACEN)
_ITEMS: dict[tuple[int, int], object] = {}


def _item(limite: int, ventana: int):
    """Objeto de límite reutilizable para (límite, ventana)."""
    clave = (limite, ventana)
    if clave not in _ITEMS:
        _ITEMS[clave] = parse(_texto_limite(limite, ventana))
    return _ITEMS[clave]


def _consumir(clave: str, limite: int, ventana: int) -> tuple[bool, int, int]:
    """Devuelve (permitido, restante, segundos_para_reinicio)."""
    item = _item(limite, ventana)
    permitido = ESTRATEGIA.hit(item, clave)
    estadisticas = ESTRATEGIA.get_window_stats(item, clave)
    reinicio = max(1, int(estadisticas.reset_time - time.time()) + 1)
    return permitido, max(0, int(estadisticas.remaining)), reinicio


def _evaluar(nombre: str) -> tuple[bool, int, int, int]:
    """Aplica la regla y devuelve (permitido, límite, restante, reinicio)."""
    limite, ventana, por_email = REGLAS[nombre]
    #En reglas por correo, la IP tiene un umbral mayor para que usuarios
    # legítimos detrás de la misma IP (NAT) no se bloqueen entre sí; la cuenta
    # conserva el límite estricto contra el rociado de contraseñas.
    limite_ip = limite * max(1, int(current_app.config.get("RATELIMIT_IP_MULTIPLICADOR", 5))) if por_email else limite
    claves = [(f"{nombre}:ip:{clave_ip()}", limite_ip)]
    if por_email:
        claves.append((f"{nombre}:email:{clave_email()}", limite))

    permitido = True
    restante_minimo = limite
    reinicio_maximo = ventana
    for clave, tope in claves:
        pasa, restante, reinicio = _consumir(clave, tope, ventana)
        permitido = permitido and pasa
        restante_minimo = min(restante_minimo, restante)
        reinicio_maximo = max(reinicio_maximo, reinicio)
    return permitido, limite, restante_minimo, reinicio_maximo


def limitar(nombre: str):
    """Marca la vista para que use la regla indicada en lugar de la genérica.

        @bp.post("/ingresar")
        @limitar("login")
        def ingresar(): ...
    """

    def decorador(vista):
        vista._regla_limite = nombre  # noqa: SLF001 - atributo propio
        return vista

    return decorador


def _regla_de_la_vista() -> str | None:
    """Nombre de la regla declarada con ``@limitar`` en la vista, si la hay."""
    vista = current_app.view_functions.get(request.endpoint or "")
    return getattr(vista, "_regla_limite", None)


def _regla_por_metodo() -> str:
    """Regla por defecto según el método: ``lectura`` o ``escritura``."""
    return "lectura" if request.method in ("GET", "HEAD", "OPTIONS") else "escritura"


def _leer_reglas_de_config(app) -> None:
    """Sobrescribe REGLAS con los valores de config.py, si están presentes."""
    pares = {
        "login": ("RATELIMIT_LOGIN_INTENTOS", "RATELIMIT_LOGIN_VENTANA", True),
        "registro": ("RATELIMIT_REGISTRO_INTENTOS", "RATELIMIT_REGISTRO_VENTANA", True),
        "importacion": ("RATELIMIT_IMPORTACION_PETICIONES", "RATELIMIT_IMPORTACION_VENTANA", False),
        "escritura": ("RATELIMIT_ESCRITURA_PETICIONES", "RATELIMIT_ESCRITURA_VENTANA", False),
        "lectura": ("RATELIMIT_LECTURA_PETICIONES", "RATELIMIT_LECTURA_VENTANA", False),
    }
    for nombre, (clave_limite, clave_ventana, por_email) in pares.items():
        limite = app.config.get(clave_limite)
        ventana = app.config.get(clave_ventana)
        if limite and ventana:
            REGLAS[nombre] = (int(limite), int(ventana), por_email)


def iniciar(app) -> None:
    """Registra el before_request y las cabeceras del límite."""

    _leer_reglas_de_config(app)

    @app.before_request
    def aplicar_limite():
        if not app.config.get("RATELIMIT_ACTIVO", True):
            return None
        if _exenta():
            return None

        nombre = _regla_de_la_vista() or _regla_por_metodo()
        if nombre not in REGLAS:
            return None

        permitido, limite, restante, reinicio = _evaluar(nombre)
        g.limite = {"regla": nombre, "limite": limite, "restante": restante, "reinicio": reinicio}
        if permitido:
            return None

        registro.warning("Rate limit excedido: regla=%s ip=%s ruta=%s", nombre, clave_ip(), request.path)
        respuesta = jsonify(error="Demasiadas peticiones. Intente de nuevo más tarde.")
        respuesta.status_code = 429
        respuesta.headers["Retry-After"] = str(reinicio)
        respuesta.headers["X-RateLimit-Limit"] = str(limite)
        respuesta.headers["X-RateLimit-Remaining"] = "0"
        respuesta.headers["X-RateLimit-Reset"] = str(reinicio)
        return respuesta

    @app.after_request
    def cabeceras_limite(respuesta):
        datos = g.get("limite")
        if datos:
            respuesta.headers["X-RateLimit-Limit"] = str(datos["limite"])
            respuesta.headers["X-RateLimit-Remaining"] = str(datos["restante"])
            respuesta.headers["X-RateLimit-Reset"] = str(datos["reinicio"])
        return respuesta