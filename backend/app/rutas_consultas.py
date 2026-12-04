"""Disponibilidad y flujo de consultas.

El contenido clínico (``diagnostico_resumen`` y ``notas_clinicas``) solo se
selecciona para el paciente y el profesional de la consulta; el administrador
recibe únicamente metadatos. Las métricas del paciente solo se entregan al
profesional cuando el paciente dio su consentimiento.
"""
from __future__ import annotations

from datetime import datetime

from flask import Blueprint, abort, current_app, jsonify, request

from . import auditoria, referidos
from .db import consultar, consultar_uno, ejecutar, transaccion
from .seguridad import login_requerido, rol_requerido, usuario_actual
from .utiles import entero

bp = Blueprint("consultas", __name__, url_prefix="/api")

# Proyección explícita. El contenido clínico solo se selecciona para
# pacientes y profesionales autorizados; el administrador recibe metadatos.
COLUMNAS_METADATA = """
    c.id, c.paciente_id, c.profesional_id, c.disponibilidad_id, c.costo_centavos,
    c.estado, c.consentimiento_metricas, c.consentimiento_en,
    c.iniciada_en, c.finalizada_en, c.creado_en
"""
COLUMNAS_CLINICAS = "c.diagnostico_resumen, c.notas_clinicas"
CAMPOS_CLINICOS = ("diagnostico_resumen", "notas_clinicas")


def _columnas_consulta(incluir_clinico: bool) -> str:
    """Proyección de columnas: agrega las clínicas solo si se piden."""
    columnas = COLUMNAS_METADATA
    if incluir_clinico:
        columnas = f"{columnas}, {COLUMNAS_CLINICAS}"
    return columnas


def _serializar_consulta(consulta: dict, rol: str) -> dict:
    """Excluye el contenido clínico de las respuestas administrativas."""
    if rol != "admin":
        return consulta
    return {clave: valor for clave, valor in consulta.items() if clave not in CAMPOS_CLINICOS}


def _parse_datetime(valor: str, campo: str) -> datetime:
    """Convierte ISO-8601 a fecha. Aborta con 400 si el formato no sirve."""
    try:
        return datetime.fromisoformat(str(valor).replace("Z", "+00:00"))
    except ValueError:
        abort(400, description=f"El campo '{campo}' debe estar en formato ISO-8601.")


def _consulta_visible(id_consulta: int, usuario: dict) -> dict:
    """Consulta que el usuario puede ver, o 404/403 si no le corresponde.

    El administrador la recibe sin campos clínicos; el paciente y el
    profesional solo si participan en ella.
    """
    columnas = _columnas_consulta(usuario["rol"] != "admin")
    consulta = consultar_uno(
        f"""
        SELECT {columnas}, p.nombre AS paciente_nombre, pr.nombre AS profesional_nombre
        FROM consultas c
        JOIN cuentas p ON p.id = c.paciente_id
        JOIN cuentas pr ON pr.id = c.profesional_id
        WHERE c.id = %s
        """,
        (id_consulta,),
    )
    if not consulta:
        abort(404, description="Consulta no encontrada.")
    if usuario["rol"] == "admin":
        return consulta
    if usuario["id"] not in (consulta["paciente_id"], consulta["profesional_id"]):
        abort(403)
    return consulta


@bp.get("/disponibilidad")
@login_requerido
def listar_disponibilidad():
    """Espacios del profesional, o la disponibilidad pública si es paciente."""
    usuario = usuario_actual()
    if usuario["rol"] == "profesional":
        filas = consultar(
            """
            SELECT id, profesional_id, inicio, fin, costo_centavos, modalidad, estado, consulta_id
            FROM disponibilidad
            WHERE profesional_id = %s
            ORDER BY inicio DESC
            """,
            (usuario["id"],),
        )
        return jsonify(disponibilidad=filas)
    if usuario["rol"] == "paciente":
        filas = consultar(
            """
            SELECT d.id, d.profesional_id, d.inicio, d.fin, d.costo_centavos, d.modalidad, c.nombre AS profesional_nombre
            FROM disponibilidad d
            JOIN cuentas c ON c.id = d.profesional_id
            WHERE d.estado = 'disponible' AND d.inicio > NOW()
            ORDER BY d.inicio
            """
        )
        return jsonify(disponibilidad=filas)
    abort(403)


