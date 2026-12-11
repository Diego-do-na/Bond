"""Cliente Ollama local para el tachado de nombres (SPEC D4, sección 5).

Ollama solo refuerza `bond.privacy`: si no responde, Bond funciona igual. Por
eso `generate` nunca lanza excepción: ante cualquier fallo devuelve `None`.

Uso::

    from bond.core.ollama import generate, is_available

    if is_available():
        texto = generate("Tacha los nombres propios de esta línea: ...")
        if texto is None:  # sin respuesta, timeout, HTTP != 200 o JSON inválido
            ...  # conserva la entrada original

Configuración:

- URL por defecto: ``http://localhost:11434`` (variable ``OLLAMA_URL``; en
  producción apunta a la compu de Angel por Tailscale).
- Modelo por defecto: ``OLLAMA_MODEL`` (``qwen3.5:9b``), o el argumento ``model``.
- Cada petición envía ``think: false``, ``stream: false`` y
  ``options: {temperature: 0, seed}``.
- Timeout por defecto de 20 s para ``generate``; 2 s para ``is_available``.

Regla D4: una petición de generación a la vez. Un lock global de módulo
serializa las llamadas a ``generate``. ``is_available`` es una sonda GET ligera
y no toma el lock, para que un endpoint de salud no espere a una generación.

El prompt nunca se escribe en logs: solo el tipo de error y, si lo hubo, el
código HTTP.
"""
from __future__ import annotations

import logging
import threading

import httpx

from bond.core.config import get_settings

logger = logging.getLogger(__name__)

DEFAULT_URL = "http://localhost:11434"
DEFAULT_TIMEOUT = 20.0
AVAILABILITY_TIMEOUT = 2.0
DEFAULT_SEED = 42

# D4: una petición de generación a la vez, en todo el proceso.
_lock = threading.Lock()


def _new_client(timeout: float) -> httpx.Client:
    """Crea el cliente HTTP. Los tests lo sustituyen para usar `httpx.MockTransport`."""
    return httpx.Client(timeout=timeout)


def generate(
    prompt: str,
    *,
    model: str | None = None,
    timeout: float = DEFAULT_TIMEOUT,
    seed: int = DEFAULT_SEED,
) -> str | None:
    """Pide una respuesta completa a Ollama; devuelve el texto sin espacios extremos.

    Devuelve `None` ante timeout, conexión rechazada, HTTP distinto de 200,
    JSON inválido o campo `response` ausente. Nunca lanza excepción de red.
    """
    settings = get_settings()
    url = f"{settings.ollama_url.rstrip('/')}/api/generate"
    body = {
        "model": model or settings.ollama_model,
        "prompt": prompt,
        "think": False,
        "stream": False,
        "options": {"temperature": 0, "seed": seed},
    }
    with _lock:
        try:
            with _new_client(timeout) as client:
                response = client.post(url, json=body)
        except httpx.TimeoutException:
            logger.warning("ollama: timeout tras %.1f s; se devuelve None", timeout)
            return None
        except httpx.HTTPError as exc:
            logger.warning("ollama: error de red (%s); se devuelve None", type(exc).__name__)
            return None

    if response.status_code != 200:
        logger.warning("ollama: HTTP %s; se devuelve None", response.status_code)
        return None
    try:
        payload = response.json()
    except ValueError:
        logger.warning("ollama: respuesta con JSON inválido; se devuelve None")
        return None
    text = payload.get("response") if isinstance(payload, dict) else None
    if not isinstance(text, str):
        logger.warning("ollama: respuesta sin campo 'response'; se devuelve None")
        return None
    return text.strip()


def is_available() -> bool:
    """True si el servidor Ollama responde HTTP 200 en su URL raíz (timeout 2 s)."""
    url = get_settings().ollama_url
    try:
        with _new_client(AVAILABILITY_TIMEOUT) as client:
            response = client.get(url)
    except httpx.HTTPError:
        return False
    return response.status_code == 200
