"""Modelos pydantic que validan los datos del feed antes de guardarlos.

Cada modelo describe lo que esperamos de una fila del feed. Si una fila no cumple
(falta un campo, una cantidad es negativa, las coordenadas no son de Madrid...),
pydantic lanza ValidationError; la ingesta descarta esa fila, la cuenta y sigue.
Los campos que no usamos se ignoran.
"""

import logging
from datetime import UTC, datetime
from typing import Any

from pydantic import BaseModel, ConfigDict, Field, ValidationError, field_validator

log = logging.getLogger(__name__)

# Rectángulo que cubre el municipio de Madrid (mismos límites que los CHECK de la base de datos).
LATITUD_MIN, LATITUD_MAX = 40.30, 40.65
LONGITUD_MIN, LONGITUD_MAX = -3.90, -3.50


class RespuestaGBFS(BaseModel):
    """La "envoltura" común de los feeds de estaciones: {last_updated, ttl, data: {stations}}."""

    last_updated: int
    ttl: int | None = None
    # Lista "en bruto": cada estación se valida después por separado,
    # para que una estación mala no invalide todo el archivo.
    estaciones: list[Any]

    @classmethod
    def desde_json(cls, contenido: dict) -> "RespuestaGBFS":
        if not isinstance(contenido, dict):
            contenido = {}
        datos = contenido.get("data")
        estaciones = datos.get("stations") if isinstance(datos, dict) else None
        return cls.model_validate({**contenido, "estaciones": estaciones})


class EstacionGBFS(BaseModel):
    """Una estación de station_information (solo los campos que guardamos)."""

    model_config = ConfigDict(extra="ignore", str_strip_whitespace=True)

    station_id: str = Field(min_length=1)
    name: str = Field(min_length=1)
    address: str | None = None
    lat: float = Field(ge=LATITUD_MIN, le=LATITUD_MAX)
    lon: float = Field(ge=LONGITUD_MIN, le=LONGITUD_MAX)
    capacity: int = Field(ge=0)


class EstadoGBFS(BaseModel):
    """El estado de una estación en station_status (solo los campos que guardamos)."""

    model_config = ConfigDict(extra="ignore")

    station_id: str = Field(min_length=1)
    num_bikes_available: int = Field(ge=0)
    num_docks_available: int = Field(ge=0)
    num_bikes_disabled: int = Field(default=0, ge=0)
    num_docks_disabled: int = Field(default=0, ge=0)
    is_installed: bool
    is_renting: bool
    is_returning: bool
    last_reported: datetime

    @field_validator("last_reported", mode="before")
    @classmethod
    def convertir_marca_unix(cls, valor: Any) -> datetime:
        """El feed da segundos Unix. 0 (o negativo) significa "sin dato": lectura no válida."""
        if isinstance(valor, bool) or not isinstance(valor, int | float):
            raise ValueError("last_reported debe ser una marca de tiempo Unix")
        if valor <= 0:
            raise ValueError("last_reported vacío (0): la lectura no se puede situar en el tiempo")
        return datetime.fromtimestamp(valor, tz=UTC)


# [Modelo: BaseModel] es un "genérico": la función sirve para cualquier modelo pydantic
# y devuelve objetos de ese mismo modelo.
def validar_filas[Modelo: BaseModel](
    filas: list[Any], modelo: type[Modelo]
) -> tuple[list[Modelo], int]:
    """Valida cada fila con el modelo. Devuelve (filas válidas, nº de descartadas)."""
    validas: list[Modelo] = []
    descartadas = 0
    for fila in filas:
        try:
            validas.append(modelo.model_validate(fila))
        except ValidationError as error:
            descartadas += 1
            identificador = fila.get("station_id") if isinstance(fila, dict) else None
            motivos = "; ".join(
                f"{'.'.join(str(p) for p in detalle['loc']) or 'fila'}: {detalle['msg']}"
                for detalle in error.errors()
            )
            log.warning(
                "%s descartada (station_id=%s): %s", modelo.__name__, identificador, motivos
            )
    return validas, descartadas
