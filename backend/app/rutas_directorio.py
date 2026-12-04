"""Directorio público de profesionales activos.

Solo aparecen las cuentas con rol ``profesional``, estado ``activo`` y una
solicitud ``aprobada``. La disponibilidad que se cuenta y se muestra es la
futura y todavía ``disponible``.
"""
from flask import Blueprint, jsonify, request

from .seguridad import login_requerido
from .db import consultar

bp = Blueprint("directorio", __name__, url_prefix="/api")


@bp.get("/directorio")
@login_requerido
def directorio():
    """Busca profesionales por nombre (``?q=``) con su disponibilidad futura.

    Devuelve cuántos espacios libres tiene cada uno y el costo más bajo.
    """
    termino = f"%{request.args.get('q', '').strip()}%"
    filas = consultar(
        """
        SELECT
            c.id,
            c.nombre,
            COUNT(d.id) AS disponibilidad_count,
            MIN(d.costo_centavos) AS costo_desde_centavos
        FROM cuentas c
        JOIN solicitudes_profesional s ON s.cuenta_id = c.id AND s.estado = 'aprobada'
        LEFT JOIN disponibilidad d
            ON d.profesional_id = c.id
           AND d.estado = 'disponible'
           AND d.inicio > NOW()
        WHERE c.rol = 'profesional' AND c.estado = 'activo' AND c.nombre LIKE %s
        GROUP BY c.id, c.nombre
        ORDER BY c.nombre
        """,
        (termino,),
    )
    return jsonify(resultados=filas)


@bp.get("/profesionales/<int:id_profesional>/disponibilidad")
@login_requerido
def disponibilidad_profesional(id_profesional: int):
    """Espacios futuros y disponibles de un profesional, ordenados por inicio."""
    filas = consultar(
        """
        SELECT id, profesional_id, inicio, fin, costo_centavos, modalidad, estado
        FROM disponibilidad
        WHERE profesional_id = %s
          AND estado = 'disponible'
          AND inicio > NOW()
        ORDER BY inicio
        """,
        (id_profesional,),
    )
    return jsonify(disponibilidad=filas)