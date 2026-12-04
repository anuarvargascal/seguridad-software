"""Módulo de créditos y transferencias.

Una transferencia no mueve saldo al crearse: queda ``pendiente`` y el
destinatario debe confirmarla con el código que recibe por correo. El token se
guarda hasheado y las solicitudes vencidas se marcan ``expirada`` antes de
cualquier operación.
"""
from __future__ import annotations

import hashlib
import secrets
from datetime import datetime, timedelta

from flask import Blueprint, abort, current_app, jsonify, request

from . import auditoria, correo
from .db import consultar, consultar_uno, ejecutar, transaccion
from .seguridad import login_requerido, usuario_actual
from .utiles import entero, formatear_centavos

bp = Blueprint("creditos", __name__, url_prefix="/api")

MENSAJE_SOLICITUD = (
    "Solicitud registrada. El destinatario debe confirmarla para completar la transferencia."
)


def _hash_token(token: str) -> str:
    """Hash SHA-256 del token de confirmación; el valor en claro no se guarda."""
    return hashlib.sha256(token.encode("utf-8")).hexdigest()


def _expirar_vencidas() -> None:
    """Marca como ``expirada`` toda transferencia pendiente ya vencida."""
    ejecutar(
        """
        UPDATE transferencias_pendientes
        SET estado = 'expirada', resuelto_en = NOW()
        WHERE estado = 'pendiente' AND expira_en <= NOW()
        """
    )


@bp.get("/creditos")
@login_requerido
def ver_creditos():
    """Saldo y los últimos 200 movimientos del usuario."""
    usuario = usuario_actual()
    saldo = consultar_uno("SELECT saldo_centavos FROM saldos WHERE cuenta_id = %s", (usuario["id"],))
    movimientos = consultar(
        """
        SELECT id, tipo, monto_centavos, saldo_resultante_centavos, referencia, descripcion, creado_en
        FROM movimientos_credito
        WHERE cuenta_id = %s
        ORDER BY id DESC
        LIMIT 200
        """,
        (usuario["id"],),
    )
    saldo_centavos = int((saldo or {}).get("saldo_centavos", 0))
    return jsonify(saldo_centavos=saldo_centavos, saldo=formatear_centavos(saldo_centavos), movimientos=movimientos)


@bp.post("/creditos/transferir")
@login_requerido
def transferir_creditos():
    """crea una solicitud pendiente sin revelar si el correo existe.

    La respuesta es idéntica (202, misma estructura y mensaje) para un
    destinatario existente y uno inexistente. Los fondos no se descuentan
    hasta que el destinatario confirma.
    """
    usuario = usuario_actual()
    datos = request.get_json(silent=True) or {}
    email_destino = str(datos.get("email_destino", "")).strip().lower()
    monto = entero(datos.get("monto_centavos", 0), "monto_centavos")
    descripcion = str(datos.get("descripcion", "Transferencia de créditos")).strip()[:255] or "Transferencia de créditos"

    if monto <= 0:
        abort(400, description="monto_centavos debe ser mayor que cero.")
    if not email_destino or "@" not in email_destino:
        abort(400, description="El correo destino no es válido.")
    if email_destino == str(usuario["email"]).lower():
        abort(409, description="No puede transferirse créditos a sí mismo.")

    _expirar_vencidas()
    pendientes = consultar_uno(
        """
        SELECT COUNT(*) AS total
        FROM transferencias_pendientes
        WHERE origen_id = %s AND estado = 'pendiente'
        """,
        (usuario["id"],),
    )
    if int((pendientes or {}).get("total", 0)) >= current_app.config["TRANSFERENCIA_MAX_PENDIENTES"]:
        abort(409, description="Tiene demasiadas solicitudes pendientes. Cancele o espere su vencimiento.")

    saldo = consultar_uno("SELECT saldo_centavos FROM saldos WHERE cuenta_id = %s", (usuario["id"],))
    if int((saldo or {}).get("saldo_centavos", 0)) < monto:
        abort(409, description="Saldo insuficiente para transferir.")

    referencia = secrets.token_hex(16)
    token = secrets.token_urlsafe(32)
    horas = current_app.config["TRANSFERENCIA_EXPIRACION_HORAS"]
    expira = datetime.utcnow() + timedelta(hours=horas)

    ejecutar(
        """
        INSERT INTO transferencias_pendientes (
            referencia, origen_id, email_destino, monto_centavos, descripcion,
            estado, token_hash, expira_en
        ) VALUES (%s, %s, %s, %s, %s, 'pendiente', %s, %s)
        """,
        (referencia, usuario["id"], email_destino, monto, descripcion, _hash_token(token), expira),
    )

    # El correo solo se envía si la cuenta existe; la respuesta no cambia.
    destino = consultar_uno("SELECT id, email FROM cuentas WHERE email = %s", (email_destino,))
    if destino:
        correo.enviar(
            destino["email"],
            "Tiene una transferencia de créditos pendiente",
            (
                f"Un usuario desea transferirle {formatear_centavos(monto)} créditos.\n\n"
                f"Confirme la operación antes de {horas} horas con este código:\n\n{token}\n\n"
                "Si no esperaba esta transferencia, ignore el mensaje."
            ),
        )

    auditoria.registrar_evento(
        accion="TRANSFER_REQUEST",
        recurso_tipo="transferencia_pendiente",
        recurso_id=referencia,
        resultado="EXITOSO",
        valor_posterior={"monto_centavos": monto},
    )
    return jsonify(mensaje=MENSAJE_SOLICITUD, estado="pendiente"), 202


