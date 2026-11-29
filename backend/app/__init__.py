"""Fábrica de la aplicación Flask."""
import logging
import traceback

from flask import Flask, jsonify, request
from werkzeug.exceptions import HTTPException

from . import (
    db, 
    rutas_auth, 
    rutas_generales, 
    rutas_internas,
    rutas_admin, 
    rutas_wearables,  
    rutas_consultas,
    rutas_directorio,
    rutas_alertas,)
from .config import cargar_configuracion


def create_app() -> Flask:
    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(name)s: %(message)s")

    app = Flask(__name__)
    app.config.update(cargar_configuracion())

    app.register_blueprint(rutas_generales.bp)
    app.register_blueprint(rutas_auth.bp)
    app.register_blueprint(rutas_internas.bp)
    app.register_blueprint(rutas_admin.bp)
    app.register_blueprint(rutas_directorio.bp)
    app.register_blueprint(rutas_wearables.bp)
    app.register_blueprint(rutas_consultas.bp)
    app.register_blueprint(rutas_alertas.bp)
    app.teardown_appcontext(db.cerrar)

    @app.after_request
    def post_procesar_respuesta(respuesta):
        origen = request.headers.get("Origin")
        origenes = app.config.get("CORS_ORIGINS", [])
        if origen and origen in origenes:
            respuesta.headers["Access-Control-Allow-Origin"] = origen
            respuesta.headers["Vary"] = "Origin"
            respuesta.headers["Access-Control-Allow-Credentials"] = "true"
            respuesta.headers["Access-Control-Allow-Headers"] = "Content-Type"
            respuesta.headers["Access-Control-Allow-Methods"] = "GET, POST, PUT, DELETE, OPTIONS"

        respuesta.headers["X-Content-Type-Options"] = "nosniff"
        respuesta.headers["X-Frame-Options"] = "DENY"
        respuesta.headers["Referrer-Policy"] = "strict-origin-when-cross-origin"
        respuesta.headers["Content-Security-Policy"] = "default-src 'self'; img-src 'self' data:; frame-ancestors 'none'"
        return respuesta

    @app.errorhandler(HTTPException)
    def error_http(error):
        return jsonify(error=error.description or error.name), error.code

    @app.errorhandler(Exception)
    def error_inesperado(error):
        app.logger.exception("Error no controlado")
        return jsonify(error=str(error), tipo=type(error).__name__, traza=traceback.format_exc()), 500

    return app
