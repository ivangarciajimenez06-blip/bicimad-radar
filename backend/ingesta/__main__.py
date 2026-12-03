"""Punto de entrada: hace UNA ejecución de la ingesta.

Uso (desde la raíz del repositorio, con la base de datos arrancada y migrada):
    python -m backend.ingesta

Devuelve código de salida 0 si ha ido bien y 1 si ha fallado.
"""

import logging
import sys

from backend.comun.bd import conectar
from backend.comun.config import obtener_configuracion
from backend.comun.logs import configurar_logs
from backend.ingesta.carga import contar_filas
from backend.ingesta.proceso import ejecutar_ingesta

log = logging.getLogger("backend.ingesta")


def main() -> int:
    config = obtener_configuracion()
    configurar_logs(config.log_level)
    with conectar(configuracion=config) as conexion:
        resultado = ejecutar_ingesta(conexion, config)
        filas = contar_filas(conexion)
    log.info("Filas por tabla: %s", ", ".join(f"{t}={n}" for t, n in filas.items()))
    return 0 if resultado.correcta else 1


if __name__ == "__main__":
    sys.exit(main())