@bp.post("/creditos/transferencias/confirmar")
@login_requerido
def confirmar_transferencia():
    """Confirma una transferencia pendiente con el código recibido por correo.

    El token se compara por hash y la transferencia se resuelve dentro de una
    transacción, de modo que el saldo se mueve una sola vez.
    """
    usuario = usuario_actual()
    datos = request.get_json(silent=True) or {}
    token = str(datos.get("token", "")).strip()
    if not token:
        abort(400, description="El código de confirmación es obligatorio.")

    _expirar_vencidas()
    solicitud = consultar_uno(
        """
        SELECT id, referencia, origen_id, email_destino, monto_centavos, descripcion, estado, expira_en
        FROM transferencias_pendientes
        WHERE token_hash = %s
        """,
        (_hash_token(token),),
    )
    if not solicitud:
        abort(404, description="Solicitud no encontrada o expirada.")
    if solicitud["estado"] == "confirmada":
        return jsonify(mensaje="La transferencia ya estaba confirmada.", estado="confirmada")
    if solicitud["estado"] != "pendiente":
        abort(409, description="La solicitud ya no está pendiente.")
    if str(usuario["email"]).lower() != str(solicitud["email_destino"]).lower():
        abort(403)
    if solicitud["origen_id"] == usuario["id"]:
        abort(409, description="No puede confirmar su propia transferencia.")

    monto = int(solicitud["monto_centavos"])
    referencia = f"tr-{solicitud['referencia']}"

    with transaccion():
        filas = ejecutar(
            """
            UPDATE transferencias_pendientes
            SET estado = 'confirmada', resuelto_en = NOW()
            WHERE id = %s AND estado = 'pendiente'
            """,
            (solicitud["id"],),
        )
        if filas != 1:
            return jsonify(mensaje="La transferencia ya estaba confirmada.", estado="confirmada")

        ids = sorted([solicitud["origen_id"], usuario["id"]])
        saldos = consultar(
            "SELECT cuenta_id, saldo_centavos FROM saldos WHERE cuenta_id IN (%s, %s) FOR UPDATE",
            (ids[0], ids[1]),
        )
        mapa = {fila["cuenta_id"]: int(fila["saldo_centavos"]) for fila in saldos}
        saldo_origen = mapa.get(solicitud["origen_id"], 0)
        saldo_destino = mapa.get(usuario["id"], 0)
        if saldo_origen < monto:
            abort(409, description="El origen ya no tiene saldo suficiente para esta transferencia.")

        nuevo_origen = saldo_origen - monto
        nuevo_destino = saldo_destino + monto
        ejecutar("UPDATE saldos SET saldo_centavos = %s WHERE cuenta_id = %s", (nuevo_origen, solicitud["origen_id"]))
        ejecutar("UPDATE saldos SET saldo_centavos = %s WHERE cuenta_id = %s", (nuevo_destino, usuario["id"]))
        ejecutar(
            """
            INSERT INTO movimientos_credito (cuenta_id, tipo, monto_centavos, saldo_resultante_centavos, referencia, descripcion)
            VALUES (%s, 'transferencia_saliente', %s, %s, %s, %s)
            """,
            (solicitud["origen_id"], monto, nuevo_origen, referencia, solicitud["descripcion"]),
        )
        ejecutar(
            """
            INSERT INTO movimientos_credito (cuenta_id, tipo, monto_centavos, saldo_resultante_centavos, referencia, descripcion)
            VALUES (%s, 'transferencia_entrante', %s, %s, %s, %s)
            """,
            (usuario["id"], monto, nuevo_destino, referencia, solicitud["descripcion"]),
        )

    auditoria.registrar_evento(
        accion="TRANSFER_CONFIRM",
        recurso_tipo="transferencia_pendiente",
        recurso_id=solicitud["referencia"],
        resultado="EXITOSO",
        valor_posterior={"monto_centavos": monto},
    )
    return jsonify(mensaje="Transferencia confirmada.", estado="confirmada", saldo_centavos=nuevo_destino)


