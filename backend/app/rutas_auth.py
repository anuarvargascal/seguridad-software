"""Registro, inicio y cierre de sesión.

Reglas de seguridad que aplican a todo el módulo:
- El registro responde siempre igual exista o no el correo, para no revelar qué
  cuentas están dadas de alta.
- Toda cuenta nueva nace ``pendiente``; un profesional además crea su solicitud.
- ``salir`` incrementa ``sesion_version``, lo que invalida las cookies emitidas
  antes en cualquier dispositivo.
"""
from __future__ import annotations

import secrets
import string
from datetime import date

from flask import Blueprint, abort, current_app, jsonify, request, session

from . import correo, referidos
from .db import consultar_uno, ejecutar, transaccion
from .imagenes import guardar_tarjeta
from .seguridad import hash_password, login_requerido, usuario_actual, verificar_password
from .limitador import limitar

bp = Blueprint("auth", __name__, url_prefix="/api/auth")


def _datos() -> dict:
    """Cuerpo de la petición como JSON o, si no lo hay, como formulario."""
    return request.get_json(silent=True) or request.form.to_dict()


def _fecha(valor: str | None) -> date | None:
    """Convierte ``YYYY-MM-DD`` a fecha. Aborta con 400 si el formato no sirve."""
    if not valor:
        return None
    try:
        return date.fromisoformat(valor)
    except ValueError:
        abort(400, description="La fecha_nacimiento debe estar en formato YYYY-MM-DD.")


def _codigo_referido() -> str:
    """Genera un código con el prefijo ``HS-`` y seis caracteres aleatorios."""
    return "HS-" + "".join(secrets.choice(string.ascii_uppercase + string.digits) for _ in range(6))


def _codigo_unico() -> str:
    """Reintenta hasta 20 veces para obtener un código de referido libre."""
    for _ in range(20):
        codigo = _codigo_referido()
        existe = consultar_uno("SELECT cuenta_id FROM perfiles WHERE codigo_referido = %s", (codigo,))
        if not existe:
            return codigo
    abort(500, description="No fue posible generar un código de referido.")


@bp.post("/registro")
@limitar("registro")
def registro():
    """Crea la cuenta, su perfil, su saldo y la solicitud si es profesional.

    La respuesta es la misma exista o no el correo: en el caso duplicado se
    envía un aviso al buzón y se devuelve el mismo mensaje genérico. El código
    de referido solo se vincula si el referidor está activo y no superó su cuota
    diaria; en ese caso el referido queda ``pendiente`` y sin puntos.
    """
    datos = _datos()
    nombre = str(datos.get("nombre", "")).strip()
    email = str(datos.get("email", "")).strip().lower()
    password = str(datos.get("password", ""))
    rol = str(datos.get("rol", "")).strip()
    fecha_nacimiento = _fecha(datos.get("fecha_nacimiento"))
    codigo_referido = str(datos.get("codigo_referido", "")).strip().upper() or None

    if not nombre or not email or "@" not in email:
        abort(400, description="Nombre y correo válidos son obligatorios.")
    if len(password) < 8:
        abort(400, description="La contraseña debe tener al menos 8 caracteres.")
    if not fecha_nacimiento:
        abort(400, description="La fecha de nacimiento es obligatoria.")

    roles = current_app.config["CASO"]["roles"]
    rol_info = roles.get(rol)
    if not rol_info or not rol_info.get("registro_publico"):
        abort(400, description="Rol inválido para registro público.")

    estado = "pendiente" 
    texto = ("Si los datos son válidos, la cuenta quedará pendiente de aprobación.")

    if consultar_uno("SELECT id FROM cuentas WHERE email = %s", (email,)):
        correo.enviar(
            email,
            "Intento de registro",
            "Se intentó crear una cuenta con este correo, que ya está registrado. "
            "Si fue usted, inicie sesión o recupere su contraseña; si no, ignore este mensaje.",
        )
        return jsonify(mensaje=texto, estado=estado), 201

    datos_tarjeta = None
    if rol == "profesional":
        datos_tarjeta = guardar_tarjeta(request.files.get("tarjeta"))

    referido_por_id = None

    if codigo_referido:
        referidor = consultar_uno(
            """
            SELECT p.cuenta_id, c.estado, c.email
            FROM perfiles p
            JOIN cuentas c ON c.id = p.cuenta_id
            WHERE p.codigo_referido = %s
            """,
            (codigo_referido,),
        )
        if not referidor or referidor["estado"] != "activo" or referidor["email"] == email:
            abort(400, description="El código de referido no es válido.")
        referido_por_id = referidor["cuenta_id"]

        # Límite de abuso: si el referidor superó su cuota diaria, la cuenta se
        # crea igual pero sin vínculo de referido (no se revela el motivo).
        recientes = consultar_uno(
            """
            SELECT COUNT(*) AS total
            FROM referidos
            WHERE referidor_id = %s AND creado_en >= (NOW() - INTERVAL 1 DAY)
            """,
            (referido_por_id,),
        )
        if int((recientes or {}).get("total", 0)) >= current_app.config["REFERIDO_MAX_POR_DIA"]:
            referido_por_id = None

    with transaccion():
        cuenta_id = ejecutar(
            "INSERT INTO cuentas (nombre, email, password_hash, rol, estado) VALUES (%s, %s, %s, %s, %s)",
            (nombre, email, hash_password(password), rol, estado),
            devolver_id=True,
        )
        ejecutar(
            """
            INSERT INTO perfiles (
                cuenta_id, fecha_nacimiento, tarjeta_ruta, tarjeta_nombre_original,
                tarjeta_mime, codigo_referido, referido_por, puntos
            ) VALUES (%s, %s, %s, %s, %s, %s, %s, 0)
            """,
            (
                cuenta_id,
                fecha_nacimiento,
                datos_tarjeta["ruta"] if datos_tarjeta else None,
                datos_tarjeta["nombre_original"] if datos_tarjeta else None,
                datos_tarjeta["mime"] if datos_tarjeta else None,
                _codigo_unico(),
                referido_por_id,
            ),
        )
        ejecutar("INSERT INTO saldos (cuenta_id, saldo_centavos) VALUES (%s, %s)", (cuenta_id, 0))

        if rol == "profesional":
            ejecutar(
                "INSERT INTO solicitudes_profesional (cuenta_id, estado, origen) VALUES (%s, 'pendiente', 'registro')",
                (cuenta_id,),
            )

        if referido_por_id:
            # El referido nace pendiente; no se otorgan puntos aquí.
            ejecutar(
                """
                INSERT IGNORE INTO referidos (referidor_id, referido_id, puntos_otorgados, estado)
                VALUES (%s, %s, %s, 'pendiente')
                """,
                (referido_por_id, cuenta_id, current_app.config["REFERIDO_PUNTOS"]),
            )

    aviso = (
        "Su cuenta fue creada y quedó pendiente de aprobación."
        if estado == "pendiente"
        else "Su cuenta fue creada y ya puede iniciar sesión."
    )
    correo.enviar(email, "Registro recibido", f"Hola {nombre}. {aviso}")
    referidos.crear_verificacion(cuenta_id, email, nombre)
    return jsonify(mensaje=texto, estado=estado), 201


