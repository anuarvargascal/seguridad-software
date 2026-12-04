"""Módulo de wearables para pacientes.

Cubre la vinculación de dispositivos y la importación de métricas desde la API
externa. La importación es idempotente: ``INSERT IGNORE`` sobre ``origen_id``
descarta los puntos ya guardados, así que repetirla solo suma duplicados.
"""
from __future__ import annotations

from collections import defaultdict
from datetime import datetime

from flask import Blueprint, abort, current_app, jsonify, request

from . import api_externa, auditoria, referidos
from .db import consultar, consultar_uno, ejecutar, transaccion
from .limitador import limitar
from .seguridad import login_requerido, rol_requerido, usuario_actual
from .utiles import TIPOS_METRICA, entero

bp = Blueprint("wearables", __name__, url_prefix="/api")

MAPA_CAMPOS = {
    "heart-rate": "heart_rate",
    "step-count": "step_count",
    "oxygen-saturation": "oxygen_saturation",
    "sleep-duration": "sleep_duration",
}


@bp.get("/dispositivos")
@login_requerido
@rol_requerido("paciente")
def listar_dispositivos():
    """Dispositivos del paciente, del más reciente al más antiguo."""
    usuario = usuario_actual()
    filas = consultar(
        "SELECT id, nombre, fabricante, modelo, identificador, estado, vinculado_en FROM dispositivos WHERE cuenta_id = %s ORDER BY id DESC",
        (usuario["id"],),
    )
    return jsonify(dispositivos=filas)


@bp.post("/dispositivos")
@login_requerido
@rol_requerido("paciente")
def crear_dispositivo():
    """Vincula un dispositivo, o revincula el que ya tenía ese identificador."""
    usuario = usuario_actual()
    datos = request.get_json(silent=True) or {}
    requeridos = ("nombre", "fabricante", "modelo", "identificador")
    for campo in requeridos:
        if not str(datos.get(campo, "")).strip():
            abort(400, description=f"El campo '{campo}' es obligatorio.")

    with transaccion():
        existente = consultar_uno(
            "SELECT id FROM dispositivos WHERE cuenta_id = %s AND identificador = %s",
            (usuario["id"], str(datos["identificador"]).strip()),
        )
        if existente:
            ejecutar(
                """
                UPDATE dispositivos
                SET nombre = %s, fabricante = %s, modelo = %s, estado = 'vinculado', vinculado_en = NOW()
                WHERE id = %s
                """,
                (
                    str(datos["nombre"]).strip(),
                    str(datos["fabricante"]).strip(),
                    str(datos["modelo"]).strip(),
                    existente["id"],
                ),
            )
            dispositivo_id = existente["id"]
        else:
            dispositivo_id = ejecutar(
                """
                INSERT INTO dispositivos (cuenta_id, nombre, fabricante, modelo, identificador, estado, vinculado_en)
                VALUES (%s, %s, %s, %s, %s, 'vinculado', NOW())
                """,
                (
                    usuario["id"],
                    str(datos["nombre"]).strip(),
                    str(datos["fabricante"]).strip(),
                    str(datos["modelo"]).strip(),
                    str(datos["identificador"]).strip(),
                ),
                devolver_id=True,
            )

    return jsonify(mensaje="Dispositivo vinculado.", id=dispositivo_id), 201


@bp.delete("/dispositivos/<int:id_dispositivo>")
@login_requerido
@rol_requerido("paciente")
def desvincular_dispositivo(id_dispositivo: int):
    """Marca el dispositivo como ``desvinculado`` sin borrar sus métricas."""
    usuario = usuario_actual()
    filas = ejecutar(
        "UPDATE dispositivos SET estado = 'desvinculado' WHERE id = %s AND cuenta_id = %s",
        (id_dispositivo, usuario["id"]),
    )
    if filas == 0:
        abort(404, description="Dispositivo no encontrado.")
    return jsonify(mensaje="Dispositivo desvinculado.")


