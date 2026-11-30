"""Carga de configuración desde variables de entorno."""
import json
import os
from datetime import timedelta
from pathlib import Path

RAIZ_CASOS = Path(__file__).resolve().parents[2] / "casos"


def cargar_caso() -> dict:
    """Lee casos/<caso>/caso.json: roles, cuentas de prueba y API externa."""
    caso = os.environ.get("CASO", "healthsync").lower()
    with open(RAIZ_CASOS / caso / "caso.json", encoding="utf-8") as archivo:
        datos = json.load(archivo)
    datos["clave"] = caso
    return datos


def parametros_db() -> dict:
    return {
        "host": os.environ.get("DB_HOST", "db"),
        "port": int(os.environ.get("DB_PORT", "3306")),
        "user": os.environ.get("DB_USER", "root"),
        "password": os.environ.get("MYSQL_ROOT_PASSWORD", "root"),
        "database": os.environ.get("MYSQL_DATABASE", "app"),
        "connection_timeout": 5,
    }


def _lista_origenes(texto: str) -> list[str]:
    return [origen.strip() for origen in texto.split(",") if origen.strip()]

def _booleano(texto: str) -> bool:
    return str(texto).strip().lower() in ("1", "true", "si", "sí", "yes", "on")


def cargar_configuracion() -> dict:
    caso = cargar_caso()
    url_externa = os.environ.get("EXTERNAL_API_BASE_URL", "").strip() or caso["api_externa"]["url_simulador"]
    return {
        "SECRET_KEY": os.environ.get("SECRET_KEY", "plantilla-secreta"),
        "SESSION_COOKIE_NAME": "sesion",
        "SESSION_COOKIE_HTTPONLY": True,
        "SESSION_COOKIE_SAMESITE": "Lax",
        "PERMANENT_SESSION_LIFETIME": timedelta(days=30),
        "CASO": caso,
        "DB": parametros_db(),
        "WORKER_TOKEN": os.environ.get("WORKER_TOKEN", "worker-token"),
        "SMTP_HOST": os.environ.get("SMTP_HOST", "mailpit"),
        "SMTP_PORT": int(os.environ.get("SMTP_PORT", "1025")),
        "MAIL_FROM": os.environ.get("MAIL_FROM", f"no-responder@{caso['clave']}.test"),
        "EXTERNAL_API_BASE_URL": url_externa.rstrip("/"),
        "EXTERNAL_API_KEY": os.environ.get("EXTERNAL_API_KEY", ""),
       
        "REFERIDO_PUNTOS": int(os.environ.get("REFERIDO_PUNTOS", "100")),
        "PREMIUM_PUNTOS_POR_MES": int(os.environ.get("PREMIUM_PUNTOS_POR_MES", "500")),
        "SALDO_INICIAL_PACIENTE_CENTAVOS": int(os.environ.get("SALDO_INICIAL_PACIENTE_CENTAVOS", "50000")),
        "SALDO_INICIAL_PROFESIONAL_CENTAVOS": int(os.environ.get("SALDO_INICIAL_PROFESIONAL_CENTAVOS", "20000")),
        "SALDO_INICIAL_ADMIN_CENTAVOS": int(os.environ.get("SALDO_INICIAL_ADMIN_CENTAVOS", "0")),
        "TARIFA_CONSULTA_CENTAVOS": int(os.environ.get("TARIFA_CONSULTA_CENTAVOS", "8000")),
        "IMPORTACION_DIAS_MAX": int(os.environ.get("IMPORTACION_DIAS_MAX", "30")),
        "IMAGEN_MAX_BYTES": int(os.environ.get("IMAGEN_MAX_BYTES", str(2 * 1024 * 1024))),
        "MAX_CONTENT_LENGTH": int(os.environ.get("IMAGEN_MAX_BYTES", str(2 * 1024 * 1024))),
        "TARJETAS_DIR": os.environ.get("TARJETAS_DIR", "/var/lib/healthsync/tarjetas"),
        "CORS_ORIGINS": _lista_origenes(os.environ.get("CORS_ORIGINS", "")),

        "RATELIMIT_ACTIVO": _booleano(os.environ.get("RATELIMIT_ACTIVO", "1")),
        "RATELIMIT_STORAGE_URI": os.environ.get("RATELIMIT_STORAGE_URI", "memory://").strip(),
        "RATELIMIT_TRUST_PROXY": _booleano(os.environ.get("RATELIMIT_TRUST_PROXY", "0")),
        "RATELIMIT_LOGIN_INTENTOS": int(os.environ.get("RATELIMIT_LOGIN_INTENTOS", "10")),
        "RATELIMIT_LOGIN_VENTANA": int(os.environ.get("RATELIMIT_LOGIN_VENTANA", "300")),
        "RATELIMIT_REGISTRO_INTENTOS": int(os.environ.get("RATELIMIT_REGISTRO_INTENTOS", "5")),
        "RATELIMIT_REGISTRO_VENTANA": int(os.environ.get("RATELIMIT_REGISTRO_VENTANA", "3600")),
        "RATELIMIT_IMPORTACION_PETICIONES": int(os.environ.get("RATELIMIT_IMPORTACION_PETICIONES", "10")),
        "RATELIMIT_IMPORTACION_VENTANA": int(os.environ.get("RATELIMIT_IMPORTACION_VENTANA", "3600")),
        "RATELIMIT_ESCRITURA_PETICIONES": int(os.environ.get("RATELIMIT_ESCRITURA_PETICIONES", "60")),
        "RATELIMIT_ESCRITURA_VENTANA": int(os.environ.get("RATELIMIT_ESCRITURA_VENTANA", "60")),
        "RATELIMIT_LECTURA_PETICIONES": int(os.environ.get("RATELIMIT_LECTURA_PETICIONES", "240")),
        "RATELIMIT_LECTURA_VENTANA": int(os.environ.get("RATELIMIT_LECTURA_VENTANA", "60")),
    }
