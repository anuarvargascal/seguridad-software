"""Panel y operaciones administrativas."""
from flask import Blueprint, abort, jsonify, send_file

from . import correo
from .db import consultar, consultar_uno, ejecutar, transaccion
from .seguridad import rol_requerido, usuario_actual

bp = Blueprint("admin", __name__, url_prefix="/api/admin")


def _solicitud_por_id(id_solicitud: int) -> dict:
    solicitud = consultar_uno(
        """
        SELECT s.id, s.cuenta_id, s.estado, s.origen, s.motivo, c.nombre, c.email,
               p.tarjeta_ruta, p.tarjeta_mime
        FROM solicitudes_profesional s
        JOIN cuentas c ON c.id = s.cuenta_id
        LEFT JOIN perfiles p ON p.cuenta_id = c.id
        WHERE s.id = %s
        """,
        (id_solicitud,),
    )
    if not solicitud:
        abort(404, description="Solicitud no encontrada.")
    return solicitud


@bp.get("/solicitudes")
@rol_requerido("admin")
def listar_solicitudes():
    from flask import request

    estado = request.args.get("estado", "pendiente")
    estados_validos = {"pendiente", "aprobada", "rechazada", "todas"}
    if estado not in estados_validos:
        abort(400, description="Parámetro estado inválido.")

    if estado == "todas":
        filas = consultar(
            """
            SELECT s.id, s.cuenta_id, s.estado, s.origen, s.motivo, s.creado_en, s.revisado_en,
                   c.nombre, c.email
            FROM solicitudes_profesional s
            JOIN cuentas c ON c.id = s.cuenta_id
            ORDER BY s.creado_en DESC
            """
        )
    else:
        filas = consultar(
            """
            SELECT s.id, s.cuenta_id, s.estado, s.origen, s.motivo, s.creado_en, s.revisado_en,
                   c.nombre, c.email
            FROM solicitudes_profesional s
            JOIN cuentas c ON c.id = s.cuenta_id
            WHERE s.estado = %s
            ORDER BY s.creado_en DESC
            """,
            (estado,),
        )
    return jsonify(solicitudes=filas)


@bp.get("/solicitudes/<int:id_solicitud>/tarjeta")
@rol_requerido("admin")
def tarjeta_solicitud(id_solicitud: int):
    solicitud = _solicitud_por_id(id_solicitud)
    if not solicitud["tarjeta_ruta"]:
        abort(404, description="No hay tarjeta cargada para esta solicitud.")
    return send_file(solicitud["tarjeta_ruta"], mimetype=solicitud["tarjeta_mime"] or "application/octet-stream")


@bp.post("/solicitudes/<int:id_solicitud>/aprobar")
@rol_requerido("admin")
def aprobar_solicitud(id_solicitud: int):
    admin = usuario_actual()
    solicitud = _solicitud_por_id(id_solicitud)

    with transaccion():
        if solicitud["estado"] == "aprobada":
            return jsonify(mensaje="La solicitud ya estaba aprobada.")

        ejecutar(
            """
            UPDATE solicitudes_profesional
            SET estado = 'aprobada', revisado_por = %s, revisado_en = NOW(), motivo = NULL
            WHERE id = %s
            """,
            (admin["id"], id_solicitud),
        )
        ejecutar(
            "UPDATE cuentas SET estado = 'activo' WHERE id = %s",
            (solicitud["cuenta_id"],),
        )
        ejecutar(
            """
            UPDATE perfiles
            SET aprobado_en = NOW(), aprobado_por = %s, motivo_rechazo = NULL
            WHERE cuenta_id = %s
            """,
            (admin["id"], solicitud["cuenta_id"]),
        )

    correo.enviar_una_vez(
        "solicitud_aprobada",
        str(id_solicitud),
        solicitud["email"],
        "Solicitud aprobada",
        f"Hola {solicitud['nombre']}, su solicitud de profesional fue aprobada.",
    )
    return jsonify(mensaje="Solicitud aprobada correctamente.")


@bp.post("/solicitudes/<int:id_solicitud>/rechazar")
@rol_requerido("admin")
def rechazar_solicitud(id_solicitud: int):
    from flask import request

    admin = usuario_actual()
    solicitud = _solicitud_por_id(id_solicitud)
    datos = request.get_json(silent=True) or {}
    motivo = str(datos.get("motivo", "")).strip()
    if not motivo:
        abort(400, description="El motivo es obligatorio.")

    with transaccion():
        if solicitud["estado"] == "rechazada":
            return jsonify(mensaje="La solicitud ya estaba rechazada.")

        ejecutar(
            """
            UPDATE solicitudes_profesional
            SET estado = 'rechazada', revisado_por = %s, revisado_en = NOW(), motivo = %s
            WHERE id = %s
            """,
            (admin["id"], motivo, id_solicitud),
        )
        ejecutar("UPDATE cuentas SET estado = 'rechazado' WHERE id = %s", (solicitud["cuenta_id"],))
        ejecutar(
            "UPDATE perfiles SET motivo_rechazo = %s WHERE cuenta_id = %s",
            (motivo, solicitud["cuenta_id"]),
        )

    correo.enviar_una_vez(
        "solicitud_rechazada",
        str(id_solicitud),
        solicitud["email"],
        "Solicitud rechazada",
        f"Hola {solicitud['nombre']}, su solicitud fue rechazada. Motivo: {motivo}",
    )
    return jsonify(mensaje="Solicitud rechazada correctamente.")


@bp.get("/resumen")
@rol_requerido("admin")
def resumen_admin():
    totales = consultar(
        """
        SELECT
            SUM(CASE WHEN estado = 'pendiente' THEN 1 ELSE 0 END) AS pendientes,
            SUM(CASE WHEN estado = 'aprobada' THEN 1 ELSE 0 END) AS aprobadas,
            SUM(CASE WHEN estado = 'rechazada' THEN 1 ELSE 0 END) AS rechazadas
        FROM solicitudes_profesional
        """
    )
    return jsonify(resumen=(totales[0] if totales else {"pendientes": 0, "aprobadas": 0, "rechazadas": 0}))