@bp.post("/disponibilidad")
@login_requerido
@rol_requerido("profesional")
def crear_disponibilidad():
    """Publica un espacio de atención con inicio, fin y costo validados."""
    usuario = usuario_actual()
    datos = request.get_json(silent=True) or {}
    inicio = _parse_datetime(datos.get("inicio", ""), "inicio")
    fin = _parse_datetime(datos.get("fin", ""), "fin")
    costo = entero(datos.get("costo_centavos", current_app.config["TARIFA_CONSULTA_CENTAVOS"]), "costo_centavos")

    if fin <= inicio:
        abort(400, description="La fecha de fin debe ser mayor a la de inicio.")
    if inicio <= datetime.now(inicio.tzinfo):
        abort(400, description="La disponibilidad debe estar en el futuro.")
    if costo < 0:
        abort(400, description="El costo no puede ser negativo.")

    solape = consultar_uno(
        """
        SELECT id
        FROM disponibilidad
        WHERE profesional_id = %s
          AND estado IN ('disponible', 'reservado', 'atendido')
          AND NOT (fin <= %s OR inicio >= %s)
        LIMIT 1
        """,
        (usuario["id"], inicio, fin),
    )
    if solape:
        abort(409, description="El horario se solapa con otra disponibilidad.")

    id_nuevo = ejecutar(
        """
        INSERT INTO disponibilidad (profesional_id, inicio, fin, costo_centavos, modalidad, estado)
        VALUES (%s, %s, %s, %s, 'virtual', 'disponible')
        """,
        (usuario["id"], inicio, fin, costo),
        devolver_id=True,
    )
    referidos.registrar_actividad(usuario["id"])
    return jsonify(mensaje="Disponibilidad publicada.", id=id_nuevo), 201


@bp.delete("/disponibilidad/<int:id_disponibilidad>")
@login_requerido
@rol_requerido("profesional")
def eliminar_disponibilidad(id_disponibilidad: int):
    """Elimina un espacio propio que siga ``disponible``."""
    usuario = usuario_actual()
    filas = ejecutar(
        """
        DELETE FROM disponibilidad
        WHERE id = %s AND profesional_id = %s AND estado = 'disponible'
        """,
        (id_disponibilidad, usuario["id"]),
    )
    if filas == 0:
        abort(404, description="No se encontró disponibilidad eliminable.")
    return jsonify(mensaje="Disponibilidad eliminada.")


@bp.post("/consultas")
@login_requerido
@rol_requerido("paciente")
def reservar_consulta():
    """Reserva un espacio disponible y descuenta el costo del saldo del paciente.

    El espacio se marca ``reservado`` en la misma transacción para que dos
    reservas simultáneas no tomen el mismo horario.
    """
    usuario = usuario_actual()
    datos = request.get_json(silent=True) or {}
    disponibilidad_id = entero(datos.get("disponibilidad_id", 0), "disponibilidad_id")
    if disponibilidad_id <= 0:
        abort(400, description="disponibilidad_id es obligatorio.")

    with transaccion():
        espacio = consultar_uno(
            """
            SELECT id, profesional_id, costo_centavos, estado
            FROM disponibilidad
            WHERE id = %s
            FOR UPDATE
            """,
            (disponibilidad_id,),
        )
        if not espacio:
            abort(404, description="Espacio de disponibilidad no encontrado.")
        if espacio["estado"] != "disponible":
            return jsonify(error="El espacio ya no está disponible."), 409

        saldo = consultar_uno("SELECT saldo_centavos FROM saldos WHERE cuenta_id = %s FOR UPDATE", (usuario["id"],))
        saldo_actual = (saldo or {}).get("saldo_centavos", 0)
        costo = int(espacio["costo_centavos"])
        if saldo_actual < costo:
            return jsonify(error="Saldo insuficiente.", saldo_centavos=saldo_actual), 402

        saldo_nuevo = saldo_actual - costo
        ejecutar("UPDATE saldos SET saldo_centavos = %s WHERE cuenta_id = %s", (saldo_nuevo, usuario["id"]))
        ejecutar(
            """
            INSERT INTO movimientos_credito (cuenta_id, tipo, monto_centavos, saldo_resultante_centavos, referencia, descripcion)
            VALUES (%s, 'cobro_consulta', %s, %s, %s, %s)
            """,
            (usuario["id"], costo, saldo_nuevo, str(disponibilidad_id), "Reserva de consulta"),
        )
        consulta_id = ejecutar(
            """
            INSERT INTO consultas (paciente_id, profesional_id, disponibilidad_id, costo_centavos, estado)
            VALUES (%s, %s, %s, %s, 'reservada')
            """,
            (usuario["id"], espacio["profesional_id"], disponibilidad_id, costo),
            devolver_id=True,
        )
        ejecutar(
            "UPDATE disponibilidad SET estado = 'reservado', consulta_id = %s WHERE id = %s",
            (consulta_id, disponibilidad_id),
        )

    referidos.registrar_actividad(usuario["id"])
    return jsonify(mensaje="Consulta reservada.", consulta_id=consulta_id), 201


