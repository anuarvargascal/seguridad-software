"""Datos semilla idempotentes para HealthSync fase 1.

Se ejecuta una sola vez como ``python -m app.seed`` desde el servicio ``seed``.
Reglas:
- Si la base ya tiene cuentas, no hace nada: no recrea datos ni vuelve a pedir
  contraseñas.
- Con ``SEED_DEMO=0`` solo crea la cuenta de administrador.
- Con ``SEED_DEMO=1`` agrega las cuentas de prueba, dispositivos, métricas,
  disponibilidad, consultas y alertas descritas en ``casos/healthsync``.
- Todo el trabajo ocurre en una transacción: si algo falla, revierte completo.
"""
from __future__ import annotations

import os
import sys
import time
from datetime import datetime, timedelta
from pathlib import Path

import mysql.connector
from PIL import Image, ImageDraw
from werkzeug.security import generate_password_hash

from .config import parametros_db, validar_password


def conectar(intentos: int = 30):
    """Espera a que la base responda y devuelve la conexión.

    Reintenta cada 2 s hasta ``intentos`` veces, porque el contenedor de MySQL
    puede tardar en aceptar conexiones aunque el servicio ya esté levantado.
    """
    for intento in range(1, intentos + 1):
        try:
            return mysql.connector.connect(**parametros_db(), autocommit=False)
        except mysql.connector.Error as error:
            print(f"[seed] Base de datos no disponible (intento {intento}): {error}", flush=True)
            time.sleep(2)
    raise SystemExit("[seed] No fue posible conectarse a la base de datos.")


def crear_tarjeta_si_no_existe(base_dir: Path, email: str, nombre: str, registro: str) -> tuple[str, str, str]:
    """Genera una tarjeta profesional ficticia en PNG si aún no existe.

    Devuelve ``(ruta, nombre_archivo, mime)`` y deja el archivo con permisos
    ``0640``.
    """
    base_dir.mkdir(parents=True, exist_ok=True)
    ruta = base_dir / f"tarjeta-{email.replace('@', '-').replace('.', '-')}.png"
    if not ruta.exists():
        imagen = Image.new("RGB", (900, 500), color=(245, 248, 255))
        dibujo = ImageDraw.Draw(imagen)
        dibujo.rectangle((20, 20, 880, 480), outline=(10, 60, 140), width=4)
        dibujo.text((50, 80), "TARJETA PROFESIONAL FICTICIA", fill=(0, 0, 0))
        dibujo.text((50, 170), f"Nombre: {nombre}", fill=(0, 0, 0))
        dibujo.text((50, 230), f"Registro: {registro}", fill=(0, 0, 0))
        dibujo.text((50, 290), "Uso exclusivo de pruebas académicas", fill=(0, 0, 0))
        imagen.save(ruta, format="PNG")
        os.chmod(ruta, 0o640)
    return str(ruta), ruta.name, "image/png"


def upsert_cuenta(cur, nombre: str, email: str, password_hash: str, rol: str, estado: str) -> int:
    """Crea la cuenta o conserva la existente, y devuelve su id.

    El ``ON DUPLICATE KEY UPDATE`` no toca la contraseña ni el estado de una
    cuenta ya creada, para no pisar cambios hechos desde la aplicación.
    """
    cur.execute(
        """
        INSERT INTO cuentas (nombre, email, password_hash, rol, estado)
        VALUES (%s, %s, %s, %s, %s)
        ON DUPLICATE KEY UPDATE email = VALUES(email)
        """,
        (nombre, email.lower(), password_hash, rol, estado),
    )
    cur.execute("SELECT id FROM cuentas WHERE email = %s", (email.lower(),))
    return int(cur.fetchone()[0])


def upsert_perfil(cur, cuenta_id: int, fecha_nacimiento: str, codigo: str, puntos: int, tarjeta: tuple[str, str, str] | None):
    """Crea el perfil con el correo ya verificado, o conserva el existente.

    ``tarjeta`` es ``(ruta, nombre_original, mime)`` para profesionales y
    ``None`` para el resto de roles.
    """
    ruta = tarjeta[0] if tarjeta else None
    nombre = tarjeta[1] if tarjeta else None
    mime = tarjeta[2] if tarjeta else None
    cur.execute(
        """
        INSERT INTO perfiles (
            cuenta_id, fecha_nacimiento, tarjeta_ruta, tarjeta_nombre_original, tarjeta_mime,
            codigo_referido, puntos, correo_verificado_en
        ) VALUES (%s, %s, %s, %s, %s, %s, %s, NOW())
        ON DUPLICATE KEY UPDATE cuenta_id = VALUES(cuenta_id)
        """,
        (cuenta_id, fecha_nacimiento, ruta, nombre, mime, codigo, puntos),
    )


