"""Rutas de soporte: salud, configuración y API externa del caso."""
from flask import Blueprint, current_app, jsonify, request, session

from . import api_externa
from .db import consultar_uno
from .seguridad import login_requerido

bp = Blueprint("general", __name__, url_prefix="/api")


@bp.get("/salud")
def salud():
    """Healthcheck: confirma que la base responde. Exento de rate limit."""
    consultar_uno("SELECT 1 AS ok")
    return jsonify(estado="ok")


@bp.get("/config")
def config_publica():
    """Caso activo y roles con su descripción, sin datos sensibles."""
    caso = current_app.config["CASO"]
    return jsonify(
        caso=caso["clave"],
        nombre=caso["nombre"],
        roles={
            rol: {"descripcion": info.get("descripcion", ""), "registro_publico": info.get("registro_publico", False)}
            for rol, info in caso["roles"].items()
        },
    )


# ---------------------------------------------------------------- API externa
@bp.get("/ejemplo/api-externa")
@login_requerido
def ejemplo_api_externa():
    """Consulta la API externa configurada para el caso. No acepta URL libre del cliente."""
    caso = current_app.config["CASO"]["clave"]
    try:
        if caso == "healthsync":
            respuesta = api_externa.get(
                api_externa.url("dataPoints"),
                params={"schema": "heart-rate", "usuario": session["id_cuenta"], "dias": 1},
            )
            return jsonify(fuente="Open mHealth (simulada)", muestras=respuesta.json()[:5])
        respuesta = api_externa.post(
            api_externa.url("chat/completions"),
            {"model": "simulado/eco-1", "messages": [{"role": "user", "content": "Hola desde la plantilla"}]},
        )
        return jsonify(fuente="OpenRouter (simulada)", respuesta=respuesta.json()["choices"][0]["message"]["content"])
    except api_externa.ErrorApiExterna as error:
        return jsonify(error=f"La API externa no respondió: {error}"), 502