@bp.post("/ingresar")
@limitar("login")
def ingresar():
    """Valida credenciales y abre la sesión.

    Devuelve el mismo 401 para una cuenta inexistente, inactiva o con
    contraseña incorrecta, de modo que no se pueda enumerar cuentas.
    """
    datos = _datos()
    email = str(datos.get("email", "")).strip().lower()
    password = str(datos.get("password", ""))

    cuenta = consultar_uno(
        "SELECT id, nombre, email, rol, estado, password_hash, sesion_version FROM cuentas WHERE email = %s",
        (email,),
    )

    if not cuenta or cuenta["estado"] != "activo":
            return jsonify(error="La cuenta no está habilitada."), 401

    if not cuenta or not verificar_password(cuenta["password_hash"], password):
        return jsonify(error="Correo o contraseña incorrectos."), 401

    session.clear()
    session.permanent = True
    session["id_cuenta"] = cuenta["id"]
    session["sv"] = cuenta["sesion_version"]
    return jsonify(
        usuario={
            "id": cuenta["id"],
            "nombre": cuenta["nombre"],
            "email": cuenta["email"],
            "rol": cuenta["rol"],
            "estado": cuenta["estado"],
        }
    )


@bp.post("/salir")
@login_requerido
def salir():
    """Cierra la sesión e invalida las cookies emitidas antes.

    Incrementa ``sesion_version`` de la cuenta, así que la sesión muere también
    en los demás dispositivos. No exige sesión previa: sin ella solo limpia.
    """
    usuario = usuario_actual()
    if usuario:
        ejecutar("UPDATE cuentas SET sesion_version = sesion_version + 1 WHERE id = %s", (usuario["id"],))
    session.clear()
    return jsonify(mensaje="Sesión cerrada.")


@bp.get("/yo")
@login_requerido
def yo():
    """Usuario, perfil y saldo de la sesión, con la retención ya liberada."""
    usuario = usuario_actual()
    referidos.liberar_retencion(usuario["id"])
    perfil = consultar_uno(
        """
        SELECT fecha_nacimiento, codigo_referido, puntos, puntos_retenidos,
               retencion_hasta, correo_verificado_en, premium_hasta
        FROM perfiles WHERE cuenta_id = %s
        """,
        (usuario["id"],),
    )
    saldo = consultar_uno("SELECT saldo_centavos FROM saldos WHERE cuenta_id = %s", (usuario["id"],))
    return jsonify(
        usuario=usuario,
        perfil=perfil,
        saldo_centavos=(saldo or {}).get("saldo_centavos", 0),
    )


@bp.post("/verificar-correo")
@limitar("registro")
def verificar_correo():
    """Consume el token del correo y marca el correo como verificado."""
    datos = _datos()
    token = str(datos.get("token", "")).strip()
    cuenta_id = referidos.verificar_token(token)
    if cuenta_id is None:
        abort(400, description="El enlace de verificación no es válido o expiró.")
    return jsonify(mensaje="Correo verificado correctamente.")


@bp.post("/reenviar-verificacion")
@limitar("registro")
def reenviar_verificacion():
    """Reenvía el enlace si la cuenta existe y no está verificada.

    Responde siempre 200 con el mismo mensaje, para no revelar si el correo está
    registrado ni en qué estado quedó.
    """
    datos = _datos()
    email = str(datos.get("email", "")).strip().lower()
    # Respuesta genérica: no revela si la cuenta existe ni su estado.
    mensaje = "Si la cuenta existe y su correo no está verificado, enviaremos un nuevo enlace."
    if not email or "@" not in email:
        return jsonify(mensaje=mensaje), 200

    cuenta = consultar_uno(
        """
        SELECT c.id, c.nombre, c.email, p.correo_verificado_en
        FROM cuentas c
        JOIN perfiles p ON p.cuenta_id = c.id
        WHERE c.email = %s
        """,
        (email,),
    )
    if cuenta and not cuenta["correo_verificado_en"]:
        referidos.reenviar_verificacion(cuenta["id"], cuenta["email"], cuenta["nombre"])
    return jsonify(mensaje=mensaje), 200