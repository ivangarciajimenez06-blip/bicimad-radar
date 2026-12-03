"""Escritura en PostgreSQL: estaciones, lecturas y registro de ejecuciones.

Todas las consultas usan parámetros (%(nombre)s): psycopg envía los valores aparte
del texto SQL, así que nunca se puede "inyectar" SQL a través de los datos.
"""

from datetime import datetime

import psycopg
from psycopg import sql

from backend.ingesta.modelos import EstacionGBFS, EstadoGBFS

# Upsert: si la estación no existe, se inserta; si existe, se actualiza,
# pero SOLO si algún dato ha cambiado (así fecha_actualizacion refleja cambios reales).
SQL_UPSERT_ESTACION = """
INSERT INTO estaciones (station_id, nombre, direccion, latitud, longitud, capacidad)
VALUES (%(station_id)s, %(nombre)s, %(direccion)s, %(latitud)s, %(longitud)s, %(capacidad)s)
ON CONFLICT (station_id) DO UPDATE SET
    nombre = EXCLUDED.nombre,
    direccion = EXCLUDED.direccion,
    latitud = EXCLUDED.latitud,
    longitud = EXCLUDED.longitud,
    capacidad = EXCLUDED.capacidad,
    fecha_actualizacion = now()
WHERE (estaciones.nombre, estaciones.direccion, estaciones.latitud,
       estaciones.longitud, estaciones.capacidad)
    IS DISTINCT FROM
      (EXCLUDED.nombre, EXCLUDED.direccion, EXCLUDED.latitud,
       EXCLUDED.longitud, EXCLUDED.capacidad)
"""

# Si ya existe una lectura con la misma estación y last_reported, no se inserta y no es un error.
SQL_INSERTAR_ESTADO = """
INSERT INTO estado_estaciones (
    station_id, bicis_disponibles, anclajes_disponibles, bicis_averiadas, anclajes_averiados,
    instalada, alquilando, devolviendo, last_reported, descargado_en, ejecucion_id
) VALUES (
    %(station_id)s, %(bicis_disponibles)s, %(anclajes_disponibles)s, %(bicis_averiadas)s,
    %(anclajes_averiados)s, %(instalada)s, %(alquilando)s, %(devolviendo)s,
    %(last_reported)s, %(descargado_en)s, %(ejecucion_id)s
)
ON CONFLICT (station_id, last_reported) DO NOTHING
"""


def guardar_estaciones(conexion: psycopg.Connection, estaciones: list[EstacionGBFS]) -> int:
    """Inserta o actualiza las estaciones. Devuelve cuántas se han insertado o cambiado."""
    parametros = [
        {
            "station_id": e.station_id,
            "nombre": e.name,
            "direccion": e.address or None,
            "latitud": e.lat,
            "longitud": e.lon,
            "capacidad": e.capacity,
        }
        for e in estaciones
    ]
    if not parametros:
        return 0
    with conexion.cursor() as cursor:
        cursor.executemany(SQL_UPSERT_ESTACION, parametros)
        return cursor.rowcount  # suma de filas afectadas de todas las órdenes


def ids_estaciones_guardadas(conexion: psycopg.Connection) -> set[str]:
    """Todos los station_id que existen en la tabla estaciones."""
    filas = conexion.execute("SELECT station_id FROM estaciones").fetchall()
    return {fila[0] for fila in filas}


def guardar_estados(
    conexion: psycopg.Connection,
    estados: list[EstadoGBFS],
    descargado_en: datetime,
    ejecucion_id: int,
) -> int:
    """Inserta las lecturas ignorando duplicados. Devuelve cuántas son nuevas."""
    parametros = [
        {
            "station_id": e.station_id,
            "bicis_disponibles": e.num_bikes_available,
            "anclajes_disponibles": e.num_docks_available,
            "bicis_averiadas": e.num_bikes_disabled,
            "anclajes_averiados": e.num_docks_disabled,
            "instalada": e.is_installed,
            "alquilando": e.is_renting,
            "devolviendo": e.is_returning,
            "last_reported": e.last_reported,
            "descargado_en": descargado_en,
            "ejecucion_id": ejecucion_id,
        }
        for e in estados
    ]
    if not parametros:
        return 0
    with conexion.cursor() as cursor:
        cursor.executemany(SQL_INSERTAR_ESTADO, parametros)
        return cursor.rowcount


def iniciar_ejecucion(conexion: psycopg.Connection) -> int:
    """Crea la fila de la ejecución (estado 'en_curso') y devuelve su id."""
    fila = conexion.execute(
        "INSERT INTO ejecuciones_ingesta (estado) VALUES ('en_curso') RETURNING id"
    ).fetchone()
    return fila[0]


def finalizar_ejecucion(
    conexion: psycopg.Connection,
    ejecucion_id: int,
    estado: str,
    estaciones_guardadas: int | None = None,
    lecturas_insertadas: int | None = None,
    lecturas_duplicadas: int | None = None,
    lecturas_descartadas: int | None = None,
    error: str | None = None,
) -> None:
    """Cierra la ejecución con su estado final ('correcta' o 'fallida') y sus contadores."""
    conexion.execute(
        """
        UPDATE ejecuciones_ingesta SET
            fin = now(),
            estado = %(estado)s,
            estaciones_guardadas = %(estaciones_guardadas)s,
            lecturas_insertadas = %(lecturas_insertadas)s,
            lecturas_duplicadas = %(lecturas_duplicadas)s,
            lecturas_descartadas = %(lecturas_descartadas)s,
            error = %(error)s
        WHERE id = %(id)s
        """,
        {
            "id": ejecucion_id,
            "estado": estado,
            "estaciones_guardadas": estaciones_guardadas,
            "lecturas_insertadas": lecturas_insertadas,
            "lecturas_duplicadas": lecturas_duplicadas,
            "lecturas_descartadas": lecturas_descartadas,
            "error": error,
        },
    )


def contar_filas(conexion: psycopg.Connection) -> dict[str, int]:
    """Nº de filas de cada tabla (para el resumen final)."""
    # Los nombres de tabla no pueden ir como parámetro: se usa sql.Identifier, que los escapa.
    tablas = ["estaciones", "estado_estaciones", "ejecuciones_ingesta"]
    return {
        tabla: conexion.execute(
            sql.SQL("SELECT count(*) FROM {}").format(sql.Identifier(tabla))
        ).fetchone()[0]
        for tabla in tablas
    }