@bp.get("/consultas")
@login_requerido
def historial_consultas():
    """Consultas del usuario según su rol, sin campos clínicos para el admin."""
    usuario = usuario_actual()
    if usuario["rol"] == "admin":
        filas = consultar(
            f"""
            SELECT {COLUMNAS_METADATA}, p.nombre AS paciente_nombre, pr.nombre AS profesional_nombre
            FROM consultas c
            JOIN cuentas p ON p.id = c.paciente_id
            JOIN cuentas pr ON pr.id = c.profesional_id
            ORDER BY c.creado_en DESC
            """
        )
    elif usuario["rol"] == "paciente":
        filas = consultar(
            f"""
            SELECT {_columnas_consulta(True)}, p.nombre AS paciente_nombre, pr.nombre AS profesional_nombre
            FROM consultas c
            JOIN cuentas p ON p.id = c.paciente_id
            JOIN cuentas pr ON pr.id = c.profesional_id
            WHERE c.paciente_id = %s
            ORDER BY c.creado_en DESC
            """,
            (usuario["id"],),
        )
    elif usuario["rol"] == "profesional":
        filas = consultar(
            f"""
            SELECT {_columnas_consulta(True)}, p.nombre AS paciente_nombre, pr.nombre AS profesional_nombre
            FROM consultas c
            JOIN cuentas p ON p.id = c.paciente_id
            JOIN cuentas pr ON pr.id = c.profesional_id
            WHERE c.profesional_id = %s
            ORDER BY c.creado_en DESC
            """,
            (usuario["id"],),
        )
    else:
        abort(403)
    auditoria.registrar_lectura_clinica(recurso_tipo="consulta", recurso_id="listado", resultado="EXITOSO")
    return jsonify(consultas=[_serializar_consulta(fila, usuario["rol"]) for fila in filas])


@bp.get("/consultas/<int:id_consulta>")
@login_requerido
def detalle_consulta(id_consulta: int):
    """Detalle de una consulta visible para el usuario."""
    usuario = usuario_actual()
    consulta = _consulta_visible(id_consulta, usuario)
    auditoria.registrar_lectura_clinica(recurso_tipo="consulta", recurso_id=id_consulta, resultado="EXITOSO")
    return jsonify(consulta=_serializar_consulta(consulta, usuario["rol"]))


@bp.post("/consultas/<int:id_consulta>/consentimiento")
@login_requerido
@rol_requerido("paciente")
def consentimiento_metricas(id_consulta: int):
    """El paciente autoriza o retira el acceso del profesional a sus métricas."""
    usuario = usuario_actual()
    consulta = _consulta_visible(id_consulta, usuario)
    if consulta["paciente_id"] != usuario["id"]:
        abort(403)

    anterior = {
        "id": consulta["id"],
        "paciente_id": consulta["paciente_id"],
        "profesional_id": consulta["profesional_id"],
        "consentimiento_metricas": consulta["consentimiento_metricas"],
        "consentimiento_en": consulta["consentimiento_en"],
        "estado": consulta["estado"],
    }

    datos = request.get_json(silent=True) or {}
    valor_otorgado = datos.get("otorgado", False)
    if isinstance(valor_otorgado, bool):
        otorgado = valor_otorgado
    elif isinstance(valor_otorgado, str):
        otorgado = valor_otorgado.strip().lower() in {"1", "true", "si", "sí"}
    else:
        otorgado = bool(valor_otorgado)
    if otorgado:
        ejecutar(
            "UPDATE consultas SET consentimiento_metricas = 1, consentimiento_en = NOW() WHERE id = %s",
            (id_consulta,),
        )
    else:
        ejecutar(
            "UPDATE consultas SET consentimiento_metricas = 0, consentimiento_en = NULL WHERE id = %s",
            (id_consulta,),
        )

    consulta_actualizada = consultar_uno(
        "SELECT id, paciente_id, profesional_id, consentimiento_metricas, consentimiento_en, estado FROM consultas WHERE id = %s",
        (id_consulta,),
    )
    auditoria.registrar_cambio(
        recurso_tipo="consentimiento",
        recurso_id=id_consulta,
        valor_anterior=anterior,
        valor_posterior=consulta_actualizada,
        resultado="EXITOSO",
    )
    return jsonify(mensaje="Consentimiento actualizado.")


