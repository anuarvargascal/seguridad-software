"""Endpoints internos para robots C++.

No usan sesión: un ``before_request`` exige la cabecera ``X-Internal-Token`` y la
compara con ``WORKER_TOKEN``. Responden texto plano porque el consumidor es el
robot, no el navegador. Están exentos de rate limit.
"""
from __future__ import annotations

from flask import Blueprint, Response, abort, request

from . import auditoria, correo
from .db import consultar, consultar_uno, ejecutar, transaccion
from .seguridad import token_valido

bp = Blueprint("interno", __name__, url_prefix="/api/internal")


def _dispara(operador: str, valor: float, umbral: float) -> bool:
    """Evalúa la condición de la alerta. Un operador desconocido no dispara."""
    if operador == ">":
        return valor > umbral
    if operador == ">=":
        return valor >= umbral
    if operador == "<":
        return valor < umbral
    if operador == "<=":
        return valor <= umbral
    return False


@bp.before_request
def verificar_token():
    """Rechaza con 401 toda petición sin el token interno correcto."""
    if not token_valido(request.headers.get("X-Internal-Token")):
        abort(401)


@bp.get("/pendientes")
def pendientes():
    """Lista las cuentas pendientes en formato ``id|nombre|email`` por línea."""
    cuentas = consultar("SELECT id, nombre, email FROM cuentas WHERE estado = 'pendiente' ORDER BY id")
    lineas = [f"{c['id']}|{c['nombre']}|{c['email']}" for c in cuentas]
    auditoria.registrar_evento(
        accion="READ",
        recurso_tipo="pendientes_aprobacion",
        recurso_id="listado",
        resultado="EXITOSO",
        origen_evento="sistema",
    )
    return Response("\n".join(lineas) + ("\n" if lineas else ""), mimetype="text/plain")


@bp.post("/aprobaciones/ejecutar")
def ejecutar_aprobaciones():
    """comprueba documentación y prepara la revisión humana.

    El robot NO habilita cuentas profesionales. Solo marca que la documentación
    está completa; la aprobación sigue siendo exclusiva de un administrador.
    """
    revisadas = 0
    completas = 0

    pendientes_prof = consultar(
        """
        SELECT s.id, s.cuenta_id, c.nombre, c.email
        FROM solicitudes_profesional s
        JOIN cuentas c ON c.id = s.cuenta_id
        JOIN perfiles p ON p.cuenta_id = c.id
        WHERE s.estado = 'pendiente'
          AND c.rol = 'profesional'
          AND p.tarjeta_ruta IS NOT NULL
          AND p.fecha_nacimiento IS NOT NULL
          AND c.email IS NOT NULL
        ORDER BY s.id
        """
    )

    with transaccion():
        for fila in pendientes_prof:
            revisadas += 1
            filas = ejecutar(
                """
                UPDATE solicitudes_profesional
                SET documentacion_completa = 1,
                    verificada_por_robot_en = NOW(),
                    origen = 'automatico'
                WHERE id = %s AND estado = 'pendiente'
                """,
                (fila["id"],),
            )
            if filas == 1:
                completas += 1

    for fila in pendientes_prof:
        correo.enviar_una_vez(
            "documentacion_completa",
            str(fila["id"]),
            fila["email"],
            "Documentación recibida",
            (
                f"Hola {fila['nombre']}, su documentación está completa y quedó "
                "pendiente de validación por un administrador."
            ),
        )

    if revisadas > 0 or completas > 0:
        auditoria.registrar_evento(
            accion="ROBOT_DOC_CHECK",
            recurso_tipo="solicitud_profesional",
            recurso_id="lote",
            resultado="EXITOSO",
            valor_posterior={"revisadas": revisadas, "completas": completas},
            origen_evento="sistema",
        )

    return Response(
        f"revisadas={revisadas} completas={completas} pendientes_revision={completas}\n",
        mimetype="text/plain",
    )


@bp.post("/alertas/evaluar")
def evaluar_alertas():
    """Compara cada alerta activa con la última métrica de su paciente.

    El ``INSERT IGNORE`` sobre ``alertas_eventos`` evita repetir el evento y el
    correo para la misma lectura. El profesional solo se notifica si el paciente
    autorizó la alerta y su cuenta sigue activa.
    """
    evaluadas = 0
    disparadas = 0

    alertas = consultar(
        """
        SELECT a.id, a.paciente_id, a.metrica, a.operador, a.umbral, a.profesional_id, a.autorizacion_profesional,
               cp.email AS paciente_email, cp.nombre AS paciente_nombre,
               pr.email AS profesional_email, pr.nombre AS profesional_nombre
        FROM alertas a
        JOIN cuentas cp ON cp.id = a.paciente_id
        LEFT JOIN cuentas pr ON pr.id = a.profesional_id AND pr.rol = 'profesional' AND pr.estado = 'activo'
        WHERE a.activa = 1
        """
    )

    for alerta in alertas:
        evaluadas += 1
        lectura = consultar_uno(
            """
            SELECT id, valor
            FROM metricas
            WHERE cuenta_id = %s AND tipo = %s
            ORDER BY medida_en DESC
            LIMIT 1
            """,
            (alerta["paciente_id"], alerta["metrica"]),
        )
        if not lectura:
            continue
        valor = float(lectura["valor"])
        if not _dispara(alerta["operador"], valor, float(alerta["umbral"])):
            continue

        filas = ejecutar(
            """
            INSERT IGNORE INTO alertas_eventos (alerta_id, metrica_id, valor, operador, umbral)
            VALUES (%s, %s, %s, %s, %s)
            """,
            (alerta["id"], lectura["id"], valor, alerta["operador"], alerta["umbral"]),
        )
        if filas == 0:
            continue

        disparadas += 1
        referencia_base = f"alerta-{alerta['id']}-metrica-{lectura['id']}"
        if correo.enviar_una_vez(
            "alerta_paciente",
            referencia_base,
            alerta["paciente_email"],
            "Alerta de salud disparada",
            f"Hola {alerta['paciente_nombre']}, se disparó su alerta de {alerta['metrica']} con valor {valor}.",
        ):
            ejecutar(
                "UPDATE alertas_eventos SET correo_paciente_en = NOW() WHERE alerta_id = %s AND metrica_id = %s",
                (alerta["id"], lectura["id"]),
            )

        if alerta["autorizacion_profesional"] and alerta["profesional_id"] and alerta["profesional_email"]:
            if correo.enviar_una_vez(
                "alerta_profesional",
                referencia_base,
                alerta["profesional_email"],
                "Alerta de paciente autorizada",
                f"Hola {alerta['profesional_nombre']}, se disparó una alerta de su paciente asociado.",
            ):
                ejecutar(
                    "UPDATE alertas_eventos SET correo_profesional_en = NOW() WHERE alerta_id = %s AND metrica_id = %s",
                    (alerta["id"], lectura["id"]),
                )

    return Response(f"evaluadas={evaluadas} disparadas={disparadas}\n", mimetype="text/plain")