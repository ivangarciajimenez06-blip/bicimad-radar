"""Copia de los datos brutos (tal cual llegan del feed), la primera "capa" de datos.

Guardar el bruto permite reprocesar el pasado si mañana cambiamos la validación o el modelo.
Ahora se guarda en disco local; en el Bloque 2 irá a S3. Por eso la escritura está detrás
de una única función con una firma sencilla: solo habrá que cambiar esta función.
"""

import json
from datetime import datetime
from pathlib import Path


def ruta_bruto(raiz: Path, nombre_feed: str, momento: datetime) -> Path:
    """data/raw/AAAA/MM/DD/HHMMSS_<feed>.json (momento en UTC)."""
    return raiz / momento.strftime("%Y/%m/%d") / f"{momento:%H%M%S}_{nombre_feed}.json"


def guardar_json_bruto(contenido: dict, nombre_feed: str, momento: datetime, raiz: Path) -> Path:
    """Guarda el JSON en disco y devuelve la ruta del archivo."""
    ruta = ruta_bruto(raiz, nombre_feed, momento)
    ruta.parent.mkdir(parents=True, exist_ok=True)
    # Compacto (sin espacios) para ocupar lo mínimo.
    ruta.write_text(json.dumps(contenido, ensure_ascii=False, separators=(",", ":")), "utf-8")
    return ruta
