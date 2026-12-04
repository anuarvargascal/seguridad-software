"""Servicio central de auditoría para eventos de aplicación.

Este módulo concentra:
- resolución de contexto (actor/rol/ip/request-id),
- saneado y enmascaramiento,
- serialización JSON segura,
- persistencia en tabla auditoria,
- helpers de uso común para lecturas, descargas y cambios.
"""
from __future__ import annotations

import json
import logging
import uuid
from datetime import date, datetime
from decimal import Decimal
from typing import Any

from flask import Flask, abort, current_app, g, request, session

from . import db

log = logging.getLogger(__name__)

RESULTADOS_VALIDOS = {"EXITOSO", "FALLIDO", "DENEGADO"}

# Campos sensibles: nunca deben persistirse en claro.
CAMPOS_SECRETOS = {
    "password",
    "password_hash",
    "contrasena",
    "contraseña",
    "token",
    "secret",
    "secreto",
    "api_key",
    "clave",
    "credencial",
    "credential",
    "authorization",
}

# Contenido clínico: excluir de snapshots de auditoría.
CAMPOS_CLINICOS = {
    "diagnostico",
    "diagnostico_resumen",
    "notas",
    "notas_clinicas",
    "observaciones",
    "resultado_medico",
    "resultados_medicos",
    "historia_clinica",
}


MAPA_RESULTADO_HTTP = {
    401: "DENEGADO",
    403: "DENEGADO",
}


LISTA_BLANCA_POR_RECURSO: dict[str, set[str]] = {
    "consentimiento": {
        "id",
        "paciente_id",
        "profesional_id",
        "consentimiento_metricas",
        "consentimiento_en",
        "estado",
        "actualizado_en",
    },
    "solicitud_profesional": {
        "id",
        "cuenta_id",
        "estado",
        "origen",
        "revisado_por",
        "revisado_en",
        "motivo",
    },
    "cuenta": {"id", "nombre", "email", "rol", "estado", "sesion_version"},
    "alerta": {
        "id",
        "paciente_id",
        "metrica",
        "operador",
        "umbral",
        "activa",
        "profesional_id",
        "autorizacion_profesional",
        "creado_en",
        "actualizado_en",
    },
}


def _resultado_por_status(status_code: int) -> str:
    """Traduce el código HTTP a ``EXITOSO``, ``DENEGADO`` o ``FALLIDO``."""
    if status_code in MAPA_RESULTADO_HTTP:
        return MAPA_RESULTADO_HTTP[status_code]
    if status_code >= 500:
        return "FALLIDO"
    if status_code >= 400:
        return "DENEGADO"
    return "EXITOSO"


def _ip_origen() -> str:
    """Obtiene IP real siguiendo la misma política del limitador.

    Detrás de nginx se usa el último valor de X-Forwarded-For.
    """
    if current_app.config.get("RATELIMIT_TRUST_PROXY"):
        reenviada = request.headers.get("X-Forwarded-For", "")
        partes = [parte.strip() for parte in reenviada.split(",") if parte.strip()]
        if partes:
            return partes[-1]
    return request.remote_addr or "desconocida"


def _resolver_actor() -> dict:
    """Resuelve actor autenticado desde sesión, si existe y es válido."""
    actor = {"actor_id": None, "actor_usuario": None, "actor_rol": None}
    id_cuenta = session.get("id_cuenta")
    sv = session.get("sv")
    if not id_cuenta:
        return actor

    cuenta = db.consultar_uno(
        "SELECT id, email, rol, estado, sesion_version FROM cuentas WHERE id = %s",
        (id_cuenta,),
    )
    if not cuenta or cuenta.get("estado") != "activo" or cuenta.get("sesion_version") != sv:
        return actor

    actor["actor_id"] = int(cuenta["id"])
    actor["actor_usuario"] = cuenta.get("email")
    actor["actor_rol"] = cuenta.get("rol")
    return actor


def _json_default(valor: Any):
    """Serializa fechas, ``Decimal`` y bytes para el ``JSON`` de la auditoría."""
    if isinstance(valor, (datetime, date)):
        return valor.isoformat()
    if isinstance(valor, Decimal):
        return str(valor)
    if isinstance(valor, bytes):
        return f"<bytes:{len(valor)}>"
    return str(valor)


def _filtrar_lista_blanca(recurso_tipo: str, valor: Any) -> Any:
    """Deja solo los campos permitidos para ese tipo de recurso.

    Si el recurso no tiene lista blanca definida, devuelve el valor intacto.
    """
    if not isinstance(valor, dict):
        return valor
    permitidos = LISTA_BLANCA_POR_RECURSO.get(recurso_tipo)
    if not permitidos:
        return valor
    return {k: v for k, v in valor.items() if k in permitidos}


def _sanear(valor: Any) -> Any:
    """Redacta secretos y excluye contenido clínico, en profundidad.

    Recorre diccionarios y listas anidadas comparando las claves en minúsculas
    contra ``CAMPOS_SECRETOS`` y ``CAMPOS_CLINICOS``.
    """
    if isinstance(valor, dict):
        saneado = {}
        for k, v in valor.items():
            clave = str(k).lower().strip()
            if clave in CAMPOS_SECRETOS:
                saneado[k] = "***REDACTADO***"
                continue
            if clave in CAMPOS_CLINICOS:
                saneado[k] = "***EXCLUIDO_CLINICO***"
                continue
            saneado[k] = _sanear(v)
        return saneado
    if isinstance(valor, list):
        return [_sanear(v) for v in valor]
    return valor


def _serializar_json(valor: Any) -> str | None:
    """Convierte a JSON de texto, o ``None`` si el valor es ``None``."""
    if valor is None:
        return None
    return json.dumps(valor, ensure_ascii=False, default=_json_default)


