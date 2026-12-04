"""Módulo de alertas configurables."""
from __future__ import annotations

from flask import Blueprint, abort, jsonify, request

from . import auditoria
from .db import consultar, consultar_uno, ejecutar
from .seguridad import login_requerido, rol_requerido, usuario_actual
from .utiles import OPERADORES_ALERTA, TIPOS_METRICA, decimal, entero

bp = Blueprint("alertas", __name__, url_prefix="/api")


def _validar_alerta(datos: dict):
    metrica = str(datos.get("metrica", "")).strip()
    operador = str(datos.get("operador", "")).strip()
    umbral = decimal(datos.get("umbral", 0), "umbral")
    if metrica not in TIPOS_METRICA:
        abort(400, description="Métrica inválida.")
    if operador not in OPERADORES_ALERTA:
        abort(400, description="Operador inválido.")
    return metrica, operador, umbral


def _profesional_valido(profesional_id):
    """H12: el destinatario debe ser una cuenta profesional activa."""
    if profesional_id is None:
        return None
    existe = consultar_uno(
        "SELECT id FROM cuentas WHERE id = %s AND rol = 'profesional' AND estado = 'activo'",
        (profesional_id,),
    )
    if not existe:
        abort(400, description="profesional_id no corresponde a un profesional activo.")
    return profesional_id


@bp.get("/alertas")
@login_requerido
def listar_alertas():
    usuario = usuario_actual()
    if usuario["rol"] == "paciente":
        filas = consultar("SELECT * FROM alertas WHERE paciente_id = %s ORDER BY actualizado_en DESC", (usuario["id"],))
        auditoria.registrar_lectura_clinica(recurso_tipo="alertas", recurso_id=usuario["id"], resultado="EXITOSO")
        return jsonify(alertas=filas)
    if usuario["rol"] == "profesional":
        filas = consultar(
            """
            SELECT * FROM alertas
            WHERE profesional_id = %s AND autorizacion_profesional = 1
            ORDER BY actualizado_en DESC
            """,
            (usuario["id"],),
        )
        auditoria.registrar_lectura_clinica(recurso_tipo="alertas", recurso_id=usuario["id"], resultado="EXITOSO")
        return jsonify(alertas=filas)
    abort(403)


@bp.post("/alertas")
@login_requerido
@rol_requerido("paciente")
def crear_alerta():
    usuario = usuario_actual()
    datos = request.get_json(silent=True) or {}
    metrica, operador, umbral = _validar_alerta(datos)
    profesional_id = datos.get("profesional_id")
    profesional_id = _profesional_valido(entero(profesional_id, "profesional_id") if profesional_id else None)

    id_alerta = ejecutar(
        """
        INSERT INTO alertas (paciente_id, metrica, operador, umbral, activa, profesional_id, autorizacion_profesional)
        VALUES (%s, %s, %s, %s, 1, %s, 0)
        """,
        (usuario["id"], metrica, operador, umbral, profesional_id),
        devolver_id=True,
    )
    alerta_nueva = consultar_uno("SELECT * FROM alertas WHERE id = %s", (id_alerta,))
    auditoria.registrar_cambio(
        recurso_tipo="alerta",
        recurso_id=id_alerta,
        valor_anterior=None,
        valor_posterior=alerta_nueva,
        resultado="EXITOSO",
    )
    return jsonify(mensaje="Alerta creada.", id=id_alerta), 201


@bp.put("/alertas/<int:id_alerta>")
@login_requerido
@rol_requerido("paciente")
def actualizar_alerta(id_alerta: int):
    usuario = usuario_actual()
    alerta = consultar_uno("SELECT * FROM alertas WHERE id = %s", (id_alerta,))
    if not alerta or alerta["paciente_id"] != usuario["id"]:
        abort(404)
    anterior = dict(alerta)

    datos = request.get_json(silent=True) or {}
    operador = str(datos.get("operador", alerta["operador"]))
    umbral = decimal(datos.get("umbral", alerta["umbral"]), "umbral")
    activa = 1 if bool(datos.get("activa", alerta["activa"])) else 0
    profesional_id = datos.get("profesional_id", alerta["profesional_id"])
    profesional_id = _profesional_valido(entero(profesional_id, "profesional_id") if profesional_id else None)

    if operador not in OPERADORES_ALERTA:
        abort(400, description="Operador inválido.")

    ejecutar(
        """
        UPDATE alertas
        SET operador = %s, umbral = %s, activa = %s, profesional_id = %s,
            autorizacion_profesional = CASE WHEN %s IS NULL THEN 0 ELSE autorizacion_profesional END
        WHERE id = %s
        """,
        (operador, umbral, activa, profesional_id, profesional_id, id_alerta),
    )
    despues = consultar_uno("SELECT * FROM alertas WHERE id = %s", (id_alerta,))
    auditoria.registrar_cambio(
        recurso_tipo="alerta",
        recurso_id=id_alerta,
        valor_anterior=anterior,
        valor_posterior=despues,
        resultado="EXITOSO",
    )
    return jsonify(mensaje="Alerta actualizada.")


