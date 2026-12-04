"""Verificación de correo y acreditación de referidos.

Reglas:
- El registro no otorga puntos.
- El referido queda ``pendiente`` hasta que la cuenta referida verifica su
  correo y completa una actividad real.
- La acreditación es transaccional e idempotente: el ``UPDATE`` condicionado a
  ``estado = 'pendiente'`` garantiza que solo una solicitud concurrente gane.
- Los puntos nuevos quedan retenidos ``REFERIDO_RETENCION_DIAS`` días antes de
  poder canjearse.
"""
from __future__ import annotations

import hashlib
import secrets
from datetime import datetime, timedelta

from flask import current_app, url_for

from . import correo
from .db import consultar_uno, ejecutar, transaccion


def hash_token(token: str) -> str:
    """Hash SHA-256 del token de verificación; el valor en claro no se guarda."""
    return hashlib.sha256(token.encode("utf-8")).hexdigest()


def _enlace(token: str) -> str:
    """Enlace de verificación para el correo. No se registra en logs."""
    base = (current_app.config.get("CORS_ORIGINS") or ["http://localhost:8080"])[0].rstrip("/")
    return f"{base}/verificar-correo?token={token}"


def crear_verificacion(cuenta_id: int, email: str, nombre: str) -> bool:
    """Genera un token de un solo uso, guarda su hash y envía el correo."""
    token = secrets.token_urlsafe(32)
    horas = current_app.config["VERIFICACION_EXPIRACION_HORAS"]
    expira = datetime.utcnow() + timedelta(hours=horas)

    with transaccion():
        ejecutar(
            "UPDATE verificaciones_correo SET usado_en = NOW() WHERE cuenta_id = %s AND usado_en IS NULL",
            (cuenta_id,),
        )
        ejecutar(
            "INSERT INTO verificaciones_correo (cuenta_id, token_hash, expira_en) VALUES (%s, %s, %s)",
            (cuenta_id, hash_token(token), expira),
        )

    return correo.enviar(
        email,
        "Verifique su correo en HealthSync",
        (
            f"Hola {nombre}. Para activar su cuenta y participar en el programa de referidos, "
            f"abra este enlace antes de {horas} horas:\n\n{_enlace(token)}\n\n"
            "Si no solicitó este registro, ignore el mensaje."
        ),
    )


def verificar_token(token: str) -> int | None:
    """Marca el token como usado y el correo como verificado. Devuelve la cuenta."""
    if not token:
        return None
    fila = consultar_uno(
        """
        SELECT id, cuenta_id
        FROM verificaciones_correo
        WHERE token_hash = %s AND usado_en IS NULL AND expira_en > NOW()
        """,
        (hash_token(token),),
    )
    if not fila:
        return None

    with transaccion():
        filas = ejecutar(
            "UPDATE verificaciones_correo SET usado_en = NOW() WHERE id = %s AND usado_en IS NULL",
            (fila["id"],),
        )
        if filas != 1:
            return None
        ejecutar(
            "UPDATE perfiles SET correo_verificado_en = NOW() WHERE cuenta_id = %s AND correo_verificado_en IS NULL",
            (fila["cuenta_id"],),
        )

        ejecutar(
            "UPDATE cuentas SET estado = 'activo' WHERE id = %s AND estado = 'pendiente'",
            (fila["cuenta_id"],),
        )
    return int(fila["cuenta_id"])


def reenviar_verificacion(cuenta_id: int, email: str, nombre: str) -> bool:
    """Genera un token nuevo y reenvía el enlace de verificación."""
    return crear_verificacion(cuenta_id, email, nombre)


def liberar_retencion(cuenta_id: int) -> None:
    """Libera puntos cuya retención ya venció. Se llama antes de leer o canjear."""
    ejecutar(
        """
        UPDATE perfiles
        SET puntos_retenidos = 0, retencion_hasta = NULL
        WHERE cuenta_id = %s AND retencion_hasta IS NOT NULL AND retencion_hasta <= NOW()
        """,
        (cuenta_id,),
    )


def puntos_disponibles(cuenta_id: int) -> int:
    """Puntos que el usuario puede gastar: los acreditados menos los retenidos."""
    liberar_retencion(cuenta_id)
    perfil = consultar_uno(
        "SELECT puntos, puntos_retenidos FROM perfiles WHERE cuenta_id = %s",
        (cuenta_id,),
    )
    if not perfil:
        return 0
    return max(0, int(perfil["puntos"]) - int(perfil["puntos_retenidos"]))


def registrar_actividad(cuenta_id: int) -> bool:
    """Acredita el referido pendiente si el correo está verificado.

    Debe invocarse solo después de una actividad real confirmada (reserva de
    consulta, importación con métricas nuevas o publicación de disponibilidad).
    """
    perfil = consultar_uno(
        "SELECT correo_verificado_en FROM perfiles WHERE cuenta_id = %s",
        (cuenta_id,),
    )
    if not perfil or not perfil["correo_verificado_en"]:
        return False

    dias = current_app.config["REFERIDO_RETENCION_DIAS"]
    with transaccion():
        referido = consultar_uno(
            """
            SELECT id, referidor_id, puntos_otorgados
            FROM referidos
            WHERE referido_id = %s AND estado = 'pendiente'
            FOR UPDATE
            """,
            (cuenta_id,),
        )
        if not referido:
            return False

        filas = ejecutar(
            """
            UPDATE referidos
            SET estado = 'acreditado', acreditado_en = NOW()
            WHERE id = %s AND estado = 'pendiente'
            """,
            (referido["id"],),
        )
        if filas != 1:
            return False

        puntos = int(referido["puntos_otorgados"])
        ejecutar(
            """
            UPDATE perfiles
            SET puntos = puntos + %s,
                puntos_retenidos = puntos_retenidos + %s,
                retencion_hasta = DATE_ADD(
                    GREATEST(COALESCE(retencion_hasta, NOW()), NOW()),
                    INTERVAL %s DAY
                )
            WHERE cuenta_id = %s
            """,
            (puntos, puntos, dias, referido["referidor_id"]),
        )
    return True