@bp.get("/consultas/<int:id_consulta>/metricas")
@login_requerido
@rol_requerido("profesional")
def metricas_consulta(id_consulta: int):
    """Métricas del paciente para el profesional, solo con consentimiento vigente."""
    usuario = usuario_actual()
    consulta = _consulta_visible(id_consulta, usuario)
    if consulta["profesional_id"] != usuario["id"]:
        abort(403)
    if not consulta["consentimiento_metricas"]:
        abort(403, description="El paciente no ha otorgado consentimiento.")

    metricas = consultar(
        """
        SELECT m.id, m.tipo, m.valor, m.unidad, m.medida_en
        FROM metricas m
        JOIN disponibilidad d ON d.id = %s
        WHERE m.cuenta_id = %s
          AND m.medida_en >= d.inicio - INTERVAL %s DAY
          AND m.medida_en <= GREATEST(d.fin, COALESCE(%s, d.fin))
        ORDER BY m.medida_en DESC
        LIMIT 200
        """,
        (
            consulta["disponibilidad_id"],
            consulta["paciente_id"],
            current_app.config["IMPORTACION_DIAS_MAX"],
            consulta["finalizada_en"],
        ),
    )
    auditoria.registrar_lectura_clinica(recurso_tipo="metricas_consulta", recurso_id=id_consulta, resultado="EXITOSO")
    return jsonify(metricas=metricas)


@bp.post("/consultas/<int:id_consulta>/iniciar")
@login_requerido
@rol_requerido("profesional")
def iniciar_consulta(id_consulta: int):
    """Marca la consulta como ``en_curso`` y registra la hora de inicio."""
    usuario = usuario_actual()
    consulta = _consulta_visible(id_consulta, usuario)
    if consulta["profesional_id"] != usuario["id"]:
        abort(403)
    filas = ejecutar(
        "UPDATE consultas SET estado = 'en_curso', iniciada_en = NOW() WHERE id = %s AND estado = 'reservada'",
        (id_consulta,),
    )
    if filas == 0:
        abort(409, description="Solo se puede iniciar una consulta reservada.")
    return jsonify(mensaje="Consulta iniciada.")


@bp.put("/consultas/<int:id_consulta>/atencion")
@login_requerido
@rol_requerido("profesional")
def actualizar_atencion(id_consulta: int):
    """Guarda diagnóstico y notas clínicas de la consulta en curso."""
    usuario = usuario_actual()
    consulta = _consulta_visible(id_consulta, usuario)
    if consulta["profesional_id"] != usuario["id"]:
        abort(403)

    datos = request.get_json(silent=True) or {}
    diagnostico = str(datos.get("diagnostico_resumen", "")).strip()
    notas = str(datos.get("notas_clinicas", "")).strip()
    filas = ejecutar(
        "UPDATE consultas SET diagnostico_resumen = %s, notas_clinicas = %s WHERE id = %s AND estado = 'en_curso'",
        (diagnostico or None, notas or None, id_consulta),
    )
    if filas == 0 and consulta["estado"] != "en_curso":
        abort(409, description="Solo se puede registrar la atención de una consulta en curso.")
    return jsonify(mensaje="Atención actualizada.")


@bp.post("/consultas/<int:id_consulta>/finalizar")
@login_requerido
@rol_requerido("profesional")
def finalizar_consulta(id_consulta: int):
    """Cierra la consulta y libera el espacio como ``atendido``."""
    usuario = usuario_actual()
    consulta = _consulta_visible(id_consulta, usuario)
    if consulta["profesional_id"] != usuario["id"]:
        abort(403)

    with transaccion():
        filas = ejecutar(
            "UPDATE consultas SET estado = 'finalizada', finalizada_en = NOW() WHERE id = %s AND estado = 'en_curso'",
            (id_consulta,),
        )
        if filas == 0:
            abort(409, description="Solo se puede finalizar una consulta en curso.")
        ejecutar(
            "UPDATE disponibilidad SET estado = 'atendido' WHERE id = %s",
            (consulta["disponibilidad_id"],),
        )

    return jsonify(mensaje="Consulta finalizada.")