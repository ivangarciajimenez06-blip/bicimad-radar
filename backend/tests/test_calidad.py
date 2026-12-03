"""Tests de las comprobaciones de calidad (base de datos de pruebas, sin internet)."""

from datetime import timedelta

import pytest

from backend.ingesta import calidad
from backend.ingesta.proceso import ejecutar_ingesta
from backend.tests.conftest import MOMENTO_PRUEBA, descarga_falsa

INTERVALO = timedelta(minutes=5)


@pytest.fixture
def con_datos(conexion, config, json_informacion, json_estado):
    """Base de pruebas con una ingesta correcta de los datos grabados."""
    ejecutar_ingesta(conexion, config, descargar=descarga_falsa(json_informacion, json_estado))
    return conexion


def insertar_ejecucion(conexion, inicio, estado="correcta", error=None) -> None:
    fin = None if estado == "en_curso" else inicio
    conexion.execute(
        "INSERT INTO ejecuciones_ingesta (inicio, fin, estado, error) VALUES (%s, %s, %s, %s)",
        (inicio, fin, estado, error),
    )


def test_datos_reales_sin_lecturas_imposibles(con_datos):
    assert calidad.lecturas_imposibles(con_datos) == []


def test_detecta_bicis_mas_anclajes_por_encima_de_la_capacidad(con_datos):
    con_datos.execute(
        "UPDATE estado_estaciones SET bicis_disponibles = 500 WHERE station_id = '1406'"
    )
    imposibles = calidad.lecturas_imposibles(con_datos)
    assert [(fila[0], fila[-1]) for fila in imposibles] == [
        ("1406", "bicis + anclajes > capacidad")
    ]


def test_detecta_last_reported_en_el_futuro(con_datos):
    con_datos.execute(
        "UPDATE estado_estaciones SET last_reported = descargado_en + interval '1 day' "
        "WHERE station_id = '1406'"
    )
    imposibles = calidad.lecturas_imposibles(con_datos)
    assert [fila[-1] for fila in imposibles] == ["last_reported posterior a la descarga"]


def test_resumen_y_problemas_de_ejecuciones(conexion):
    insertar_ejecucion(conexion, MOMENTO_PRUEBA)
    insertar_ejecucion(conexion, MOMENTO_PRUEBA + INTERVALO, "fallida", "timeout")
    # En curso desde hace 2 horas: atascada.
    insertar_ejecucion(conexion, MOMENTO_PRUEBA + 2 * INTERVALO, "en_curso")

    resumen = calidad.resumen_ejecuciones(conexion)
    assert (resumen.total, resumen.correctas, resumen.fallidas, resumen.en_curso) == (3, 1, 1, 1)

    ahora = MOMENTO_PRUEBA + timedelta(hours=2)
    problemas = calidad.ejecuciones_con_problemas(conexion, ahora)
    assert [fila[2] for fila in problemas] == ["fallida", "en_curso"]


def test_una_ejecucion_en_curso_reciente_no_es_un_problema(conexion):
    insertar_ejecucion(conexion, MOMENTO_PRUEBA, "en_curso")
    assert calidad.ejecuciones_con_problemas(conexion, MOMENTO_PRUEBA + timedelta(minutes=1)) == []


def test_detecta_huecos_mayores_que_el_doble_del_intervalo(conexion):
    for minutos in (0, 5, 10, 30, 35):  # entre 10 y 30 hay un hueco de 20 min (> 10)
        insertar_ejecucion(conexion, MOMENTO_PRUEBA + timedelta(minutes=minutos))
    huecos = calidad.huecos_entre_ejecuciones(conexion, INTERVALO)
    assert len(huecos) == 1
    assert huecos[0][2] == timedelta(minutes=20)


def test_estaciones_sin_lecturas_recientes(con_datos, json_estado):
    ultima_del_feed = max(e["last_reported"] for e in json_estado["data"]["stations"])
    # Justo después de la descarga: solo aparecen la estación virtual (sin lecturas)
    # y las que llevaban más de 1 hora sin informar en el feed grabado.
    ahora = MOMENTO_PRUEBA
    sin_lecturas = calidad.estaciones_sin_lecturas_recientes(con_datos, ahora, timedelta(hours=1))
    ids = [fila[0] for fila in sin_lecturas]
    assert ids[0] == "2477"  # nunca ha tenido lecturas: sale la primera
    esperadas_antiguas = {
        e["station_id"]
        for e in json_estado["data"]["stations"]
        if 0 < e["last_reported"] < MOMENTO_PRUEBA.timestamp() - 3600
    }
    assert set(ids[1:]) == esperadas_antiguas

    # Un día después, ninguna tiene lecturas recientes.
    assert ultima_del_feed < (MOMENTO_PRUEBA + timedelta(days=1)).timestamp()
    todas = calidad.estaciones_sin_lecturas_recientes(
        con_datos, MOMENTO_PRUEBA + timedelta(days=1), timedelta(hours=1)
    )
    assert len(todas) == 679
