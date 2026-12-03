# BiciMAD Radar

Aplicación Android que muestra en tiempo real la disponibilidad de bicis y anclajes de BiciMAD (Madrid),
predice si una estación se va a quedar sin bicis y tiene un asistente con IA.
Por detrás, un pipeline de datos descarga el estado de todas las estaciones cada pocos minutos, lo guarda por capas y lo sirve con una API.

> **Estado: en desarrollo.** Terminado el Bloque 01 (pipeline en local). Siguiente: Bloque 02 (AWS).

## Hoja de ruta

| Bloque | Contenido | Estado |
|---|---|---|
| 01 | Fundamentos: repositorio, exploración del feed, PostgreSQL con Docker, ingesta local, tests y CI | Hecho |
| 02 | AWS: cuenta segura, S3, ingesta en Lambda programada, base de datos en la nube, monitorización | Pendiente |
| 03 | Capas de datos, calidad, API FastAPI, análisis y modelo de predicción | Pendiente |
| 04 | App Android: mapa, fichas de estación, favoritas, predicción | Pendiente |
| 05 | Asistente de IA, publicación, README final y post | Pendiente |

## Arrancar con Docker (3 comandos)

Requisitos: Git y Docker Desktop.

```bash
git clone <url-del-repositorio> && cd bicimad-radar
cp .env.example .env        # y pon una contraseña inventada en POSTGRES_PASSWORD
docker compose up -d --build
```

Con eso arrancan tres servicios:

| Servicio | Qué hace | Dónde |
|---|---|---|
| `db` | PostgreSQL 16 | `127.0.0.1:5433` |
| `adminer` | Ver la base de datos en el navegador (servidor `db`, sistema PostgreSQL) | <http://127.0.0.1:8080> |
| `ingesta` | Aplica las migraciones y descarga el feed cada 5 minutos | `docker compose logs -f ingesta` |

Los JSON brutos se guardan en `data/raw/AAAA/MM/DD/`.

## Desarrollo en local (Python 3.12)

```bash
python -m venv .venv
.venv\Scripts\activate                  # Linux/macOS: source .venv/bin/activate
pip install -r backend/requirements.txt

docker compose up -d db                  # solo la base de datos
python -m backend.comun.migrar           # crea/actualiza las tablas
python -m backend.ingesta                # una ejecución de la ingesta
python -m backend.ingesta.calidad        # comprobaciones de calidad
python -m backend.ingesta.explorar_feed  # explorar el feed GBFS

ruff check . && ruff format --check .    # calidad del código
pytest                                   # tests (usan la base bicimad_test, sin internet)
```

## Estructura

```
backend/
  comun/      configuración, conexión a la base de datos, logs y migraciones
  ingesta/    descarga, validación, carga, programador y calidad
  sql/        migraciones numeradas (001_..., 002_...)
  tests/      pytest + JSON grabados del feed (fixtures/)
docs/
  datos_gbfs.md        qué contiene el feed y sus rarezas
  explicaciones/       explicación de cada bloque
```

## Datos

Feed GBFS público de BiciMAD, publicado por el Ayuntamiento de Madrid / EMT como datos abiertos.
Condiciones de uso: <https://mobilitylabs.emtmadrid.es/sip/terms-of-use>.
Detalles del feed en [`docs/datos_gbfs.md`](docs/datos_gbfs.md).
