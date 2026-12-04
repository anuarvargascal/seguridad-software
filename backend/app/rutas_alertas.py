"""Módulo de alertas configurables.

Una alerta pertenece a un paciente y vigila una métrica con un operador y un
umbral. El paciente puede autorizar a un profesional activo para que la vea; el
robot evalúa las alertas activas y registra un evento por lectura que dispare.

Autorizar y revocar son idempotentes: repetir la operación responde 200.
"""
from __future__ import annotations

from flask import Blueprint, abort, jsonify, request

from . import auditoria
from .db import consultar, consultar_uno, ejecutar
from .seguridad import login_requerido, rol_requerido, usuario_actual
from .utiles import OPERADORES_ALERTA, TIPOS_METRICA, decimal, entero

bp = Blueprint("alertas", __name__, url_prefix="/api")


def _validar_alerta(datos: dict):
    """Valida métrica, operador y umbral. Aborta con 400 si algo no cuadra."""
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
    """Alertas del paciente, o las autorizadas si quien consulta es profesional."""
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
    """Crea una alerta del paciente con su profesional opcional ya validado."""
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
    """Actualiza operador, umbral, estado y profesional de una alerta propia.

    Si se quita el profesional, la autorización vuelve a 0 en la misma
    sentencia.
    """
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
    """Elimina una alerta propia. El 404 se decide por las filas borradas."""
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
    """Autoriza a un profesional activo para ver la alerta.

    La existencia se decide con el ``SELECT`` previo, no con ``rowcount``: si la
    alerta ya estaba autorizada para ese profesional el ``UPDATE`` afecta 0
    filas y la operación sigue siendo válida.
    """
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
    """Retira la autorización. Igual que autorizar, es idempotente."""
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
    """Eventos disparados que puede ver el usuario según su rol."""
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