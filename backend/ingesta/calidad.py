"""Comprobaciones de calidad sobre los datos ya guardados.

Uso (desde la raíz del repositorio):
    python -m backend.ingesta.calidad
    python -m backend.ingesta.calidad --horas-sin-lecturas 2

Comprueba:
  1. Ejecuciones fallidas o atascadas, y huecos entre ejecuciones mayores que
     el doble del intervalo (la ingesta estuvo parada).
  2. Estaciones sin lecturas recientes.
  3. Lecturas imposibles: bicis + anclajes por encima de la capacidad, o un
     last_reported en el futuro respecto al momento de la descarga.
"""

import argparse
from dataclasses import dataclass
from datetime import datetime, timedelta

import psycopg

from backend.comun.bd import conectar
from backend.comun.config import obtener_configuracion
from backend.comun.logs import configurar_logs

# Una ejecución 'en_curso' más antigua que esto se considera atascada (el proceso murió).
LIMITE_EN_CURSO = timedelta(minutes=30)
# Margen para last_reported "en el futuro" (pequeñas diferencias de reloj son normales).
MARGEN_FUTURO = timedelta(minutes=5)


@dataclass
class ResumenEjecuciones:
    total: int
    correctas: int
    fallidas: int
    en_curso: int
    primera: datetime | None
    ultima: datetime | None
    lecturas_insertadas: int


def resumen_ejecuciones(conexion: psycopg.Connection) -> ResumenEjecuciones:
    fila = conexion.execute(
        """
        SELECT count(*),
               count(*) FILTER (WHERE estado = 'correcta'),
               count(*) FILTER (WHERE estado = 'fallida'),
               count(*) FILTER (WHERE estado = 'en_curso'),
               min(inicio), max(inicio),
               coalesce(sum(lecturas_insertadas), 0)
        FROM ejecuciones_ingesta
        """
    ).fetchone()
    return ResumenEjecuciones(*fila)


def ejecuciones_con_problemas(conexion: psycopg.Connection, ahora: datetime) -> list[tuple]:
    """Ejecuciones fallidas, o 'en_curso' desde hace demasiado (atascadas)."""
    return conexion.execute(
        """
        SELECT id, inicio, estado, error
        FROM ejecuciones_ingesta
        WHERE estado = 'fallida'
           OR (estado = 'en_curso' AND inicio < %(ahora)s - %(limite)s)
        ORDER BY inicio
        """,
        {"ahora": ahora, "limite": LIMITE_EN_CURSO},
    ).fetchall()


def huecos_entre_ejecuciones(conexion: psycopg.Connection, intervalo: timedelta) -> list[tuple]:
    """Pares de ejecuciones consecutivas separadas por más del doble del intervalo."""
    return conexion.execute(
        """
        SELECT anterior, inicio, inicio - anterior AS hueco
        FROM (
            SELECT inicio, lag(inicio) OVER (ORDER BY inicio) AS anterior
            FROM ejecuciones_ingesta
        ) AS consecutivas
        WHERE inicio - anterior > %(limite)s
        ORDER BY inicio
        """,
        {"limite": 2 * intervalo},
    ).fetchall()


def estaciones_sin_lecturas_recientes(
    conexion: psycopg.Connection, ahora: datetime, antiguedad: timedelta
) -> list[tuple]:
    """Estaciones cuya última lectura es anterior a `ahora - antiguedad` (o que no tienen)."""
    return conexion.execute(
        """
        SELECT e.station_id, e.nombre, max(s.last_reported) AS ultima_lectura
        FROM estaciones AS e
        LEFT JOIN estado_estaciones AS s ON s.station_id = e.station_id
        GROUP BY e.station_id, e.nombre
        HAVING max(s.last_reported) IS NULL
            OR max(s.last_reported) < %(ahora)s - %(antiguedad)s
        ORDER BY ultima_lectura NULLS FIRST, e.station_id
        """,
        {"ahora": ahora, "antiguedad": antiguedad},
    ).fetchall()


def lecturas_imposibles(conexion: psycopg.Connection) -> list[tuple]:
    """Lecturas con más bicis + anclajes que la capacidad, o con last_reported futuro."""
    return conexion.execute(
        """
        SELECT s.station_id, s.last_reported, s.bicis_disponibles, s.anclajes_disponibles,
               e.capacidad,
               CASE WHEN s.bicis_disponibles + s.anclajes_disponibles > e.capacidad
                    THEN 'bicis + anclajes > capacidad'
                    ELSE 'last_reported posterior a la descarga' END AS motivo
        FROM estado_estaciones AS s
        JOIN estaciones AS e ON e.station_id = s.station_id
        WHERE s.bicis_disponibles + s.anclajes_disponibles > e.capacidad
           OR s.last_reported > s.descargado_en + %(margen)s
        ORDER BY s.last_reported
        """,
        {"margen": MARGEN_FUTURO},
    ).fetchall()


def ahora_en_bd(conexion: psycopg.Connection) -> datetime:
    """Hora actual según PostgreSQL (con zona horaria)."""
    return conexion.execute("SELECT now()").fetchone()[0]


def imprimir_lista(titulo: str, filas: list[tuple], maximo: int = 15) -> None:
    estado = "OK" if not filas else f"{len(filas)} encontrados"
    print(f"\n[{'✓' if not filas else '!'}] {titulo}: {estado}")
    for fila in filas[:maximo]:
        print("     ", " | ".join(str(valor) for valor in fila))
    if len(filas) > maximo:
        print(f"      ... y {len(filas) - maximo} más")


def main() -> None:
    parser = argparse.ArgumentParser(description="Comprobaciones de calidad de los datos.")
    parser.add_argument(
        "--horas-sin-lecturas",
        type=float,
        default=1.0,
        help="Una estación sin lecturas en estas horas se considera 'sin lecturas recientes'",
    )
    argumentos = parser.parse_args()

    config = obtener_configuracion()
    configurar_logs(config.log_level)
    intervalo = timedelta(minutes=config.intervalo_ingesta_minutos)

    with conectar(configuracion=config) as conexion:
        ahora = ahora_en_bd(conexion)
        resumen = resumen_ejecuciones(conexion)
        problemas = ejecuciones_con_problemas(conexion, ahora)
        huecos = huecos_entre_ejecuciones(conexion, intervalo)
        sin_lecturas = estaciones_sin_lecturas_recientes(
            conexion, ahora, timedelta(hours=argumentos.horas_sin_lecturas)
        )
        imposibles = lecturas_imposibles(conexion)

    print("=== Calidad de los datos de BiciMAD Radar ===")
    print(f"Momento de la comprobación: {ahora:%Y-%m-%d %H:%M:%S %Z}")
    print(
        f"Ejecuciones: {resumen.total} (correctas {resumen.correctas}, "
        f"fallidas {resumen.fallidas}, en curso {resumen.en_curso})"
    )
    if resumen.primera:
        print(
            f"Primera: {resumen.primera:%Y-%m-%d %H:%M} · Última: {resumen.ultima:%Y-%m-%d %H:%M}"
        )
    print(f"Lecturas insertadas en total: {resumen.lecturas_insertadas}")

    imprimir_lista("Ejecuciones fallidas o atascadas", problemas)
    imprimir_lista(f"Huecos entre ejecuciones mayores que {2 * intervalo}", huecos)
    imprimir_lista(
        f"Estaciones sin lecturas en las últimas {argumentos.horas_sin_lecturas:g} h", sin_lecturas
    )
    imprimir_lista("Lecturas imposibles", imposibles)


if __name__ == "__main__":
    main()