@bp.post("/dispositivos/<int:id_dispositivo>/importar")
@limitar("importacion")
@login_requerido
@rol_requerido("paciente")
def importar_metricas(id_dispositivo: int):
    """Importa métricas de los cuatro tipos desde la API externa.

    Exige que el dispositivo esté vinculado (404 si no) y que ``dias`` esté
    entre 1 e ``IMPORTACION_DIAS_MAX``. Un fallo de la API externa responde 502
    con el código HTTP recibido. Solo registra actividad de referidos si algo se
    importó de verdad.
    """
    usuario = usuario_actual()
    datos = request.get_json(silent=True) or {}
    dias = entero(datos.get("dias", 1), "dias")
    dias_max = current_app.config["IMPORTACION_DIAS_MAX"]
    if dias < 1 or dias > dias_max:
        abort(400, description=f"'dias' debe estar entre 1 y {dias_max}.")

    dispositivo = consultar_uno(
        "SELECT id, estado FROM dispositivos WHERE id = %s AND cuenta_id = %s",
        (id_dispositivo, usuario["id"]),
    )
    if not dispositivo or dispositivo["estado"] != "vinculado":
        abort(404, description="Dispositivo no encontrado o no vinculado.")

    importadas = 0
    duplicadas = 0
    por_tipo = defaultdict(int)

    with transaccion():
        for tipo in TIPOS_METRICA:
            respuesta = api_externa.get(
                api_externa.url("dataPoints"),
                params={"schema": tipo, "usuario": usuario["id"], "dias": dias},
            )
            if respuesta.status_code != 200:
                abort(502, description=f"Error al importar '{tipo}' desde la API externa (HTTP {respuesta.status_code}).")

            campo = MAPA_CAMPOS[tipo]
            for punto in respuesta.json():
                cabecera = punto.get("header", {})
                cuerpo = punto.get("body", {})
                valor_info = (cuerpo.get(campo) or {})
                tiempo = ((cuerpo.get("effective_time_frame") or {}).get("date_time") or "").replace("Z", "+00:00")
                try:
                    medida_en = datetime.fromisoformat(tiempo)
                except ValueError:
                    continue

                filas = ejecutar(
                    """
                    INSERT IGNORE INTO metricas (cuenta_id, dispositivo_id, tipo, valor, unidad, medida_en, origen_id)
                    VALUES (%s, %s, %s, %s, %s, %s, %s)
                    """,
                    (
                        usuario["id"],
                        id_dispositivo,
                        tipo,
                        float(valor_info.get("value", 0)),
                        str(valor_info.get("unit", ""))[:20],
                        medida_en,
                        str(cabecera.get("id", ""))[:80],
                    ),
                )
                if filas > 0:
                    importadas += 1
                    por_tipo[tipo] += 1
                else:
                    duplicadas += 1

    if importadas > 0:
        referidos.registrar_actividad(usuario["id"])
    return jsonify(importadas=importadas, duplicadas=duplicadas, por_tipo=dict(por_tipo))


@bp.get("/metricas")
@login_requerido
@rol_requerido("paciente")
def listar_metricas():
    """Métricas del paciente, filtrables por ``?tipo=`` y con ``?limite=`` acotado."""
    usuario = usuario_actual()
    tipo = request.args.get("tipo", "").strip()
    limite = min(max(int(request.args.get("limite", 50)), 1), 500)

    if tipo and tipo not in TIPOS_METRICA:
        abort(400, description="Tipo de métrica inválido.")

    if tipo:
        filas = consultar(
            """
            SELECT id, dispositivo_id, tipo, valor, unidad, medida_en, origen_id
            FROM metricas
            WHERE cuenta_id = %s AND tipo = %s
            ORDER BY medida_en DESC
            LIMIT %s
            """,
            (usuario["id"], tipo, limite),
        )
    else:
        filas = consultar(
            """
            SELECT id, dispositivo_id, tipo, valor, unidad, medida_en, origen_id
            FROM metricas
            WHERE cuenta_id = %s
            ORDER BY medida_en DESC
            LIMIT %s
            """,
            (usuario["id"], limite),
        )
    auditoria.registrar_lectura_clinica(recurso_tipo="metricas_paciente", recurso_id=usuario["id"], resultado="EXITOSO")
    return jsonify(metricas=filas)


@bp.get("/metricas/resumen")
@login_requerido
@rol_requerido("paciente")
def resumen_metricas():
    """Última lectura por tipo y promedio de los últimos siete días."""
    usuario = usuario_actual()
    ultima_por_tipo = consultar(
        """
        SELECT m1.tipo, m1.valor, m1.unidad, m1.medida_en
        FROM metricas m1
        JOIN (
            SELECT tipo, MAX(medida_en) AS ultima
            FROM metricas
            WHERE cuenta_id = %s
            GROUP BY tipo
        ) t ON t.tipo = m1.tipo AND t.ultima = m1.medida_en
        WHERE m1.cuenta_id = %s
        """,
        (usuario["id"], usuario["id"]),
    )
    promedio_7_dias = consultar(
        """
        SELECT tipo, ROUND(AVG(valor), 2) AS promedio
        FROM metricas
        WHERE cuenta_id = %s AND medida_en >= (NOW() - INTERVAL 7 DAY)
        GROUP BY tipo
        """,
        (usuario["id"],),
    )
    auditoria.registrar_lectura_clinica(recurso_tipo="metricas_resumen", recurso_id=usuario["id"], resultado="EXITOSO")
    return jsonify(ultima_lectura=ultima_por_tipo, promedio_7_dias=promedio_7_dias)