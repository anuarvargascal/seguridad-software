"""Rutas de perfil del usuario autenticado."""
from __future__ import annotations

from flask import Blueprint, abort, current_app, jsonify, send_file

from . import auditoria, referidos
from .db import consultar, consultar_uno, ejecutar, transaccion
from .seguridad import login_requerido, usuario_actual
from .utiles import entero

bp = Blueprint("perfil", __name__, url_prefix="/api")


@bp.get("/perfil")
@login_requerido
def ver_perfil():
    """Perfil, saldo y datos de la cuenta de la sesión.

    Antes de leer libera la retención de puntos vencida y registra la lectura
    como acceso a datos personales.
    """
    usuario = usuario_actual()
    referidos.liberar_retencion(usuario["id"])
    perfil = consultar_uno(
        """
        SELECT cuenta_id, fecha_nacimiento, tarjeta_nombre_original, tarjeta_mime,
               aprobado_en, motivo_rechazo, codigo_referido, referido_por, puntos,
               puntos_retenidos, retencion_hasta, correo_verificado_en, premium_hasta
        FROM perfiles WHERE cuenta_id = %s
        """,
        (usuario["id"],),
    )
    saldo = consultar_uno("SELECT saldo_centavos FROM saldos WHERE cuenta_id = %s", (usuario["id"],))
    auditoria.registrar_lectura_clinica(recurso_tipo="perfil", recurso_id=usuario["id"], resultado="EXITOSO")
    return jsonify(usuario=usuario, perfil=perfil, saldo_centavos=(saldo or {}).get("saldo_centavos", 0))


@bp.put("/perfil")
@login_requerido
def actualizar_perfil():
    """Actualiza solo ``nombre`` y ``fecha_nacimiento``.

    Cualquier otro campo del cuerpo se ignora; si no queda ninguno permitido
    responde 400.
    """
    from flask import request

    usuario = usuario_actual()
    datos = request.get_json(silent=True) or {}
    permitidos = {"nombre", "fecha_nacimiento"}
    cambios = {clave: valor for clave, valor in datos.items() if clave in permitidos}
    if not cambios:
        abort(400, description="No hay campos permitidos para actualizar.")

    with transaccion():
        if "nombre" in cambios:
            ejecutar("UPDATE cuentas SET nombre = %s WHERE id = %s", (str(cambios["nombre"]).strip(), usuario["id"]))
        if "fecha_nacimiento" in cambios:
            ejecutar("UPDATE perfiles SET fecha_nacimiento = %s WHERE cuenta_id = %s", (cambios["fecha_nacimiento"], usuario["id"]))

    return jsonify(mensaje="Perfil actualizado correctamente.")


@bp.get("/perfil/tarjeta")
@login_requerido
def ver_tarjeta_propia():
    """Entrega la tarjeta profesional del usuario y registra la descarga."""
    usuario = usuario_actual()
    perfil = consultar_uno(
        "SELECT tarjeta_ruta, tarjeta_mime FROM perfiles WHERE cuenta_id = %s",
        (usuario["id"],),
    )
    if not perfil or not perfil["tarjeta_ruta"]:
        abort(404, description="No hay tarjeta registrada.")
    auditoria.registrar_descarga(recurso_tipo="tarjeta_profesional", recurso_id=usuario["id"], resultado="EXITOSO")
    return send_file(perfil["tarjeta_ruta"], mimetype=perfil["tarjeta_mime"] or "application/octet-stream")


@bp.get("/perfil/referidos")
@login_requerido
def listar_referidos():
    """Cuentas referidas por el usuario, con los puntos otorgados a cada una."""
    usuario = usuario_actual()
    filas = consultar(
        """
        SELECT r.id, r.puntos_otorgados, r.creado_en, c.id AS referido_id, c.nombre, c.email
        FROM referidos r
        JOIN cuentas c ON c.id = r.referido_id
        WHERE r.referidor_id = %s
        ORDER BY r.creado_en DESC
        """,
        (usuario["id"],),
    )
    return jsonify(referidos=filas)


@bp.post("/perfil/canjear-premium")
@login_requerido
def canjear_premium():
    """Canjea puntos por meses premium.

    Solo cuentan los puntos disponibles (``puntos`` menos ``puntos_retenidos``).
    El perfil se lee con ``FOR UPDATE`` dentro de la transacción para que dos
    canjes simultáneos no gasten los mismos puntos; si no alcanzan, responde 409.
    """
    from flask import request

    usuario = usuario_actual()
    datos = request.get_json(silent=True) or {}
    meses = entero(datos.get("meses", 0), "meses")
    if meses <= 0:
        abort(400, description="El número de meses debe ser mayor que cero.")

    puntos_por_mes = current_app.config["PREMIUM_PUNTOS_POR_MES"]
    puntos_requeridos = meses * puntos_por_mes

    referidos.liberar_retencion(usuario["id"])

    with transaccion():
        perfil = consultar_uno(
            "SELECT puntos, puntos_retenidos FROM perfiles WHERE cuenta_id = %s FOR UPDATE",
            (usuario["id"],),
        )
        disponibles = 0 if not perfil else int(perfil["puntos"]) - int(perfil["puntos_retenidos"])
        if not perfil or disponibles < puntos_requeridos:
            abort(409, description="Puntos insuficientes para el canje.")

        ejecutar(
            """
            UPDATE perfiles
            SET puntos = puntos - %s,
                premium_hasta = DATE_ADD(GREATEST(COALESCE(premium_hasta, CURDATE()), CURDATE()), INTERVAL %s MONTH)
            WHERE cuenta_id = %s
            """,
            (puntos_requeridos, meses, usuario["id"]),
        )
        ejecutar(
            "INSERT INTO canjes_premium (cuenta_id, puntos_usados, meses) VALUES (%s, %s, %s)",
            (usuario["id"], puntos_requeridos, meses),
        )

    return jsonify(mensaje="Canje aplicado correctamente.")