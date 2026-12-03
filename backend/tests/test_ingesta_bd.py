"""Tests de la ingesta completa contra la base de datos de PRUEBAS (Docker), sin internet."""

from backend.comun.migrar import aplicar_migraciones
from backend.ingesta.carga import contar_filas
from backend.ingesta.descarga import ErrorDescarga
from backend.ingesta.proceso import ejecutar_ingesta
from backend.tests.conftest import descarga_falsa


def ultima_ejecucion(conexion) -> dict:
    cursor = conexion.execute("SELECT * FROM ejecuciones_ingesta ORDER BY id DESC LIMIT 1")
    columnas = [c.name for c in cursor.description]
    return dict(zip(columnas, cursor.fetchone(), strict=True))


def test_ingesta_completa_inserta_lo_esperado(conexion, config, json_informacion, json_estado):
    resultado = ejecutar_ingesta(
        conexion, config, descargar=descarga_falsa(json_informacion, json_estado)
    )

    assert resultado.correcta
    assert contar_filas(conexion) == {
        "estaciones": 679,
        "estado_estaciones": 678,  # 679 menos la estación virtual sin last_reported
        "ejecuciones_ingesta": 1,
    }
    ejecucion = ultima_ejecucion(conexion)
    assert ejecucion["estado"] == "correcta"
    assert ejecucion["fin"] is not None
    assert ejecucion["estaciones_guardadas"] == 679
    assert ejecucion["lecturas_insertadas"] == 678
    assert ejecucion["lecturas_descartadas"] == 1
    # Se ha guardado la copia bruta.
    assert len(list(config.ruta_datos_brutos.rglob("*_station_status.json"))) == 1


def test_los_datos_guardados_coinciden_con_el_feed(conexion, config, json_informacion, json_estado):
    ejecutar_ingesta(conexion, config, descargar=descarga_falsa(json_informacion, json_estado))
    original = next(e for e in json_estado["data"]["stations"] if e["station_id"] == "1406")
    fila = conexion.execute(
        "SELECT bicis_disponibles, anclajes_disponibles, alquilando, "
        "extract(epoch FROM last_reported)::bigint FROM estado_estaciones WHERE station_id = %s",
        ("1406",),
    ).fetchone()
    assert fila == (
        original["num_bikes_available"],
        original["num_docks_available"],
        original["is_renting"],
        original["last_reported"],
    )


def test_idempotencia_dos_ingestas_iguales_no_duplican(
    conexion, config, json_informacion, json_estado
):
    descargar = descarga_falsa(json_informacion, json_estado)
    primera = ejecutar_ingesta(conexion, config, descargar=descargar)
    segunda = ejecutar_ingesta(conexion, config, descargar=descargar)

    assert primera.lecturas_insertadas == 678
    assert segunda.correcta
    assert segunda.estaciones_guardadas == 0  # nada ha cambiado
    assert segunda.lecturas_insertadas == 0
    assert segunda.lecturas_duplicadas == 678
    assert contar_filas(conexion) == {
        "estaciones": 679,
        "estado_estaciones": 678,
        "ejecuciones_ingesta": 2,
    }


def test_solo_se_insertan_las_lecturas_nuevas(conexion, config, json_informacion, json_estado):
    ejecutar_ingesta(conexion, config, descargar=descarga_falsa(json_informacion, json_estado))
    # Una estación informa de nuevo 60 s después con una bici menos.
    estacion = json_estado["data"]["stations"][0]
    estacion["last_reported"] += 60
    estacion["num_bikes_available"] = max(estacion["num_bikes_available"] - 1, 0)

    segunda = ejecutar_ingesta(
        conexion, config, descargar=descarga_falsa(json_informacion, json_estado)
    )
    assert segunda.lecturas_insertadas == 1
    assert segunda.lecturas_duplicadas == 677


def test_upsert_actualiza_solo_las_estaciones_que_cambian(
    conexion, config, json_informacion, json_estado
):
    ejecutar_ingesta(conexion, config, descargar=descarga_falsa(json_informacion, json_estado))
    json_informacion["data"]["stations"][0]["capacity"] += 3
    station_id = json_informacion["data"]["stations"][0]["station_id"]

    segunda = ejecutar_ingesta(
        conexion, config, descargar=descarga_falsa(json_informacion, json_estado)
    )
    assert segunda.estaciones_guardadas == 1
    alta, actualizacion, capacidad = conexion.execute(
        "SELECT fecha_alta, fecha_actualizacion, capacidad FROM estaciones WHERE station_id = %s",
        (station_id,),
    ).fetchone()
    assert actualizacion > alta
    assert capacidad == json_informacion["data"]["stations"][0]["capacity"]


def test_datos_malos_se_descartan_sin_romper_la_ejecucion(
    conexion, config, json_informacion, json_estado
):
    json_estado["data"]["stations"][0]["num_bikes_available"] = -4
    json_estado["data"]["stations"][1].pop("is_renting")
    json_informacion["data"]["stations"][2]["lat"] = 41.38  # fuera de Madrid

    resultado = ejecutar_ingesta(
        conexion, config, descargar=descarga_falsa(json_informacion, json_estado)
    )
    assert resultado.correcta
    assert contar_filas(conexion)["estaciones"] == 678
    # 678 válidas - 2 malas - 1 de la estación descartada (no existe en la tabla estaciones)
    assert resultado.lecturas_insertadas == 675
    assert resultado.lecturas_descartadas == 1 + 2 + 1


def test_si_la_descarga_falla_se_registra_como_fallida(conexion, config):
    def descarga_que_falla(_config):
        raise ErrorDescarga("https://ejemplo.test respondió 503")

    resultado = ejecutar_ingesta(conexion, config, descargar=descarga_que_falla)

    assert not resultado.correcta
    ejecucion = ultima_ejecucion(conexion)
    assert ejecucion["estado"] == "fallida"
    assert "503" in ejecucion["error"]
    assert ejecucion["fin"] is not None
    assert contar_filas(conexion)["estado_estaciones"] == 0


def test_un_json_sin_estaciones_se_registra_como_fallida(conexion, config, json_informacion):
    resultado = ejecutar_ingesta(
        conexion, config, descargar=descarga_falsa(json_informacion, {"error": "mantenimiento"})
    )
    assert not resultado.correcta
    assert ultima_ejecucion(conexion)["estado"] == "fallida"
    # La transacción no llegó a empezar: no hay datos a medias.
    assert contar_filas(conexion)["estaciones"] == 0


def test_tras_un_fallo_la_siguiente_ingesta_funciona(
    conexion, config, json_informacion, json_estado
):
    def descarga_que_falla(_config):
        raise ErrorDescarga("sin conexión")

    ejecutar_ingesta(conexion, config, descargar=descarga_que_falla)
    resultado = ejecutar_ingesta(
        conexion, config, descargar=descarga_falsa(json_informacion, json_estado)
    )
    assert resultado.correcta
    assert contar_filas(conexion)["estado_estaciones"] == 678


def test_las_migraciones_no_se_aplican_dos_veces(conexion):
    assert aplicar_migraciones(conexion) == []
