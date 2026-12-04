"""Acceso a la base de datos reutilizando una conexión por request.

La conexión vive en ``g`` y se cierra en el teardown de la aplicación. El
autocommit está desactivado: cada escritura confirma de forma explícita salvo
que ocurra dentro de ``transaccion()``, que confirma al salir y revierte ante
cualquier excepción.

Toda conexión publica las variables de sesión ``@audit_*`` para que los triggers
de la base sepan quién hizo el cambio.
"""
from __future__ import annotations

from contextlib import contextmanager

import mysql.connector
from flask import current_app, g


def _contexto_auditoria_por_defecto() -> dict:
    """Contexto de auditoría vacío, con ``origen_evento`` en ``app``."""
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
    """Completa con los valores por defecto las claves que falten."""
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
    """Conexión de la petición actual, creada y contextualizada al primer uso."""
    if "db" not in g:
        g.db = mysql.connector.connect(**current_app.config["DB"], autocommit=False)
        aplicar_contexto_auditoria(g.get("audit_ctx"))
    return g.db


def cerrar(_excepcion=None):
    """Cierra la conexión de la petición. Se engancha al teardown de la app."""
    db = g.pop("db", None)
    if db is not None:
        db.close()


def consultar(sql: str, parametros: tuple = ()) -> list[dict]:
    """Ejecuta un ``SELECT`` y devuelve todas las filas como diccionarios."""
    cursor = conexion().cursor(dictionary=True)
    try:
        cursor.execute(sql, parametros)
        return cursor.fetchall()
    finally:
        cursor.close()


def consultar_uno(sql: str, parametros: tuple = ()) -> dict | None:
    """Ejecuta un ``SELECT`` y devuelve la primera fila, o ``None``."""
    cursor = conexion().cursor(dictionary=True)
    try:
        cursor.execute(sql, parametros)
        return cursor.fetchone()
    finally:
        cursor.close()


def ejecutar(sql: str, parametros: tuple = (), devolver_id: bool = False) -> int:
    """Ejecuta una escritura y devuelve ``rowcount`` o ``lastrowid``.

    Confirma de inmediato salvo que esté dentro de ``transaccion()``. En un
    ``UPDATE`` de MySQL ``rowcount`` cuenta filas *modificadas*, no encontradas:
    un cambio idempotente devuelve 0, así que no use ese valor para decidir si
    el registro existe.
    """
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
    """Confirma la transacción abierta en la conexión actual."""
    conexion().commit()


def deshacer():
    """Revierte la transacción abierta en la conexión actual."""
    conexion().rollback()


@contextmanager
def transaccion():
    """Agrupa varias escrituras: confirma al salir y revierte si hay excepción."""
    g.en_transaccion = True
    try:
        yield conexion()
        conexion().commit()
    except Exception:
        conexion().rollback()
        raise
    finally:
        g.en_transaccion = False