@bp.post("/creditos/transferencias/cancelar")
@login_requerido
def cancelar_transferencia():
    """Cancela una transferencia pendiente propia antes de que venza."""
    usuario = usuario_actual()
    datos = request.get_json(silent=True) or {}
    referencia = str(datos.get("referencia", "")).strip()
    if not referencia:
        abort(400, description="La referencia es obligatoria.")

    solicitud = consultar_uno(
        """
        SELECT id, referencia, origen_id, estado
        FROM transferencias_pendientes
        WHERE referencia = %s
        """,
        (referencia,),
    )
    if not solicitud or solicitud["origen_id"] != usuario["id"]:
        abort(404, description="Solicitud no encontrada.")
    if solicitud["estado"] == "cancelada":
        return jsonify(mensaje="La solicitud ya estaba cancelada.", estado="cancelada")
    if solicitud["estado"] != "pendiente":
        abort(409, description="La solicitud ya no está pendiente.")

    ejecutar(
        """
        UPDATE transferencias_pendientes
        SET estado = 'cancelada', resuelto_en = NOW()
        WHERE id = %s AND estado = 'pendiente'
        """,
        (solicitud["id"],),
    )
    auditoria.registrar_evento(
        accion="TRANSFER_CANCEL",
        recurso_tipo="transferencia_pendiente",
        recurso_id=referencia,
        resultado="EXITOSO",
    )
    return jsonify(mensaje="Solicitud cancelada.", estado="cancelada")


@bp.get("/creditos/transferencias")
@login_requerido
def listar_transferencias():
    """Listado propio. No indica si el correo destino existe."""
    usuario = usuario_actual()
    _expirar_vencidas()
    salientes = consultar(
        """
        SELECT referencia, email_destino, monto_centavos, descripcion, estado, expira_en, creado_en
        FROM transferencias_pendientes
        WHERE origen_id = %s
        ORDER BY creado_en DESC
        LIMIT 50
        """,
        (usuario["id"],),
    )
    entrantes = consultar(
        """
        SELECT referencia, monto_centavos, descripcion, estado, expira_en, creado_en
        FROM transferencias_pendientes
        WHERE email_destino = %s AND estado = 'pendiente'
        ORDER BY creado_en DESC
        LIMIT 50
        """,
        (str(usuario["email"]).lower(),),
    )
    return jsonify(salientes=salientes, entrantes=entrantes)