def contexto_actual() -> dict:
    """Contexto de auditoría de la petición en curso (actor, IP, ``request_id``)."""
    return g.get("audit_ctx", {})


def registrar_evento(
    *,
    accion: str,
    recurso_tipo: str,
    recurso_id: str | int | None = None,
    resultado: str | None = None,
    valor_anterior: Any = None,
    valor_posterior: Any = None,
    origen_evento: str = "app",
) -> None:
    """Registra un evento de auditoría sin interrumpir la operación de negocio."""
    ctx = contexto_actual()
    estado = (resultado or ctx.get("resultado") or "EXITOSO").upper().strip()
    if estado not in RESULTADOS_VALIDOS:
        estado = "FALLIDO"

    try:
        anterior_filtrado = _filtrar_lista_blanca(recurso_tipo, valor_anterior)
        posterior_filtrado = _filtrar_lista_blanca(recurso_tipo, valor_posterior)
        anterior_saneado = _sanear(anterior_filtrado)
        posterior_saneado = _sanear(posterior_filtrado)

        db.ejecutar(
            """
            INSERT INTO auditoria (
                actor_id, actor_usuario, actor_rol,
                accion, recurso_tipo, recurso_id,
                resultado, ip_origen, identificador_peticion,
                origen_evento, user_agent,
                valor_anterior, valor_posterior
            ) VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s)
            """,
            (
                ctx.get("actor_id"),
                ctx.get("actor_usuario"),
                ctx.get("actor_rol"),
                accion[:60],
                recurso_tipo[:60],
                str(recurso_id)[:64] if recurso_id is not None else None,
                estado,
                (ctx.get("ip") or "desconocida")[:45],
                (ctx.get("request_id") or str(uuid.uuid4()))[:64],
                origen_evento[:20],
                (ctx.get("user_agent") or "")[:255],
                _serializar_json(anterior_saneado),
                _serializar_json(posterior_saneado),
            ),
        )
    except Exception as error:  # nosec B110 - no tumbar flujo funcional
        log.exception(
            "Fallo al persistir auditoría (accion=%s recurso=%s resultado=%s): %s",
            accion,
            recurso_tipo,
            estado,
            error,
        )


def registrar_lectura_clinica(*, recurso_tipo: str, recurso_id: str | int | None, resultado: str = "EXITOSO") -> None:
    """Registra el acceso a datos clínicos de un paciente."""
    registrar_evento(
        accion="READ",
        recurso_tipo=recurso_tipo,
        recurso_id=recurso_id,
        resultado=resultado,
        valor_anterior=None,
        valor_posterior=None,
    )


def registrar_descarga(*, recurso_tipo: str, recurso_id: str | int | None, resultado: str = "EXITOSO") -> None:
    """Registra la descarga de un archivo asociado a un recurso."""
    registrar_evento(
        accion="DOWNLOAD",
        recurso_tipo=recurso_tipo,
        recurso_id=recurso_id,
        resultado=resultado,
        valor_anterior=None,
        valor_posterior=None,
    )


def registrar_cambio(
    *,
    recurso_tipo: str,
    recurso_id: str | int | None,
    valor_anterior: Any,
    valor_posterior: Any,
    resultado: str = "EXITOSO",
) -> None:
    """Registra un alta, edición o baja con el antes y el después."""
    registrar_evento(
        accion="CHANGE",
        recurso_tipo=recurso_tipo,
        recurso_id=recurso_id,
        resultado=resultado,
        valor_anterior=valor_anterior,
        valor_posterior=valor_posterior,
    )


def _preparar_contexto_inicial() -> None:
    """Arma el contexto del evento: actor, IP, ``request_id`` y ``user_agent``."""
    actor = _resolver_actor()
    request_id = request.headers.get("X-Request-Id") or str(uuid.uuid4())
    user_agent = (request.headers.get("User-Agent") or "")[:255]

    g.audit_ctx = {
        "actor_id": actor.get("actor_id"),
        "actor_usuario": actor.get("actor_usuario"),
        "actor_rol": actor.get("actor_rol"),
        "ip": _ip_origen(),
        "request_id": request_id,
        "origen_evento": "app",
        "user_agent": user_agent,
        "resultado": "EXITOSO",
    }
    db.aplicar_contexto_auditoria(g.audit_ctx)


def _resolver_resultado_final(status_code: int | None, error: Exception | None) -> str:
    """Resultado del evento: por código HTTP si lo hay, si no por la excepción."""
    if status_code is not None:
        return _resultado_por_status(status_code)
    if error is not None:
        return "FALLIDO"
    return "EXITOSO"


def iniciar(app: Flask) -> None:
    """Registra hooks globales de auditoría y contexto."""

    @app.before_request
    def _hook_before_request():
        _preparar_contexto_inicial()

    @app.after_request
    def _hook_after_request(response):
        ctx = g.get("audit_ctx") or {}
        ctx["resultado"] = _resolver_resultado_final(response.status_code, None)
        g.audit_ctx = ctx
        db.aplicar_contexto_auditoria(ctx)
        return response

    @app.teardown_request
    def _hook_teardown_request(error: Exception | None):
        if not error:
            return
        ctx = g.get("audit_ctx") or {}
        ctx["resultado"] = _resolver_resultado_final(None, error)
        g.audit_ctx = ctx
        try:
            db.aplicar_contexto_auditoria(ctx)
        except Exception:
            pass
        log.exception("Error durante la petición (request_id=%s): %s", ctx.get("request_id"), error)


def exigir_acceso_auditoria() -> None:
    """Permite consultar auditoría únicamente a admin/auditor."""
    actor_rol = (contexto_actual().get("actor_rol") or "").strip().lower()
    if actor_rol not in {"admin", "auditor"}:
        abort(403)