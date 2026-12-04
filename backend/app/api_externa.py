"""Cliente HTTP para la API externa del caso (simulada o real).

Concentra todo el tráfico saliente en un solo punto:
- arma la URL base desde ``EXTERNAL_API_BASE_URL``,
- agrega ``Authorization: Bearer`` solo si ``EXTERNAL_API_KEY`` tiene valor,
- aplica un tiempo máximo de espera de 15 s,
- traduce cualquier fallo de red a ``ErrorApiExterna`` para que la vista decida
  el código HTTP que devuelve al cliente.
"""
import requests
from flask import current_app


class ErrorApiExterna(RuntimeError):
    """Fallo de red o de transporte al hablar con la API externa.

    No representa una respuesta HTTP de error: para eso se revisa el
    ``status_code`` de la respuesta devuelta por ``get`` o ``post``.
    """

    pass


def _encabezados() -> dict:
    """Cabeceras comunes. La llave solo se envía si está configurada."""
    encabezados = {"Accept": "application/json"}
    llave = current_app.config["EXTERNAL_API_KEY"]
    if llave:
        encabezados["Authorization"] = f"Bearer {llave}"
    return encabezados


def url(ruta: str) -> str:
    """Compone la URL absoluta sin duplicar la barra entre base y ruta."""
    return f"{current_app.config['EXTERNAL_API_BASE_URL']}/{ruta.lstrip('/')}"


def get(direccion: str, params: dict | None = None) -> requests.Response:
    """GET con 15 s de espera. Lanza ``ErrorApiExterna`` si falla la red."""
    try:
        return requests.get(direccion, params=params, headers=_encabezados(), timeout=15)
    except requests.RequestException as error:
        raise ErrorApiExterna(str(error)) from error


def post(direccion: str, cuerpo: dict) -> requests.Response:
    """POST con cuerpo JSON y 15 s de espera. Lanza ``ErrorApiExterna`` si falla la red."""
    try:
        return requests.post(direccion, json=cuerpo, headers=_encabezados(), timeout=15)
    except requests.RequestException as error:
        raise ErrorApiExterna(str(error)) from error