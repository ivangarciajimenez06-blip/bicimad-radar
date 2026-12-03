"""Conexión a PostgreSQL."""

import psycopg

from backend.comun.config import Configuracion, obtener_configuracion


def conectar(
    base_de_datos: str | None = None, configuracion: Configuracion | None = None
) -> psycopg.Connection:
    """Abre una conexión a PostgreSQL.

    Por defecto usa la base de datos de desarrollo (POSTGRES_DB). Los tests pasan
    `base_de_datos` con el nombre de la base de pruebas.
    """
    config = configuracion or obtener_configuracion()
    return psycopg.connect(
        host=config.postgres_host,
        port=config.postgres_port,
        dbname=base_de_datos or config.postgres_db,
        user=config.postgres_user,
        password=config.postgres_password.get_secret_value(),
        connect_timeout=10,
    )
