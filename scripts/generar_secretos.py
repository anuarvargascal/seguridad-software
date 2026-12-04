#!/usr/bin/env python3
"""Genera secretos aleatorios y los escribe en .env sin imprimirlos.

Uso:
    python scripts/generar_secretos.py            # crea o completa .env
    python scripts/generar_secretos.py --force    # rota todos los secretos

No imprime valores: solo indica qué variables se generaron. No versiona nada.
"""
from __future__ import annotations

import argparse
import re
import secrets
import string
import sys
from pathlib import Path

RAIZ = Path(__file__).resolve().parents[1]
EJEMPLO = RAIZ / ".env.example"
DESTINO = RAIZ / ".env"

# Variables que se generan con token_hex(32) (64 caracteres).
SECRETOS_32 = ("SECRET_KEY", "WORKER_TOKEN", "EXTERNAL_API_KEY")
# Contraseñas de 24 caracteres con alfabeto amplio.
PASSWORDS = (
    "MYSQL_ROOT_PASSWORD",
    "MYSQL_PASSWORD",
    "DB_PASSWORD",
    "ADMIN_PASSWORD",
    "SEED_PASSWORD",
)
ALFABETO = string.ascii_letters + string.digits + "!@#%^*-_=+"


def _password(longitud: int = 24) -> str:
    return "".join(secrets.choice(ALFABETO) for _ in range(longitud))


def _leer(ruta: Path) -> list[str]:
    if not ruta.exists():
        return []
    return ruta.read_text(encoding="utf-8").splitlines()


def _asignar(lineas: list[str], nombre: str, valor: str) -> tuple[list[str], bool]:
    patron = re.compile(rf"^\s*{re.escape(nombre)}\s*=")
    for indice, linea in enumerate(lineas):
        if patron.match(linea):
            lineas[indice] = f"{nombre}={valor}"
            return lineas, True
    lineas.append(f"{nombre}={valor}")
    return lineas, False


def main() -> int:
    parser = argparse.ArgumentParser(description="Genera secretos locales para .env")
    parser.add_argument("--force", action="store_true", help="rota también los valores ya definidos")
    parser.add_argument(
        "--solo",
        default="",
        help="lista separada por comas de variables a rotar (implica --force para esas variables)",
    )
    argumentos = parser.parse_args()
    solo = {nombre.strip() for nombre in argumentos.solo.split(",") if nombre.strip()}
    desconocidas = solo - set(SECRETOS_32) - set(PASSWORDS)
    if desconocidas:
        print("Variables desconocidas en --solo: " + ", ".join(sorted(desconocidas)), file=sys.stderr)
        return 2

    if DESTINO.exists():
        lineas = _leer(DESTINO)
    else:
        lineas = _leer(EJEMPLO)
        if not lineas:
            print("No existe .env ni .env.example.", file=sys.stderr)
            return 1

    generadas: list[str] = []
    conservadas: list[str] = []

    for nombre in SECRETOS_32 + PASSWORDS:
        if solo and nombre not in solo:
            continue
        actual = ""
        for linea in lineas:
            if re.match(rf"^\s*{re.escape(nombre)}\s*=", linea):
                actual = linea.split("=", 1)[1].strip()
                break
        if actual and not argumentos.force and not solo:
            conservadas.append(nombre)
            continue
        valor = secrets.token_hex(32) if nombre in SECRETOS_32 else _password()
        lineas, _ = _asignar(lineas, nombre, valor)
        generadas.append(nombre)

    # DB_PASSWORD y MYSQL_PASSWORD deben coincidir: el backend usa el mismo
    # usuario dedicado que crea la imagen de MySQL.
    valor_app = ""
    for linea in lineas:
        if linea.startswith("MYSQL_PASSWORD="):
            valor_app = linea.split("=", 1)[1]
    if valor_app:
        lineas, _ = _asignar(lineas, "DB_PASSWORD", valor_app)

    DESTINO.write_text("\n".join(lineas) + "\n", encoding="utf-8")
    try:
        DESTINO.chmod(0o600)
    except OSError:
        pass

    print(f"Archivo escrito: {DESTINO}")
    if generadas:
        print("Variables generadas: " + ", ".join(generadas))
    if conservadas:
        print("Variables conservadas (use --force para rotarlas): " + ", ".join(conservadas))
    print("Los valores no se imprimen. No versione .env.")
    return 0


if __name__ == "__main__":
    sys.exit(main())
