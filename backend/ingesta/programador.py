"""Programador local: aplica las migraciones y ejecuta la ingesta cada N minutos.

Es lo que ejecuta el contenedor `ingesta` de Docker Compose. En producción (Bloque 2)
no hará falta: AWS EventBridge lanzará la ingesta cada N minutos.

Uso:
    python -m backend.ingesta.programador
"""

import logging
import signal
import threading
import time

from backend.comun.bd import conectar
from backend.comun.config import obtener_configuracion
from backend.comun.logs import configurar_logs
from backend.comun.migrar import aplicar_migraciones
from backend.ingesta.proceso import ejecutar_ingesta

log = logging.getLogger("backend.ingesta.programador")

# Se "activa" cuando Docker pide parar el contenedor (docker compose stop/down).
parar = threading.Event()


def pedir_parada(numero_senal: int, _marco) -> None:
    log.info("Señal %s recibida: se para tras la ejecución en curso", numero_senal)
    parar.set()


def main() -> None:
    config = obtener_configuracion()
    configurar_logs(config.log_level)
    signal.signal(signal.SIGTERM, pedir_parada)  # la que envía Docker al parar
    signal.signal(signal.SIGINT, pedir_parada)  # Ctrl+C

    with conectar(configuracion=config) as conexion:
        aplicadas = aplicar_migraciones(conexion)
    log.info("Migraciones aplicadas: %s", ", ".join(aplicadas) if aplicadas else "ninguna nueva")

    intervalo = config.intervalo_ingesta_minutos * 60
    log.info("Ingesta cada %d minutos", config.intervalo_ingesta_minutos)

    while not parar.is_set():
        inicio = time.monotonic()
        try:
            # Conexión nueva en cada vuelta: si PostgreSQL se reinicia, la siguiente funciona.
            with conectar(configuracion=config) as conexion:
                ejecutar_ingesta(conexion, config)
        except Exception:
            # Por ejemplo, la base de datos no responde: no se puede ni registrar la ejecución.
            # Se anota en el log y se vuelve a intentar en la siguiente vuelta.
            log.exception("Error inesperado; se reintentará en la próxima ejecución")

        # Se descuenta lo que ha tardado la ejecución para mantener el ritmo de N minutos.
        espera = max(0.0, intervalo - (time.monotonic() - inicio))
        log.info("Próxima ejecución en %.0f s", espera)
        parar.wait(espera)  # como time.sleep, pero se interrumpe al pedir la parada

    log.info("Programador detenido")


if __name__ == "__main__":
    main()