def asegurar_saldo_y_apertura(cur, cuenta_id: int, saldo_inicial: int):
    """Crea el saldo y su movimiento de apertura una sola vez.

    La referencia ``apertura-<id>`` evita duplicar el movimiento si el seed se
    vuelve a ejecutar.
    """
    cur.execute(
        """
        INSERT INTO saldos (cuenta_id, saldo_centavos)
        VALUES (%s, %s)
        ON DUPLICATE KEY UPDATE cuenta_id = VALUES(cuenta_id)
        """,
        (cuenta_id, saldo_inicial),
    )

    cur.execute(
        "SELECT id FROM movimientos_credito WHERE cuenta_id = %s AND referencia = %s LIMIT 1",
        (cuenta_id, f"apertura-{cuenta_id}"),
    )
    if cur.fetchone() is None and saldo_inicial > 0:
        cur.execute(
            """
            INSERT INTO movimientos_credito (
                cuenta_id, tipo, monto_centavos, saldo_resultante_centavos, referencia, descripcion
            ) VALUES (%s, 'credito', %s, %s, %s, %s)
            """,
            (cuenta_id, saldo_inicial, saldo_inicial, f"apertura-{cuenta_id}", "Saldo inicial de apertura"),
        )


def asegurar_disponibilidad(cur, profesional_id: int, inicio: datetime, fin: datetime, costo: int):
    """Devuelve el id del espacio con ese horario, creándolo si no existe.

    Si ya existe, solo actualiza el costo para no alterar su estado.
    """
    cur.execute(
        "SELECT id FROM disponibilidad WHERE profesional_id = %s AND inicio = %s AND fin = %s LIMIT 1",
        (profesional_id, inicio, fin),
    )
    fila = cur.fetchone()
    if fila is None:
        cur.execute(
            """
            INSERT INTO disponibilidad (profesional_id, inicio, fin, costo_centavos, modalidad, estado)
            VALUES (%s, %s, %s, %s, 'virtual', 'disponible')
            """,
            (profesional_id, inicio, fin, costo),
        )
        return cur.lastrowid

    cur.execute("UPDATE disponibilidad SET costo_centavos = %s WHERE id = %s", (costo, int(fila[0])))
    return int(fila[0])


def asegurar_alerta(cur, paciente_id: int, metrica: str, operador: str, umbral: float, profesional_id: int | None, autorizada: int):
    """Devuelve el id de la alerta de esa métrica, creándola o actualizándola.

    Hay una sola alerta por paciente y métrica: si ya existe se reescriben
    operador, umbral, profesional y autorización.
    """
    cur.execute("SELECT id FROM alertas WHERE paciente_id = %s AND metrica = %s LIMIT 1", (paciente_id, metrica))
    fila = cur.fetchone()
    if fila is None:
        cur.execute(
            """
            INSERT INTO alertas (paciente_id, metrica, operador, umbral, activa, profesional_id, autorizacion_profesional)
            VALUES (%s, %s, %s, %s, 1, %s, %s)
            """,
            (paciente_id, metrica, operador, umbral, profesional_id, autorizada),
        )
        return int(cur.lastrowid)

    alerta_id = int(fila[0])
    cur.execute(
        """
        UPDATE alertas
        SET operador = %s, umbral = %s, activa = 1, profesional_id = %s, autorizacion_profesional = %s
        WHERE id = %s
        """,
        (operador, umbral, profesional_id, autorizada, alerta_id),
    )
    return alerta_id


