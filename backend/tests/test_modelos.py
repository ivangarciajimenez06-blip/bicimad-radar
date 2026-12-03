"""Tests de los modelos pydantic (no necesitan base de datos ni internet)."""

from datetime import UTC, datetime

import pytest
from pydantic import ValidationError

from backend.ingesta.modelos import EstacionGBFS, EstadoGBFS, RespuestaGBFS, validar_filas

ESTACION_BUENA = {
    "station_id": "1406",
    "name": "2 - Metro Callao",
    "address": "Calle Miguel Moya, 1",
    "lat": 40.4204,
    "lon": -3.70569,
    "capacity": 47,
}

ESTADO_BUENO = {
    "station_id": "1406",
    "num_bikes_available": 20,
    "num_docks_available": 5,
    "num_bikes_disabled": 1,
    "num_docks_disabled": 0,
    "is_installed": True,
    "is_renting": True,
    "is_returning": True,
    "last_reported": 1796291500,
}


# ---------------------------------------------------------------- datos reales


def test_acepta_todas_las_estaciones_reales(json_informacion):
    respuesta = RespuestaGBFS.desde_json(json_informacion)
    validas, descartadas = validar_filas(respuesta.estaciones, EstacionGBFS)
    assert len(validas) == 679
    assert descartadas == 0


def test_acepta_lecturas_reales_salvo_la_virtual_sin_last_reported(json_estado):
    respuesta = RespuestaGBFS.desde_json(json_estado)
    validas, descartadas = validar_filas(respuesta.estaciones, EstadoGBFS)
    assert len(validas) == 678
    assert descartadas == 1
    assert "2477" not in {lectura.station_id for lectura in validas}


def test_last_reported_se_convierte_a_fecha_utc():
    estado = EstadoGBFS.model_validate(ESTADO_BUENO)
    assert estado.last_reported == datetime.fromtimestamp(1796291500, tz=UTC)
    assert estado.last_reported.tzinfo is not None


def test_ignora_campos_que_no_usamos():
    estacion = EstacionGBFS.model_validate({**ESTACION_BUENA, "obcn": "2", "groups": []})
    assert not hasattr(estacion, "obcn")


# ---------------------------------------------------------------- datos malos


@pytest.mark.parametrize(
    "campo, valor",
    [
        ("num_bikes_available", -1),
        ("num_docks_available", -3),
        ("num_bikes_disabled", -1),
        ("last_reported", 0),
        ("last_reported", "ayer"),
        ("is_renting", "quizá"),
    ],
)
def test_rechaza_lecturas_malas(campo, valor):
    with pytest.raises(ValidationError):
        EstadoGBFS.model_validate({**ESTADO_BUENO, campo: valor})


@pytest.mark.parametrize(
    "campo, valor",
    [
        ("lat", 41.38),  # Barcelona
        ("lon", 2.17),  # Barcelona
        ("lat", 0.0),  # coordenadas "vacías"
        ("capacity", -5),
        ("name", "   "),  # nombre vacío
        ("station_id", ""),
    ],
)
def test_rechaza_estaciones_malas(campo, valor):
    with pytest.raises(ValidationError):
        EstacionGBFS.model_validate({**ESTACION_BUENA, campo: valor})


@pytest.mark.parametrize("campo", ["station_id", "lat", "lon", "capacity", "name"])
def test_rechaza_estacion_si_falta_un_campo_obligatorio(campo):
    incompleta = {k: v for k, v in ESTACION_BUENA.items() if k != campo}
    with pytest.raises(ValidationError):
        EstacionGBFS.model_validate(incompleta)


@pytest.mark.parametrize("campo", ["num_bikes_available", "is_installed", "last_reported"])
def test_rechaza_lectura_si_falta_un_campo_obligatorio(campo):
    incompleta = {k: v for k, v in ESTADO_BUENO.items() if k != campo}
    with pytest.raises(ValidationError):
        EstadoGBFS.model_validate(incompleta)


def test_la_direccion_es_opcional():
    sin_direccion = {k: v for k, v in ESTACION_BUENA.items() if k != "address"}
    assert EstacionGBFS.model_validate(sin_direccion).address is None


def test_validar_filas_descarta_las_malas_y_sigue():
    filas = [
        ESTADO_BUENO,
        {**ESTADO_BUENO, "num_bikes_available": -1},
        "esto no es una estación",
        {**ESTADO_BUENO, "station_id": "1407"},
    ]
    validas, descartadas = validar_filas(filas, EstadoGBFS)
    assert [v.station_id for v in validas] == ["1406", "1407"]
    assert descartadas == 2


def test_respuesta_sin_lista_de_estaciones_es_un_error():
    with pytest.raises(ValidationError):
        RespuestaGBFS.desde_json({"last_updated": 1796291500, "data": {}})
