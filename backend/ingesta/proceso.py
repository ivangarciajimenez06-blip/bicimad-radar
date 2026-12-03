"""Una ejecución completa de la ingesta.

Pasos:
  1. Registrar el inicio en ejecuciones_ingesta (se confirma enseguida: aunque luego
     falle todo, queda constancia de que se intentó).
  2. Descargar los feeds.
  3. Guardar la copia bruta de station_status (capa "raw").
  4. Validar estaciones y lecturas con pydantic (lo inválido se descarta y se cuenta).
  5. En UNA transacción: upsert de estaciones + inserción de lecturas sin duplicados.
  6. Cerrar la ejecución como 'correcta' o 'fallida'.

La descarga y el guardado del bruto se reciben como parámetros ("inyección de
dependencias"): en producción son las funciones reales; en los tests se sustituyen
por funciones que leen los JSON grabados, así los tests no usan internet.
"""

import logging
from collections.abc import Callable
from dataclasses import dataclass
from datetime import datetime
from pathlib import Path

import psycopg

from backend.comun.config import Configuracion
from backend.ingesta import carga
from backend.ingesta.almacen_bruto import guardar_json_bruto
from backend.ingesta.descarga import FeedsDescargados, descargar_feeds
from backend.ingesta.modelos import EstacionGBFS, EstadoGBFS, RespuestaGBFS, validar_filas

log = logging.getLogger(__name__)

FuncionDescarga = Callable[[Configuracion], FeedsDescargados]
FuncionGuardarBruto = Callable[[dict, str, datetime, Path], Path]


@dataclass
class ResultadoIngesta:
    ejecucion_id: int
    correcta: bool
    estaciones_guardadas: int = 0
    lecturas_insertadas: int = 0
    lecturas_duplicadas: int = 0
    lecturas_descartadas: int = 0
    error: str | None = None


def ejecutar_ingesta(
    conexion: psycopg.Connection,
    config: Configuracion,
    descargar: FuncionDescarga = descargar_feeds,
    guardar_bruto: FuncionGuardarBruto = guardar_json_bruto,
) -> ResultadoIngesta:
    """Hace una ingesta completa. Nunca lanza excepciones por fallos de datos o de red:
    las registra como ejecución fallida y devuelve el resultado."""
    ejecucion_id = carga.iniciar_ejecucion(conexion)
    log.info("Ejecución %d: inicio", ejecucion_id)
    resultado = ResultadoIngesta(ejecucion_id=ejecucion_id, correcta=False)

    try:
        # 2. Descarga
        feeds = descargar(config)

        # 3. Copia bruta (antes de validar: guardamos lo que llegó, aunque sea malo)
        ruta = guardar_bruto(
            feeds.estado, "station_status", feeds.momento, config.ruta_datos_brutos
        )
        log.info("Copia bruta guardada en %s", ruta)

        # 4. Validación
        informacion = RespuestaGBFS.desde_json(feeds.informacion)
        estado = RespuestaGBFS.desde_json(feeds.estado)
        estaciones, descartadas_estaciones = validar_filas(informacion.estaciones, EstacionGBFS)
        lecturas, descartadas_lecturas = validar_filas(estado.estaciones, EstadoGBFS)

        # 5. Carga en una sola transacción: o entra todo o no entra nada
        with conexion.transaction():
            resultado.estaciones_guardadas = carga.guardar_estaciones(conexion, estaciones)

            # Una lectura de una estación que no está en la tabla estaciones (porque su
            # información era inválida o no venía) rompería la clave foránea: se descarta.
            conocidas = carga.ids_estaciones_guardadas(conexion)
            lecturas_validas = [lec for lec in lecturas if lec.station_id in conocidas]
            sin_estacion = len(lecturas) - len(lecturas_validas)
            if sin_estacion:
                log.warning("%d lecturas descartadas por estación desconocida", sin_estacion)

            resultado.lecturas_insertadas = carga.guardar_estados(
                conexion, lecturas_validas, feeds.momento, ejecucion_id
            )
        resultado.lecturas_duplicadas = len(lecturas_validas) - resultado.lecturas_insertadas
        resultado.lecturas_descartadas = descartadas_lecturas + sin_estacion
        resultado.correcta = True

        if descartadas_estaciones:
            log.warning("%d estaciones descartadas por datos no válidos", descartadas_estaciones)
        log.info(
            "Ejecución %d correcta: %d estaciones nuevas o cambiadas, %d lecturas nuevas, "
            "%d duplicadas (sin cambios), %d descartadas",
            ejecucion_id,
            resultado.estaciones_guardadas,
            resultado.lecturas_insertadas,
            resultado.lecturas_duplicadas,
            resultado.lecturas_descartadas,
        )
    except Exception as error:  # cualquier fallo: se registra y no se propaga
        resultado.error = f"{type(error).__name__}: {error}"[:2000]
        log.exception("Ejecución %d fallida: %s", ejecucion_id, resultado.error)

    # 6. Cierre de la ejecución
    carga.finalizar_ejecucion(
        conexion,
        ejecucion_id,
        estado="correcta" if resultado.correcta else "fallida",
        estaciones_guardadas=resultado.estaciones_guardadas if resultado.correcta else None,
        lecturas_insertadas=resultado.lecturas_insertadas if resultado.correcta else None,
        lecturas_duplicadas=resultado.lecturas_duplicadas if resultado.correcta else None,
        lecturas_descartadas=resultado.lecturas_descartadas if resultado.correcta else None,
        error=resultado.error,
    )
    return resultado
