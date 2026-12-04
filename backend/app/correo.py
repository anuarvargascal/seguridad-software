"""Envío de correo. En la plantilla todo correo llega a Mailpit.

Dos formas de envío:
- ``enviar`` intenta el envío y devuelve si tuvo éxito; un fallo de SMTP se
  registra en el log y no interrumpe la petición del usuario.
- ``enviar_una_vez`` agrega idempotencia con la tabla ``notificaciones``: el
  ``INSERT IGNORE`` garantiza que un mismo ``(tipo, referencia)`` no genere dos
  correos aunque la acción se repita.
"""
import logging
import smtplib
from email.message import EmailMessage

from flask import current_app

from .db import ejecutar

log = logging.getLogger(__name__)


def enviar(destinatario: str, asunto: str, cuerpo: str) -> bool:
    """Envía un correo de texto plano. Devuelve ``False`` si el SMTP falla."""
    mensaje = EmailMessage()
    mensaje["From"] = current_app.config["MAIL_FROM"]
    mensaje["To"] = destinatario
    mensaje["Subject"] = asunto
    mensaje.set_content(cuerpo)
    try:
        with smtplib.SMTP(current_app.config["SMTP_HOST"], current_app.config["SMTP_PORT"], timeout=5) as smtp:
            smtp.send_message(mensaje)
        return True
    except (OSError, smtplib.SMTPException):
        log.exception("No se pudo enviar el correo '%s'", asunto)
        return False


def enviar_una_vez(tipo: str, referencia: str, destinatario: str, asunto: str, cuerpo: str) -> bool:
    """Envía como máximo un correo por ``(tipo, referencia)``.

    Devuelve ``False`` cuando la notificación ya estaba registrada o cuando el
    envío falló.
    """
    filas = ejecutar(
        "INSERT IGNORE INTO notificaciones (tipo, referencia, destinatario) VALUES (%s, %s, %s)",
        (tipo, referencia, destinatario.lower().strip()),
    )
    if filas == 0:
        return False
    return enviar(destinatario, asunto, cuerpo)