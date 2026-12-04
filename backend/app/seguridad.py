"""Utilidades de autenticación y autorización.

Reúne el hash de contraseñas, la validación del token del robot y los
decoradores de acceso que usan las vistas:

- ``login_requerido`` exige sesión válida,
- ``rol_requerido`` exige además uno de los roles indicados,
- ``propietario_o_rol`` deja pasar al dueño del recurso o a los roles dados.

La sesión guarda ``sv`` con el valor de ``cuentas.sesion_version``: si la cuenta
cambia de versión (por ejemplo al cerrar sesión o al suspenderla), las cookies
emitidas antes dejan de valer.
"""
import hmac
from functools import wraps

from flask import abort, current_app, session
from werkzeug.security import check_password_hash, generate_password_hash

from .db import consultar_uno


def hash_password(password: str) -> str:
    """Deriva el hash de una contraseña con scrypt."""
    return generate_password_hash(password, method="scrypt")


def verificar_password(password_hash: str, password: str) -> bool:
    """Comprueba una contraseña contra su hash en tiempo constante."""
    return check_password_hash(password_hash, password)


def token_valido(recibido: str | None) -> bool:
    """Compara el token del robot con ``WORKER_TOKEN`` sin filtrar tiempos.

    Devuelve ``False`` si la configuración no define el token esperado.
    """
    esperado = current_app.config.get("WORKER_TOKEN", "")
    if not esperado:
        return False
    return hmac.compare_digest(recibido or "", esperado)


def usuario_actual() -> dict | None:
    """Cuenta de la sesión, o ``None`` si no es válida.

    Invalida la sesión cuando la cuenta no existe, no está ``activo`` o su
    ``sesion_version`` ya no coincide con la guardada en la cookie.
    """
    id_cuenta = session.get("id_cuenta")
    if not id_cuenta:
        return None
    cuenta = consultar_uno(
        "SELECT id, nombre, email, rol, estado, sesion_version FROM cuentas WHERE id = %s", (id_cuenta,)
    )
    if not cuenta or cuenta["estado"] != "activo" or session.get("sv") != cuenta["sesion_version"]:
        session.clear()
        return None
    cuenta.pop("sesion_version", None)
    return cuenta


def login_requerido(vista):
    """Responde 401 si no hay sesión válida."""
    @wraps(vista)
    def envoltura(*args, **kwargs):
        if usuario_actual() is None:
            abort(401)
        return vista(*args, **kwargs)

    return envoltura


def rol_requerido(*roles):
    """Responde 401 sin sesión y 403 si el rol no está entre ``roles``."""
    def decorador(vista):
        @wraps(vista)
        def envoltura(*args, **kwargs):
            usuario = usuario_actual()
            if usuario is None:
                abort(401)
            if usuario["rol"] not in roles:
                abort(403)
            return vista(*args, **kwargs)

        return envoltura

    return decorador


def propietario_o_rol(parametro_id: str, *roles):
    """Deja pasar al dueño del recurso o a cualquiera de ``roles``.

    ``parametro_id`` es el nombre del parámetro de ruta que trae el id a
    comparar con el usuario de la sesión.
    """
    def decorador(vista):
        @wraps(vista)
        def envoltura(*args, **kwargs):
            usuario = usuario_actual()
            if usuario is None:
                abort(401)
            id_objetivo = kwargs.get(parametro_id)
            if usuario["rol"] in roles or usuario["id"] == id_objetivo:
                return vista(*args, **kwargs)
            abort(403)

        return envoltura

    return decorador