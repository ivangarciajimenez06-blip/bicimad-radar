# BiciMAD Radar

Aplicación Android que muestra en tiempo real la disponibilidad de bicis y anclajes de BiciMAD (Madrid),
predice si una estación se va a quedar sin bicis y tiene un asistente con IA.
Por detrás, un pipeline de datos descarga el estado de todas las estaciones cada pocos minutos, lo guarda por capas y lo sirve con una API.

> **Estado: en desarrollo.** Bloque en curso: 01 (fundamentos y pipeline en local).

## Hoja de ruta

| Bloque | Contenido | Estado |
|---|---|---|
| 01 | Fundamentos: repositorio, exploración del feed, PostgreSQL con Docker, ingesta local, tests y CI | En curso |
| 02 | AWS: cuenta segura, S3, ingesta en Lambda programada, base de datos en la nube, monitorización | Pendiente |
| 03 | Capas de datos, calidad, API FastAPI, análisis y modelo de predicción | Pendiente |
| 04 | App Android: mapa, fichas de estación, favoritas, predicción | Pendiente |
| 05 | Asistente de IA, publicación, README final y post | Pendiente |

## Cómo arrancarlo (provisional)

Requisitos: Git, Python 3.12 y Docker Desktop.

```bash
# 1. Entorno virtual y dependencias
python -m venv .venv
.venv\Scripts\activate          # en Linux/macOS: source .venv/bin/activate
pip install -r backend/requirements.txt

# 2. Variables de entorno
cp .env.example .env            # y rellena POSTGRES_PASSWORD
```

Las instrucciones completas con Docker llegarán al terminar el Bloque 01.

## Datos

Feed GBFS público de BiciMAD, publicado por el Ayuntamiento de Madrid / EMT como datos abiertos.
Condiciones de uso: <https://mobilitylabs.emtmadrid.es/sip/terms-of-use>
