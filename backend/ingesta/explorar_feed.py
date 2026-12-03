"""Exploración del feed GBFS de BiciMAD.

Script de un solo uso (Paso 2 del Bloque 01) para conocer los datos antes de diseñar
la base de datos. Lee el índice gbfs.json, descubre ahí las URL de los feeds
(nunca se escriben a mano) y muestra un resumen por pantalla.

Uso:
    python -m backend.ingesta.explorar_feed
    python -m backend.ingesta.explorar_feed --guardar-fixtures   # guarda copias para los tests
"""

import argparse
import json
import os
from collections import Counter
from datetime import UTC, datetime
from pathlib import Path

import httpx

# URL del índice: se puede cambiar con la variable de entorno GBFS_URL.
URL_INDICE_POR_DEFECTO = "https://madrid.publicbikesystem.net/customer/gbfs/v2/gbfs.json"
# Nos identificamos ante el servidor con un User-Agent propio del proyecto.
USER_AGENT = "BiciMAD-Radar/0.1 (proyecto de portfolio)"
IDIOMA_PREFERIDO = "es"
CARPETA_FIXTURES = Path(__file__).resolve().parent.parent / "tests" / "fixtures"


def descargar_json(cliente: httpx.Client, url: str) -> dict:
    """Descarga una URL y devuelve el JSON como diccionario (lanza error si falla)."""
    respuesta = cliente.get(url)
    respuesta.raise_for_status()
    return respuesta.json()


def fecha_legible(marca_unix: int) -> str:
    """Convierte una marca de tiempo Unix (segundos) en fecha UTC legible."""
    return datetime.fromtimestamp(marca_unix, tz=UTC).strftime("%Y-%m-%d %H:%M:%S UTC")


def urls_de_feeds(indice: dict) -> tuple[str, dict[str, str]]:
    """Devuelve el idioma elegido y un diccionario {nombre_feed: url} leído del índice."""
    idiomas = indice["data"]
    idioma = IDIOMA_PREFERIDO if IDIOMA_PREFERIDO in idiomas else next(iter(idiomas))
    feeds = {feed["name"]: feed["url"] for feed in idiomas[idioma]["feeds"]}
    return idioma, feeds


def resumen_columnas(filas: list[dict]) -> dict[str, str]:
    """Para cada campo, indica en cuántas filas aparece y con qué tipos de Python."""
    apariciones: Counter = Counter()
    tipos: dict[str, set[str]] = {}
    for fila in filas:
        for campo, valor in fila.items():
            apariciones[campo] += 1
            tipos.setdefault(campo, set()).add(type(valor).__name__)
    return {
        campo: f"{apariciones[campo]}/{len(filas)} filas, tipos: {sorted(tipos[campo])}"
        for campo in apariciones
    }


def mostrar_feed(titulo: str, contenido: dict, clave_lista: str = "stations") -> None:
    """Imprime cabecera, ttl, last_updated y columnas de un feed de estaciones."""
    filas = contenido["data"][clave_lista]
    print(f"\n=== {titulo} ===")
    print(f"  ttl: {contenido.get('ttl')} s")
    marca = contenido["last_updated"]
    print(f"  last_updated: {marca} ({fecha_legible(marca)})")
    print(f"  versión GBFS: {contenido.get('version')}")
    print(f"  nº de estaciones: {len(filas)}")
    print("  columnas:")
    for campo, descripcion in resumen_columnas(filas).items():
        print(f"    - {campo}: {descripcion}")


def main() -> None:
    parser = argparse.ArgumentParser(description="Explora el feed GBFS de BiciMAD.")
    parser.add_argument(
        "--guardar-fixtures",
        action="store_true",
        help="Guarda copias reales de los JSON en backend/tests/fixtures/",
    )
    argumentos = parser.parse_args()

    url_indice = os.environ.get("GBFS_URL", URL_INDICE_POR_DEFECTO)
    with httpx.Client(timeout=15, headers={"User-Agent": USER_AGENT}) as cliente:
        indice = descargar_json(cliente, url_indice)
        idioma, feeds = urls_de_feeds(indice)

        print("=== gbfs.json (índice) ===")
        print(f"  idiomas disponibles: {sorted(indice['data'])}")
        print(f"  idioma elegido: {idioma}")
        print(f"  ttl: {indice.get('ttl')} s")
        print(f"  last_updated: {fecha_legible(indice['last_updated'])}")
        print("  feeds disponibles:")
        for nombre, url in feeds.items():
            print(f"    - {nombre}: {url}")

        informacion = descargar_json(cliente, feeds["station_information"])
        estado = descargar_json(cliente, feeds["station_status"])

    mostrar_feed("station_information", informacion)
    mostrar_feed("station_status", estado)

    # Totales de bicis y anclajes libres en todo el sistema.
    estaciones = estado["data"]["stations"]
    total_bicis = sum(e.get("num_bikes_available", 0) for e in estaciones)
    total_anclajes = sum(e.get("num_docks_available", 0) for e in estaciones)
    print("\n=== Totales en este momento ===")
    print(f"  bicis disponibles: {total_bicis}")
    print(f"  anclajes libres: {total_anclajes}")

    if argumentos.guardar_fixtures:
        CARPETA_FIXTURES.mkdir(parents=True, exist_ok=True)
        for nombre, contenido in [
            ("gbfs.json", indice),
            ("station_information.json", informacion),
            ("station_status.json", estado),
        ]:
            ruta = CARPETA_FIXTURES / nombre
            ruta.write_text(json.dumps(contenido, ensure_ascii=False, indent=2), encoding="utf-8")
            print(f"\nGuardado fixture: {ruta}")


if __name__ == "__main__":
    main()
