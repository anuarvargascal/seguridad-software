"""Panel y operaciones administrativas.

Todas las vistas exigen rol ``admin`` salvo la consulta de auditoría, que también
admite ``auditor``. Aprobar y rechazar son idempotentes: repetir la operación
devuelve 200 con un mensaje en lugar de fallar, y ambas dejan rastro en la
auditoría y notifican al solicitante una sola vez.
"""
from flask import Blueprint, abort, jsonify, request, send_file

from . import auditoria, correo
from .db import consultar, consultar_uno, ejecutar, transaccion
from .seguridad import rol_requerido, usuario_actual

bp = Blueprint("admin", __name__, url_prefix="/api/admin")


def _solicitud_por_id(id_solicitud: int) -> dict:
    """Solicitud con los datos de la cuenta y su tarjeta, o 404 si no existe."""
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
    """Lista solicitudes filtradas por ``?estado=`` (por defecto ``pendiente``)."""
    estado = request.args.get("estado", "pendiente")
    estados_validos = {"pendiente", "aprobada", "rechazada", "todas"}
    if estado not in estados_validos:
        abort(400, description="Parámetro estado inválido.")

    if estado == "todas":
        filas = consultar(
            """
            SELECT s.id, s.cuenta_id, s.estado, s.origen, s.motivo, s.creado_en, s.revisado_en,
                   s.documentacion_completa, s.verificada_por_robot_en, c.nombre, c.email
            FROM solicitudes_profesional s
            JOIN cuentas c ON c.id = s.cuenta_id
            ORDER BY s.creado_en DESC
            """
        )
    else:
        filas = consultar(
            """
            SELECT s.id, s.cuenta_id, s.estado, s.origen, s.motivo, s.creado_en, s.revisado_en,
                   s.documentacion_completa, s.verificada_por_robot_en, c.nombre, c.email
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
    """Entrega la tarjeta profesional adjunta y registra la descarga."""
    solicitud = _solicitud_por_id(id_solicitud)
    if not solicitud["tarjeta_ruta"]:
        abort(404, description="No hay tarjeta cargada para esta solicitud.")
    auditoria.registrar_descarga(recurso_tipo="tarjeta_solicitud", recurso_id=id_solicitud, resultado="EXITOSO")
    return send_file(solicitud["tarjeta_ruta"], mimetype=solicitud["tarjeta_mime"] or "application/octet-stream")


@bp.post("/solicitudes/<int:id_solicitud>/aprobar")
@rol_requerido("admin")
def aprobar_solicitud(id_solicitud: int):
    """Aprueba la solicitud, activa la cuenta y notifica al solicitante.

    La solicitud, la cuenta y el perfil se actualizan en una sola transacción.
    Si ya estaba aprobada responde 200 sin volver a escribir.
    """
    admin = usuario_actual()
    solicitud = _solicitud_por_id(id_solicitud)
    anterior = {
        "id": solicitud["id"],
        "cuenta_id": solicitud["cuenta_id"],
        "estado": solicitud["estado"],
        "origen": solicitud["origen"],
        "motivo": solicitud["motivo"],
    }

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

    solicitud_despues = consultar_uno(
        "SELECT id, cuenta_id, estado, origen, motivo, revisado_por, revisado_en FROM solicitudes_profesional WHERE id = %s",
        (id_solicitud,),
    )
    auditoria.registrar_cambio(
        recurso_tipo="solicitud_profesional",
        recurso_id=id_solicitud,
        valor_anterior=anterior,
        valor_posterior=solicitud_despues,
        resultado="EXITOSO",
    )
    auditoria.registrar_evento(
        accion="ADMIN_APPROVE",
        recurso_tipo="solicitud_profesional",
        recurso_id=id_solicitud,
        resultado="EXITOSO",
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
    """Rechaza la solicitud con un motivo obligatorio y notifica al solicitante.

    Si ya estaba rechazada responde 200 sin volver a escribir.
    """
    admin = usuario_actual()
    solicitud = _solicitud_por_id(id_solicitud)
    anterior = {
        "id": solicitud["id"],
        "cuenta_id": solicitud["cuenta_id"],
        "estado": solicitud["estado"],
        "origen": solicitud["origen"],
        "motivo": solicitud["motivo"],
    }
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

    solicitud_despues = consultar_uno(
        "SELECT id, cuenta_id, estado, origen, motivo, revisado_por, revisado_en FROM solicitudes_profesional WHERE id = %s",
        (id_solicitud,),
    )
    auditoria.registrar_cambio(
        recurso_tipo="solicitud_profesional",
        recurso_id=id_solicitud,
        valor_anterior=anterior,
        valor_posterior=solicitud_despues,
        resultado="EXITOSO",
    )
    auditoria.registrar_evento(
        accion="ADMIN_REJECT",
        recurso_tipo="solicitud_profesional",
        recurso_id=id_solicitud,
        resultado="EXITOSO",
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
    """Cuenta las solicitudes por estado para el panel de administración."""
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


@bp.get("/auditoria")
@rol_requerido("admin", "auditor")
def consultar_auditoria():
    """Consulta paginada de la auditoría con filtros opcionales.

    Acepta ``pagina``, ``por_pagina`` (máximo 200), ``actor_id``, ``accion``,
    ``recurso_tipo``, ``resultado``, ``desde`` y ``hasta``. Los filtros se
    arman como parámetros, nunca interpolando valores en el SQL.
    """
    auditoria.exigir_acceso_auditoria()

    pagina = max(int(request.args.get("pagina", 1)), 1)
    por_pagina = min(max(int(request.args.get("por_pagina", 50)), 1), 200)
    offset = (pagina - 1) * por_pagina

    filtros = []
    params: list = []

    actor_id = request.args.get("actor_id")
    if actor_id:
        filtros.append("actor_id = %s")
        params.append(int(actor_id))

    accion = (request.args.get("accion") or "").strip()
    if accion:
        filtros.append("accion = %s")
        params.append(accion)

    recurso_tipo = (request.args.get("recurso_tipo") or "").strip()
    if recurso_tipo:
        filtros.append("recurso_tipo = %s")
        params.append(recurso_tipo)

    resultado = (request.args.get("resultado") or "").strip().upper()
    if resultado:
        filtros.append("resultado = %s")
        params.append(resultado)

    desde = (request.args.get("desde") or "").strip()
    if desde:
        filtros.append("momento >= %s")
        params.append(desde)

    hasta = (request.args.get("hasta") or "").strip()
    if hasta:
        filtros.append("momento <= %s")
        params.append(hasta)

    where = ""
    if filtros:
        where = " WHERE " + " AND ".join(filtros)

    total = consultar_uno(f"SELECT COUNT(*) AS total FROM auditoria{where}", tuple(params))

    filas = consultar(
        f"""
        SELECT id, actor_id, actor_usuario, actor_rol, accion, recurso_tipo, recurso_id,
               resultado, ip_origen, identificador_peticion, origen_evento, user_agent,
               momento, valor_anterior, valor_posterior
        FROM auditoria
        {where}
        ORDER BY momento DESC, id DESC
        LIMIT %s OFFSET %s
        """,
        tuple([*params, por_pagina, offset]),
    )

    return jsonify(
        pagina=pagina,
        por_pagina=por_pagina,
        total=(total or {}).get("total", 0),
        eventos=filas,
    )