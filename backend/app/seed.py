"""Datos semilla. Se ejecuta una vez en cada arranque (servicio "seed").

Crea la cuenta de administrador (ADMIN_EMAIL / ADMIN_PASSWORD) y las cuentas
de prueba de casos/<caso>/caso.json, todas con SEED_PASSWORD. Si una cuenta ya
existe, no la modifica.

Agregue al final de main() los datos semilla de sus propios módulos
(saldos iniciales, agentes del catálogo, métricas de ejemplo...).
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

from .config import cargar_caso

def parametros_db() -> dict:
    return {
        "host": os.environ.get("DB_HOST", "db"),
        "port": int(os.environ.get("DB_PORT", "3306")),
        "user": os.environ.get("DB_USER", "root"),
        "password": os.environ.get("MYSQL_ROOT_PASSWORD", "root"),
        "database": os.environ.get("MYSQL_DATABASE", "app"),
        "connection_timeout": 5,
    }

def conectar(intentos: int = 30):
    for intento in range(1, intentos + 1):
        try:
            return mysql.connector.connect(**parametros_db(), autocommit=False)
        except mysql.connector.Error as error:
            print(f"[seed] Base de datos no disponible (intento {intento}): {error}", flush=True)
            time.sleep(2)
    raise SystemExit("[seed] No fue posible conectarse a la base de datos.")


def crear_tarjeta_si_no_existe(base_dir: Path, email: str, nombre: str, registro: str) -> tuple[str, str, str]:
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
    ruta = tarjeta[0] if tarjeta else None
    nombre = tarjeta[1] if tarjeta else None
    mime = tarjeta[2] if tarjeta else None
    cur.execute(
        """
        INSERT INTO perfiles (
            cuenta_id, fecha_nacimiento, tarjeta_ruta, tarjeta_nombre_original, tarjeta_mime, codigo_referido, puntos
        ) VALUES (%s, %s, %s, %s, %s, %s, %s)
        ON DUPLICATE KEY UPDATE cuenta_id = VALUES(cuenta_id)
        """,
        (cuenta_id, fecha_nacimiento, ruta, nombre, mime, codigo, puntos),
    )



def main() -> int:
    seed_password = os.environ.get("SEED_PASSWORD", "prueba123")
    admin_password = os.environ.get("ADMIN_PASSWORD", "admin123")

    referido_puntos = int(os.environ.get("REFERIDO_PUNTOS", "100"))
    saldo_admin = int(os.environ.get("SALDO_INICIAL_ADMIN_CENTAVOS", "0"))
    saldo_paciente = int(os.environ.get("SALDO_INICIAL_PACIENTE_CENTAVOS", "50000"))
    saldo_profesional = int(os.environ.get("SALDO_INICIAL_PROFESIONAL_CENTAVOS", "20000"))
    tarifa = int(os.environ.get("TARIFA_CONSULTA_CENTAVOS", "8000"))

    tarjetas_dir = Path(os.environ.get("TARJETAS_DIR", "/var/lib/healthsync/tarjetas"))
    ahora = datetime.utcnow()

    conn = conectar()
    cur = conn.cursor()

    try:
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
        }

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

        # Referido único
        id_ref = ids["paciente1@healthsync.test"]
        id_new = ids["paciente2@healthsync.test"]
        cur.execute(
            "INSERT IGNORE INTO referidos (referidor_id, referido_id, puntos_otorgados) VALUES (%s, %s, %s)",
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
