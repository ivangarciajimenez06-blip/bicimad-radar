"""Configuración del proyecto, leída de variables de entorno (o del archivo .env).

Nada de URL, contraseñas ni intervalos escritos a mano en el código: todo sale de aquí.
pydantic-settings lee cada campo de la variable de entorno con el mismo nombre
(sin distinguir mayúsculas), comprueba su tipo y falla al arrancar si falta algo obligatorio.
"""

from functools import lru_cache
from pathlib import Path

from pydantic import Field, SecretStr
from pydantic_settings import BaseSettings, SettingsConfigDict


class Configuracion(BaseSettings):
    model_config = SettingsConfigDict(
        env_file=".env",  # en local; en Docker/AWS las variables llegan del entorno
        env_file_encoding="utf-8",
        extra="ignore",  # el .env tiene variables que no son para Python (ADMINER_PORT...)
    )

    # --- PostgreSQL (obligatorias) ---
    postgres_host: str
    postgres_port: int
    postgres_db: str
    postgres_user: str
    postgres_password: SecretStr  # SecretStr evita que se imprima por error en un log
    postgres_db_test: str

    # --- Feed GBFS (obligatoria) ---
    gbfs_url: str

    # --- Ingesta y logs (con valor por defecto razonable) ---
    intervalo_ingesta_minutos: int = Field(default=5, ge=1)
    ruta_datos_brutos: Path = Path("data/raw")
    log_level: str = "INFO"
    # Con este User-Agent nos identificamos ante el servidor de BiciMAD.
    user_agent: str = "BiciMAD-Radar/0.1 (proyecto de portfolio)"
    # Segundos máximos de espera por cada petición HTTP.
    timeout_descarga_segundos: float = Field(default=15, gt=0)
    # Intentos por petición antes de darla por fallida (con espera creciente entre ellos).
    intentos_descarga: int = Field(default=3, ge=1)


@lru_cache
def obtener_configuracion() -> Configuracion:
    """Devuelve la configuración (se lee una sola vez y se reutiliza)."""
    return Configuracion()