def main() -> int:
    """Punto de entrada del seed. Devuelve el código de salida del proceso.

    Todo el trabajo va en una transacción: cualquier excepción revierte y se
    propaga para que el contenedor termine con error visible.
    """
    conn = conectar()
    cur = conn.cursor()

    try:
        # Inicialización vs. demostración: si la base ya tiene cuentas, el seed
        # no vuelve a pedir contraseñas ni recrea datos.
        cur.execute("SELECT COUNT(*) FROM cuentas")
        if int(cur.fetchone()[0]) > 0:
            print("[seed] Base ya inicializada; no se recrean cuentas ni datos.", flush=True)
            return 0

        demo = str(os.environ.get("SEED_DEMO", "0")).strip().lower() in ("1", "true", "si", "sí", "yes", "on")

        # Sin valores de respaldo: si faltan o son de ejemplo, el seed aborta.
        admin_password = validar_password("ADMIN_PASSWORD", os.environ.get("ADMIN_PASSWORD", ""))
        seed_password = (
            validar_password("SEED_PASSWORD", os.environ.get("SEED_PASSWORD", "")) if demo else None
        )

        referido_puntos = int(os.environ.get("REFERIDO_PUNTOS", "100"))
        saldo_admin = int(os.environ.get("SALDO_INICIAL_ADMIN_CENTAVOS", "0"))
        saldo_paciente = int(os.environ.get("SALDO_INICIAL_PACIENTE_CENTAVOS", "50000"))
        saldo_profesional = int(os.environ.get("SALDO_INICIAL_PROFESIONAL_CENTAVOS", "20000"))
        tarifa = int(os.environ.get("TARIFA_CONSULTA_CENTAVOS", "8000"))

        tarjetas_dir = Path(os.environ.get("TARJETAS_DIR", "/var/lib/healthsync/tarjetas"))
        ahora = datetime.utcnow()

        cuentas = {
            os.environ.get("ADMIN_EMAIL", "admin@plantilla.test"): {
                "nombre": "Administrador",
                "rol": "admin",
                "estado": "activo",
                "fecha": "1980-01-01",
                "codigo": "HS-ADMIN1",
                "puntos": 0,
                "saldo": saldo_admin,
                "password": admin_password,
            },
        }

        if demo:
            cuentas.update({
                "admin2@healthsync.test": {
                    "nombre": "Administrador Dos",
                    "rol": "admin",
                    "estado": "activo",
                    "fecha": "1985-01-15",
                    "codigo": "HS-ADMIN2",
                    "puntos": 0,
                    "saldo": saldo_admin,
                    "password": seed_password,
                },
                "paciente1@healthsync.test": {
                    "nombre": "Paciente Uno",
                    "rol": "paciente",
                    "estado": "activo",
                    "fecha": "1992-04-12",
                    "codigo": "HS-PAC001",
                    "puntos": 180,
                    "saldo": saldo_paciente,
                    "password": seed_password,
                },
                "paciente2@healthsync.test": {
                    "nombre": "Paciente Dos",
                    "rol": "paciente",
                    "estado": "activo",
                    "fecha": "1995-09-22",
                    "codigo": "HS-PAC002",
                    "puntos": 40,
                    "saldo": saldo_paciente,
                    "password": seed_password,
                },
                "profesional1@healthsync.test": {
                    "nombre": "Profesional Uno",
                    "rol": "profesional",
                    "estado": "activo",
                    "fecha": "1988-07-03",
                    "codigo": "HS-PRO001",
                    "puntos": 20,
                    "saldo": saldo_profesional,
                    "password": seed_password,
                },
                "profesional2@healthsync.test": {
                    "nombre": "Profesional Dos",
                    "rol": "profesional",
                    "estado": "activo",
                    "fecha": "1990-11-10",
                    "codigo": "HS-PRO002",
                    "puntos": 15,
                    "saldo": saldo_profesional,
                    "password": seed_password,
                },
                "profesional3@healthsync.test": {
                    "nombre": "Profesional Tres",
                    "rol": "profesional",
                    "estado": "pendiente",
                    "fecha": "1993-06-18",
                    "codigo": "HS-PRO003",
                    "puntos": 0,
                    "saldo": saldo_profesional,
                    "password": seed_password,
                },
            })

        ids = {}
        for email, datos in cuentas.items():
            cuenta_id = upsert_cuenta(
                cur,
                datos["nombre"],
                email,
                generate_password_hash(datos["password"], method="scrypt"),
                datos["rol"],
                datos["estado"],
            )
            ids[email] = cuenta_id

            tarjeta = None
            if datos["rol"] == "profesional":
                tarjeta = crear_tarjeta_si_no_existe(tarjetas_dir, email, datos["nombre"], f"REG-{cuenta_id:06d}")
            upsert_perfil(cur, cuenta_id, datos["fecha"], datos["codigo"], datos["puntos"], tarjeta)
            asegurar_saldo_y_apertura(cur, cuenta_id, datos["saldo"])

            if datos["rol"] == "profesional":
                estado_s = "aprobada" if datos["estado"] == "activo" else "pendiente"
                cur.execute("SELECT id FROM solicitudes_profesional WHERE cuenta_id = %s", (cuenta_id,))
                if cur.fetchone() is None:
                    cur.execute(
                        """
                        INSERT INTO solicitudes_profesional (cuenta_id, estado, origen, revisado_en)
                        VALUES (%s, %s, 'registro', %s)
                        """,
                        (cuenta_id, estado_s, ahora if estado_s == "aprobada" else None),
                    )
                else:
                    pass  # La solicitud existente conserva su estado real.

        if not demo:
            conn.commit()
            print(
                "[seed] Cuenta de administrador creada. SEED_DEMO=0: sin cuentas ni datos de demostración.",
                flush=True,
            )
            return 0

        # Referido único (dato de demostración: ya acreditado).
        id_ref = ids["paciente1@healthsync.test"]
        id_new = ids["paciente2@healthsync.test"]
        cur.execute(
            """
            INSERT IGNORE INTO referidos (referidor_id, referido_id, puntos_otorgados, estado, acreditado_en)
            VALUES (%s, %s, %s, 'acreditado', NOW())
            """,
            (id_ref, id_new, referido_puntos),
        )
        cur.execute("UPDATE perfiles SET referido_por = %s WHERE cuenta_id = %s", (id_ref, id_new))

        # Dispositivos
        id_p1 = ids["paciente1@healthsync.test"]
        cur.execute(
            """
            INSERT INTO dispositivos (cuenta_id, nombre, fabricante, modelo, identificador, estado, vinculado_en)
            VALUES (%s, 'PulsoFit A1', 'PulsoTech', 'A1', 'PF-A1-001', 'vinculado', NOW())
            ON DUPLICATE KEY UPDATE estado = 'vinculado', nombre = VALUES(nombre), fabricante = VALUES(fabricante), modelo = VALUES(modelo)
            """,
            (id_p1,),
        )
        cur.execute(
            """
            INSERT INTO dispositivos (cuenta_id, nombre, fabricante, modelo, identificador, estado, vinculado_en)
            VALUES (%s, 'OxiBand M2', 'OxiWear', 'M2', 'OX-M2-002', 'vinculado', NOW())
            ON DUPLICATE KEY UPDATE estado = 'vinculado', nombre = VALUES(nombre), fabricante = VALUES(fabricante), modelo = VALUES(modelo)
            """,
            (id_p1,),
        )
        cur.execute("SELECT id FROM dispositivos WHERE cuenta_id = %s AND identificador = 'PF-A1-001'", (id_p1,))
        disp_id = int(cur.fetchone()[0])

        # Métricas 4 tipos por 7 días
        base = [
            ("heart-rate", 82.0, "beats/min"),
            ("step-count", 7340.0, "steps"),
            ("oxygen-saturation", 97.0, "%"),
            ("sleep-duration", 7.1, "h"),
        ]
        for dia in range(7):
            momento = ahora - timedelta(days=dia)
            for tipo, valor, unidad in base:
                cur.execute(
                    """
                    INSERT IGNORE INTO metricas (cuenta_id, dispositivo_id, tipo, valor, unidad, medida_en, origen_id)
                    VALUES (%s, %s, %s, %s, %s, %s, %s)
                    """,
                    (id_p1, disp_id, tipo, valor + dia, unidad, momento, f"seed-{tipo}-{dia}"),
                )

        # Disponibilidad futura
        id_prof1 = ids["profesional1@healthsync.test"]
        id_prof2 = ids["profesional2@healthsync.test"]
        slots = []
        for idx, profesional_id in enumerate((id_prof1, id_prof2)):
            for s in range(3):
                inicio = ahora + timedelta(days=idx + s + 1, hours=9 + s)
                fin = inicio + timedelta(minutes=45)
                slot_id = asegurar_disponibilidad(cur, profesional_id, inicio, fin, tarifa + (s * 500))
                slots.append((slot_id, profesional_id, tarifa + (s * 500), inicio))

        # 2 consultas
        id_p2 = ids["paciente2@healthsync.test"]
        slot_hist = min((s for s in slots if s[1] == id_prof1), key=lambda x: x[3])
        slot_res = max((s for s in slots if s[1] == id_prof2), key=lambda x: x[3])

        cur.execute("SELECT id FROM consultas WHERE disponibilidad_id = %s", (slot_hist[0],))
        fila = cur.fetchone()
        if fila is None:
            cur.execute(
                """
                INSERT INTO consultas (
                    paciente_id, profesional_id, disponibilidad_id, costo_centavos, estado,
                    consentimiento_metricas, consentimiento_en, diagnostico_resumen,
                    notas_clinicas, iniciada_en, finalizada_en, creado_en
                ) VALUES (%s, %s, %s, %s, 'finalizada', 1, %s, %s, %s, %s, %s, %s)
                """,
                (
                    id_p1,
                    id_prof1,
                    slot_hist[0],
                    slot_hist[2],
                    ahora - timedelta(days=2, hours=1),
                    "Control evolutivo estable",
                    "Paciente con buena adherencia al tratamiento.",
                    ahora - timedelta(days=2, hours=1),
                    ahora - timedelta(days=2),
                    ahora - timedelta(days=2),
                ),
            )
            consulta_hist_id = int(cur.lastrowid)
        else:
            consulta_hist_id = int(fila[0])
            cur.execute(
                """
                UPDATE consultas
                SET estado = 'finalizada', consentimiento_metricas = 1,
                    diagnostico_resumen = %s, notas_clinicas = %s
                WHERE id = %s
                """,
                ("Control evolutivo estable", "Paciente con buena adherencia al tratamiento.", consulta_hist_id),
            )
        cur.execute("UPDATE disponibilidad SET estado = 'atendido', consulta_id = %s WHERE id = %s", (consulta_hist_id, slot_hist[0]))

        cur.execute("SELECT id FROM consultas WHERE disponibilidad_id = %s", (slot_res[0],))
        fila = cur.fetchone()
        if fila is None:
            cur.execute(
                """
                INSERT INTO consultas (paciente_id, profesional_id, disponibilidad_id, costo_centavos, estado, consentimiento_metricas, creado_en)
                VALUES (%s, %s, %s, %s, 'reservada', 0, %s)
                """,
                (id_p2, id_prof2, slot_res[0], slot_res[2], ahora - timedelta(hours=8)),
            )
            consulta_res_id = int(cur.lastrowid)
        else:
            consulta_res_id = int(fila[0])
            cur.execute("UPDATE consultas SET estado = 'reservada', consentimiento_metricas = 0 WHERE id = %s", (consulta_res_id,))
        cur.execute("UPDATE disponibilidad SET estado = 'reservado', consulta_id = %s WHERE id = %s", (consulta_res_id, slot_res[0]))

        # Alertas y evento
        alerta_1 = asegurar_alerta(cur, id_p1, "heart-rate", ">", 120.0, id_prof1, 1)
        asegurar_alerta(cur, id_p2, "oxygen-saturation", "<", 92.0, None, 0)

        cur.execute(
            "SELECT id, valor FROM metricas WHERE cuenta_id = %s AND tipo = 'heart-rate' ORDER BY medida_en DESC LIMIT 1",
            (id_p1,),
        )
        metrica = cur.fetchone()
        if metrica:
            cur.execute(
                """
                INSERT IGNORE INTO alertas_eventos (alerta_id, metrica_id, valor, operador, umbral, correo_paciente_en, creado_en)
                VALUES (%s, %s, %s, '>', 120, NOW(), NOW())
                """,
                (alerta_1, int(metrica[0]), float(metrica[1])),
            )

        conn.commit()
        print("[seed] Datos HealthSync fase 1 insertados/actualizados correctamente.", flush=True)
        return 0
    except Exception:
        conn.rollback()
        raise
    finally:
        cur.close()
        conn.close()


if __name__ == "__main__":
    sys.exit(main())