@bp.delete("/alertas/<int:id_alerta>")
@login_requerido
@rol_requerido("paciente")
def eliminar_alerta(id_alerta: int):
    usuario = usuario_actual()
    anterior = consultar_uno("SELECT * FROM alertas WHERE id = %s AND paciente_id = %s", (id_alerta, usuario["id"]))
    filas = ejecutar("DELETE FROM alertas WHERE id = %s AND paciente_id = %s", (id_alerta, usuario["id"]))
    if filas == 0:
        abort(404)
    auditoria.registrar_cambio(
        recurso_tipo="alerta",
        recurso_id=id_alerta,
        valor_anterior=anterior,
        valor_posterior=None,
        resultado="EXITOSO",
    )
    return jsonify(mensaje="Alerta eliminada.")


@bp.post("/alertas/<int:id_alerta>/autorizar")
@login_requerido
@rol_requerido("paciente")
def autorizar_profesional(id_alerta: int):
    usuario = usuario_actual()
    datos = request.get_json(silent=True) or {}
    profesional_id = entero(datos.get("profesional_id", 0), "profesional_id")
    if profesional_id <= 0:
        abort(400, description="profesional_id inválido.")
    _profesional_valido(profesional_id)

    anterior = consultar_uno("SELECT * FROM alertas WHERE id = %s AND paciente_id = %s", (id_alerta, usuario["id"]))
    if not anterior:
        abort(404, description="Alerta no encontrada.")
    # rowcount cuenta filas modificadas: si la alerta ya estaba autorizada para
    # ese profesional el UPDATE afecta 0 filas y la operación sigue siendo válida.
    ejecutar(
        """
        UPDATE alertas
        SET profesional_id = %s, autorizacion_profesional = 1
        WHERE id = %s AND paciente_id = %s
        """,
        (profesional_id, id_alerta, usuario["id"]),
    )
    despues = consultar_uno("SELECT * FROM alertas WHERE id = %s", (id_alerta,))
    auditoria.registrar_cambio(
        recurso_tipo="alerta",
        recurso_id=id_alerta,
        valor_anterior=anterior,
        valor_posterior=despues,
        resultado="EXITOSO",
    )
    return jsonify(mensaje="Profesional autorizado.")


@bp.delete("/alertas/<int:id_alerta>/autorizar")
@login_requerido
@rol_requerido("paciente")
def revocar_profesional(id_alerta: int):
    usuario = usuario_actual()
    anterior = consultar_uno("SELECT * FROM alertas WHERE id = %s AND paciente_id = %s", (id_alerta, usuario["id"]))
    if not anterior:
        abort(404, description="Alerta no encontrada.")
    # Igual que en autorizar: 0 filas afectadas puede significar "ya revocada".
    ejecutar(
        """
        UPDATE alertas
        SET autorizacion_profesional = 0
        WHERE id = %s AND paciente_id = %s
        """,
        (id_alerta, usuario["id"]),
    )
    despues = consultar_uno("SELECT * FROM alertas WHERE id = %s", (id_alerta,))
    auditoria.registrar_cambio(
        recurso_tipo="alerta",
        recurso_id=id_alerta,
        valor_anterior=anterior,
        valor_posterior=despues,
        resultado="EXITOSO",
    )
    return jsonify(mensaje="Autorización revocada.")


@bp.get("/alertas/eventos")
@login_requerido
def eventos_alertas():
    usuario = usuario_actual()
    if usuario["rol"] == "paciente":
        filas = consultar(
            """
            SELECT e.*, a.paciente_id, a.profesional_id
            FROM alertas_eventos e
            JOIN alertas a ON a.id = e.alerta_id
            WHERE a.paciente_id = %s
            ORDER BY e.creado_en DESC
            """,
            (usuario["id"],),
        )
        auditoria.registrar_lectura_clinica(recurso_tipo="alertas_eventos", recurso_id=usuario["id"], resultado="EXITOSO")
        return jsonify(eventos=filas)

    if usuario["rol"] == "profesional":
        filas = consultar(
            """
            SELECT e.*, a.paciente_id, a.profesional_id
            FROM alertas_eventos e
            JOIN alertas a ON a.id = e.alerta_id
            WHERE a.profesional_id = %s AND a.autorizacion_profesional = 1
            ORDER BY e.creado_en DESC
            """,
            (usuario["id"],),
        )
        auditoria.registrar_lectura_clinica(recurso_tipo="alertas_eventos", recurso_id=usuario["id"], resultado="EXITOSO")
        return jsonify(eventos=filas)

    abort(403)