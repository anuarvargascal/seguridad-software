"""Utilidades de dominio para HealthSync.

Reúne los catálogos cerrados del caso (tipos de métrica y operadores de alerta)
y las conversiones numéricas que comparten las vistas, para que el mensaje de
error de un campo inválido sea siempre el mismo.
"""
from __future__ import annotations

from flask import abort

TIPOS_METRICA = ("heart-rate", "step-count", "oxygen-saturation", "sleep-duration")
OPERADORES_ALERTA = (">", ">=", "<", "<=")


def formatear_centavos(valor: int) -> str:
    """Formatea centésimas como texto sin usar coma flotante."""
    numero = int(valor)
    signo = "-" if numero < 0 else ""
    numero = abs(numero)
    return f"{signo}{numero // 100}.{numero % 100:02d}"


def entero(valor, campo: str, defecto: int | None = None) -> int:
    """Convierte a entero. Sin ``defecto`` aborta con 400 nombrando el campo."""
    try:
        return int(valor)
    except (TypeError, ValueError):
        if defecto is not None:
            return defecto
        abort(400, description=f"El campo '{campo}' debe ser un número entero.")


def decimal(valor, campo: str, defecto: float | None = None) -> float:
    """Convierte a número. Sin ``defecto`` aborta con 400 nombrando el campo."""
    try:
        return float(valor)
    except (TypeError, ValueError):
        if defecto is not None:
            return defecto
        abort(400, description=f"El campo '{campo}' debe ser un número.")