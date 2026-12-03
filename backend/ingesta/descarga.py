"""Descarga del feed GBFS: índice → URL de los feeds → station_information y station_status."""

import logging
import time
from collections.abc import Callable
from dataclasses import dataclass
from datetime import UTC, datetime

import httpx

from backend.comun.config import Configuracion

log = logging.getLogger(__name__)

IDIOMA_PREFERIDO = "es"


class ErrorDescarga(Exception):
    """No se ha podido descargar o interpretar el feed."""


@dataclass
class FeedsDescargados:
    """Lo que devuelve una descarga completa."""

    informacion: dict  # JSON de station_information
    estado: dict  # JSON de station_status
    momento: datetime  # cuándo se descargó (UTC)


def descargar_json(
    cliente: httpx.Client,
    url: str,
    intentos: int = 3,
    espera_inicial: float = 1.0,
    dormir: Callable[[float], None] = time.sleep,
) -> dict:
    """Descarga una URL y devuelve su JSON, reintentando si hay un fallo temporal.

    Espera creciente ("backoff exponencial"): 1 s, 2 s, 4 s... entre intentos,
    para no insistir de golpe a un servidor que está teniendo problemas.
    Los errores 4xx (salvo 429, "demasiadas peticiones") no se reintentan:
    son errores nuestros (URL mal, sin permiso) y repetir no los arregla.
    `dormir` se puede sustituir en los tests para no esperar de verdad.
    """
    for intento in range(1, intentos + 1):
        try:
            respuesta = cliente.get(url)
            respuesta.raise_for_status()
            return respuesta.json()
        except httpx.HTTPStatusError as error:
            codigo = error.response.status_code
            if codigo < 500 and codigo != 429:
                raise ErrorDescarga(f"{url} respondió {codigo}") from error
            ultimo_error: Exception = error
        except (httpx.TransportError, ValueError) as error:
            # TransportError: sin conexión, timeout... · ValueError: la respuesta no es JSON
            ultimo_error = error

        if intento < intentos:
            espera = espera_inicial * 2 ** (intento - 1)
            log.warning(
                "Fallo al descargar %s (intento %d/%d): %s. Reintento en %.0f s",
                url,
                intento,
                intentos,
                ultimo_error,
                espera,
            )
            dormir(espera)

    raise ErrorDescarga(f"{url} falló tras {intentos} intentos: {ultimo_error}") from ultimo_error


def urls_de_feeds(indice: dict) -> dict[str, str]:
    """Lee del índice gbfs.json las URL de cada feed (en español si está disponible)."""
    try:
        idiomas = indice["data"]
        idioma = IDIOMA_PREFERIDO if IDIOMA_PREFERIDO in idiomas else next(iter(idiomas))
        return {feed["name"]: feed["url"] for feed in idiomas[idioma]["feeds"]}
    except (KeyError, TypeError, StopIteration) as error:
        mensaje = f"El índice gbfs.json no tiene el formato esperado: {error!r}"
        raise ErrorDescarga(mensaje) from error


def descargar_feeds(
    config: Configuracion, transporte: httpx.BaseTransport | None = None
) -> FeedsDescargados:
    """Descarga el índice y, a partir de él, los feeds de información y de estado.

    `transporte` solo se usa en los tests: un transporte falso que responde con
    JSON grabados, para probar la descarga completa sin salir a internet.
    """
    cabeceras = {"User-Agent": config.user_agent}
    with httpx.Client(
        timeout=config.timeout_descarga_segundos, headers=cabeceras, transport=transporte
    ) as cliente:
        indice = descargar_json(cliente, config.gbfs_url, config.intentos_descarga)
        urls = urls_de_feeds(indice)
        for necesario in ("station_information", "station_status"):
            if necesario not in urls:
                raise ErrorDescarga(f"El índice no publica el feed '{necesario}'")

        momento = datetime.now(UTC)
        informacion = descargar_json(cliente, urls["station_information"], config.intentos_descarga)
        estado = descargar_json(cliente, urls["station_status"], config.intentos_descarga)
    return FeedsDescargados(informacion=informacion, estado=estado, momento=momento)
