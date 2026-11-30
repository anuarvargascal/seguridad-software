"""Módulo de créditos y transferencias."""
from __future__ import annotations

from flask import Blueprint, abort, jsonify, request

from .db import consultar, consultar_uno, ejecutar, transaccion
from .seguridad import login_requerido, usuario_actual
from .utiles import entero, formatear_centavos

bp = Blueprint("creditos", __name__, url_prefix="/api")


@bp.get("/creditos")
@login_requerido
def ver_creditos():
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
    usuario = usuario_actual()
    datos = request.get_json(silent=True) or {}
    email_destino = str(datos.get("email_destino", "")).strip().lower()
    monto = entero(datos.get("monto_centavos", 0), "monto_centavos")
    descripcion = str(datos.get("descripcion", "Transferencia de créditos")).strip()[:255]

    if monto <= 0:
        abort(400, description="monto_centavos debe ser mayor que cero.")

    destino = consultar_uno("SELECT id, email FROM cuentas WHERE email = %s", (email_destino,))
    if not destino:
        abort(404, description="La cuenta destino no existe.")
    if destino["id"] == usuario["id"]:
        abort(409, description="No puede transferirse créditos a sí mismo.")

    ids = sorted([usuario["id"], destino["id"]])

    with transaccion():
        saldos = consultar(
            "SELECT cuenta_id, saldo_centavos FROM saldos WHERE cuenta_id IN (%s, %s) FOR UPDATE",
            (ids[0], ids[1]),
        )
        mapa = {fila["cuenta_id"]: int(fila["saldo_centavos"]) for fila in saldos}
        saldo_origen = mapa.get(usuario["id"], 0)
        saldo_destino = mapa.get(destino["id"], 0)

        if saldo_origen < monto:
            abort(409, description="Saldo insuficiente para transferir.")

        nuevo_origen = saldo_origen - monto
        nuevo_destino = saldo_destino + monto

        ejecutar("UPDATE saldos SET saldo_centavos = %s WHERE cuenta_id = %s", (nuevo_origen, usuario["id"]))
        ejecutar("UPDATE saldos SET saldo_centavos = %s WHERE cuenta_id = %s", (nuevo_destino, destino["id"]))

        referencia = f"tx-{usuario['id']}-{destino['id']}-{monto}"
        ejecutar(
            """
            INSERT INTO movimientos_credito (cuenta_id, tipo, monto_centavos, saldo_resultante_centavos, referencia, descripcion)
            VALUES (%s, 'transferencia_saliente', %s, %s, %s, %s)
            """,
            (usuario["id"], monto, nuevo_origen, referencia, descripcion),
        )
        ejecutar(
            """
            INSERT INTO movimientos_credito (cuenta_id, tipo, monto_centavos, saldo_resultante_centavos, referencia, descripcion)
            VALUES (%s, 'transferencia_entrante', %s, %s, %s, %s)
            """,
            (destino["id"], monto, nuevo_destino, referencia, descripcion),
        )

    return jsonify(mensaje="Transferencia realizada.", saldo_centavos=nuevo_origen, saldo=formatear_centavos(nuevo_origen))
