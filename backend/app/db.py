"""Acceso a la base de datos reutilizando una conexión por request."""
from contextlib import contextmanager

import mysql.connector
from flask import current_app, g


def conexion():
    if "db" not in g:
        g.db = mysql.connector.connect(**current_app.config["DB"], autocommit=False)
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
