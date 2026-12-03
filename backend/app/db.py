"""Acceso a la base de datos reutilizando una conexión por request."""
from __future__ import annotations

from contextlib import contextmanager

import mysql.connector
from flask import current_app, g


def _contexto_auditoria_por_defecto() -> dict:
    return {
        "actor_id": None,
        "actor_usuario": None,
        "actor_rol": None,
        "ip": None,
        "request_id": None,
        "origen_evento": "app",
        "user_agent": None,
    }


def _normalizar_contexto_auditoria(contexto: dict | None) -> dict:
    base = _contexto_auditoria_por_defecto()
    if contexto:
        base.update(contexto)
    return base


def aplicar_contexto_auditoria(contexto: dict | None = None) -> None:
    """Actualiza variables de sesión SQL para que los triggers conozcan el actor actual."""
    g.audit_ctx = _normalizar_contexto_auditoria(contexto or g.get("audit_ctx"))

    db = g.get("db")
    if db is None:
        return

    cursor = db.cursor()
    try:
        cursor.execute(
            """
            SET
              @audit_actor_id = %s,
              @audit_actor_usuario = %s,
              @audit_actor_rol = %s,
              @audit_ip = %s,
              @audit_request_id = %s,
              @audit_origen = %s,
              @audit_user_agent = %s
            """,
            (
                g.audit_ctx.get("actor_id"),
                g.audit_ctx.get("actor_usuario"),
                g.audit_ctx.get("actor_rol"),
                g.audit_ctx.get("ip"),
                g.audit_ctx.get("request_id"),
                g.audit_ctx.get("origen_evento", "app"),
                g.audit_ctx.get("user_agent"),
            ),
        )
    finally:
        cursor.close()


def conexion():
    if "db" not in g:
        g.db = mysql.connector.connect(**current_app.config["DB"], autocommit=False)
        aplicar_contexto_auditoria(g.get("audit_ctx"))
    return g.db


def cerrar(_excepcion=None):
    db = g.pop("db", None)
    if db is not None:
        db.close()


def consultar(sql: str, parametros: tuple = ()) -> list[dict]:
    cursor = conexion().cursor(dictionary=True)
    try:
        cursor.execute(sql, parametros)
        return cursor.fetchall()
    finally:
        cursor.close()


def consultar_uno(sql: str, parametros: tuple = ()) -> dict | None:
    cursor = conexion().cursor(dictionary=True)
    try:
        cursor.execute(sql, parametros)
        return cursor.fetchone()
    finally:
        cursor.close()


def ejecutar(sql: str, parametros: tuple = (), devolver_id: bool = False) -> int:
    cursor = conexion().cursor()
    try:
        cursor.execute(sql, parametros)
        resultado = cursor.lastrowid if devolver_id else cursor.rowcount
        # Fuera de un bloque transaccion() la escritura se confirma de inmediato.
        # Dentro de transaccion() el commit lo hace el propio bloque.
        if not g.get("en_transaccion"):
            conexion().commit()
        return resultado
    finally:
        cursor.close()


def confirmar():
    conexion().commit()


def deshacer():
    conexion().rollback()


@contextmanager
def transaccion():
    g.en_transaccion = True
    try:
        yield conexion()
        conexion().commit()
    except Exception:
        conexion().rollback()
        raise
    finally:
        g.en_transaccion = False