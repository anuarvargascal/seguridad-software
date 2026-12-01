"""Utilidades de autenticación y autorización."""
import hmac
from functools import wraps

from flask import abort, current_app, session
from werkzeug.security import check_password_hash, generate_password_hash

from .db import consultar_uno


def hash_password(password: str) -> str:
    return generate_password_hash(password, method="scrypt")


def verificar_password(password_hash: str, password: str) -> bool:
    return check_password_hash(password_hash, password)


def token_valido(recibido: str | None) -> bool:
    esperado = current_app.config.get("WORKER_TOKEN", "")
    if not esperado:
        return False
    return hmac.compare_digest(recibido or "", esperado)


def usuario_actual() -> dict | None:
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
    @wraps(vista)
    def envoltura(*args, **kwargs):
        if usuario_actual() is None:
            abort(401)
        return vista(*args, **kwargs)

    return envoltura


def rol_requerido(*roles):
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
