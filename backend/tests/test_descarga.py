"""Tests de la descarga, sin internet.

httpx.MockTransport sustituye a la red: en vez de conectarse a un servidor,
llama a una función nuestra que decide qué responder a cada petición.
"""

from datetime import datetime
from pathlib import Path

import httpx
import pytest

from backend.ingesta.almacen_bruto import guardar_json_bruto, ruta_bruto
from backend.ingesta.descarga import ErrorDescarga, descargar_feeds, descargar_json, urls_de_feeds

URL = "https://ejemplo.test/feed.json"


def cliente_con_respuestas(*respuestas: httpx.Response) -> tuple[httpx.Client, list]:
    """Cliente falso que devuelve las respuestas indicadas, una por petición, en orden."""
    peticiones: list[httpx.Request] = []
    pendientes = list(respuestas)

    def responder(peticion: httpx.Request) -> httpx.Response:
        peticiones.append(peticion)
        return pendientes.pop(0)

    return httpx.Client(transport=httpx.MockTransport(responder)), peticiones


def test_reintenta_con_espera_creciente_tras_errores_del_servidor():
    cliente, peticiones = cliente_con_respuestas(
        httpx.Response(503), httpx.Response(502), httpx.Response(200, json={"ok": True})
    )
    esperas: list[float] = []
    resultado = descargar_json(cliente, URL, intentos=3, dormir=esperas.append)
    assert resultado == {"ok": True}
    assert len(peticiones) == 3
    assert esperas == [1.0, 2.0]  # backoff exponencial


def test_falla_tras_agotar_los_intentos():
    cliente, peticiones = cliente_con_respuestas(*[httpx.Response(500)] * 3)
    with pytest.raises(ErrorDescarga, match="3 intentos"):
        descargar_json(cliente, URL, intentos=3, dormir=lambda _s: None)
    assert len(peticiones) == 3


def test_no_reintenta_errores_4xx():
    cliente, peticiones = cliente_con_respuestas(httpx.Response(404))
    with pytest.raises(ErrorDescarga, match="404"):
        descargar_json(cliente, URL, intentos=3, dormir=lambda _s: None)
    assert len(peticiones) == 1


def test_reintenta_si_la_respuesta_no_es_json():
    cliente, _ = cliente_con_respuestas(
        httpx.Response(200, text="<html>mantenimiento</html>"), httpx.Response(200, json=[1])
    )
    assert descargar_json(cliente, URL, intentos=2, dormir=lambda _s: None) == [1]


def test_urls_de_feeds_se_leen_del_indice_en_espanol(json_indice):
    urls = urls_de_feeds(json_indice)
    assert urls["station_status"].endswith("/es/station_status")
    assert "station_information" in urls


def test_indice_con_formato_inesperado():
    with pytest.raises(ErrorDescarga):
        urls_de_feeds({"data": {}})


def test_descarga_completa_con_transporte_falso(config, json_indice, json_informacion, json_estado):
    """Recorre índice → feeds usando las URL del índice, y envía nuestro User-Agent."""
    urls = urls_de_feeds(json_indice)
    respuestas = {
        config.gbfs_url: json_indice,
        urls["station_information"]: json_informacion,
        urls["station_status"]: json_estado,
    }
    agentes: set[str] = set()

    def responder(peticion: httpx.Request) -> httpx.Response:
        agentes.add(peticion.headers["User-Agent"])
        return httpx.Response(200, json=respuestas[str(peticion.url)])

    feeds = descargar_feeds(config, transporte=httpx.MockTransport(responder))
    assert len(feeds.estado["data"]["stations"]) == 679
    assert len(feeds.informacion["data"]["stations"]) == 679
    assert agentes == {config.user_agent}


def test_ruta_del_json_bruto():
    momento = datetime(2026, 12, 3, 9, 5, 7)
    ruta = ruta_bruto(Path("data/raw"), "station_status", momento)
    assert ruta == Path("data/raw/2026/12/03/090507_station_status.json")


def test_guardar_json_bruto(tmp_path, json_estado):
    ruta = guardar_json_bruto(
        json_estado, "station_status", datetime(2026, 1, 2, 3, 4, 5), tmp_path
    )
    assert ruta.exists()
    assert ruta.parent == tmp_path / "2026" / "01" / "02"
