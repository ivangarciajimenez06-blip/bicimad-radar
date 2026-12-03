"""Configuración de los logs: mismo formato en local, en Docker y (más adelante) en AWS."""

import logging


def configurar_logs(nivel: str = "INFO") -> None:
    """Configura el formato y el nivel de los logs de todo el programa."""
    logging.basicConfig(
        level=nivel.upper(),
        format="%(asctime)s %(levelname)-7s %(name)s: %(message)s",
        datefmt="%Y-%m-%d %H:%M:%S",
        force=True,  # reemplaza cualquier configuración anterior
    )
    # httpx escribe una línea por petición en nivel INFO: demasiado ruido.
    logging.getLogger("httpx").setLevel(logging.WARNING)
