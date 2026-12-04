"""Fábrica de la aplicación Flask."""
import logging

from flask import Flask, jsonify, request
from werkzeug.exceptions import HTTPException

from . import (
    auditoria,
    db,
    limitador,
    rutas_admin,
    rutas_alertas,
    rutas_auth,
    rutas_consultas,
    rutas_creditos,
    rutas_directorio,
    rutas_generales,
    rutas_internas,
    rutas_perfil,
    rutas_wearables,
)
from .config import cargar_configuracion


def create_app() -> Flask:
    """Construye la aplicación: configuración, blueprints, auditoría y límites.

    El orden importa: la configuración se carga antes de registrar nada porque
    valida los secretos y falla en el arranque si no cumplen; la auditoría y el
    limitador se inician al final para que sus hooks cubran todas las rutas.
    """
    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(name)s: %(message)s")

    app = Flask(__name__)
    app.config.update(cargar_configuracion())

    app.register_blueprint(rutas_generales.bp)
    app.register_blueprint(rutas_auth.bp)
    app.register_blueprint(rutas_perfil.bp)
    app.register_blueprint(rutas_admin.bp)
    app.register_blueprint(rutas_directorio.bp)
    app.register_blueprint(rutas_wearables.bp)
    app.register_blueprint(rutas_consultas.bp)
    app.register_blueprint(rutas_alertas.bp)
    app.register_blueprint(rutas_creditos.bp)
    app.register_blueprint(rutas_internas.bp)
    app.teardown_appcontext(db.cerrar)
    auditoria.iniciar(app)
    limitador.iniciar(app)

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
        app.logger.exception("Error no controlado: %s", error)
        return jsonify(error="Error interno del servidor."), 500

    return app