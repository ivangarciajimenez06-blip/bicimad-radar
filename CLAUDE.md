# BiciMAD Radar · Contexto del proyecto para Claude Code

> Este archivo va en la **raíz del repositorio**. Claude Code lo lee automáticamente al empezar cada sesión.
> Es el contexto permanente del proyecto. Las tareas concretas de cada fase están en `docs/bloques/BLOQUE_XX.md`.

## Qué es

**BiciMAD Radar** es una aplicación móvil Android que muestra en tiempo real la disponibilidad de bicis y anclajes de BiciMAD (Madrid), predice si una estación se va a quedar sin bicis y tiene un asistente con IA que responde preguntas sobre la app y los datos.

Por detrás hay un **pipeline de datos** que descarga el estado de todas las estaciones cada pocos minutos, lo guarda por capas y lo sirve a través de una API.

## Para qué sirve este proyecto

Es un proyecto de **portfolio** de Iván, desarrollador junior (DAM + especialización en IA y Big Data), que busca su primer empleo en **ingeniería de datos, backend o IA aplicada**. Tiene que demostrar:

1. Ingeniería de datos real: ingesta programada, datos en capas, calidad de datos, datos que llegan continuamente.
2. Docker y AWS a un nivel básico pero bien hecho.
3. Una API backend limpia y testeada.
4. Una app Android nativa (Kotlin + Jetpack Compose), que es la base técnica de Iván.
5. Un asistente de IA bien integrado (herramientas + documentación), con control de costes.

## Arquitectura objetivo

```
                         ┌──────────────── AWS ────────────────┐
 BiciMAD (GBFS)  ──────► │ EventBridge (cada 5–10 min)          │
 feed público            │   └─► Lambda "ingesta" (imagen Docker)│
                         │         ├─► S3: datos brutos (JSON)  │
                         │         └─► PostgreSQL (capas)        │
                         │ API Gateway ─► Lambda "api" (FastAPI) │
                         └───────────────────┬──────────────────┘
                                             │  HTTPS (JSON)
                                   ┌─────────┴─────────┐
                                   │  App Android       │
                                   │  Kotlin + Compose  │
                                   │  mapa, fichas,     │
                                   │  predicción, chat  │
                                   └────────────────────┘
```

- **En local** todo se ejecuta con **Docker Compose** (PostgreSQL + ingesta + API), igual que en producción.
- **En producción**, la ingesta y la API se ejecutan en **AWS Lambda**. Los datos brutos van a **S3**. La base de datos es **PostgreSQL** gestionado (se decidirá en el Bloque 2, buscando coste 0).

## Stack

| Parte | Tecnología |
|---|---|
| Ingesta y backend | Python 3.12, requests/httpx, pydantic, psycopg, FastAPI |
| Base de datos | PostgreSQL 16 |
| Contenedores | Docker, Docker Compose |
| Nube | AWS: Lambda, EventBridge, S3, API Gateway, CloudWatch, SSM Parameter Store, ECR |
| Infraestructura como código | AWS SAM (se decide en el Bloque 2) |
| Calidad | pytest, ruff, GitHub Actions |
| Análisis y ML | pandas, scikit-learn, notebooks |
| App móvil | Kotlin, Jetpack Compose, MVVM, Retrofit, Room, MapLibre (mapas sin cuenta de pago) |
| IA | LLM por API con llamadas a herramientas (tool calling) + documentación de la app |

## Estructura del repositorio

```
bicimad-radar/
├── CLAUDE.md                 # este archivo
├── README.md
├── DIARIO.md                 # diario del proyecto (una entrada por bloque)
├── .env.example              # variables de entorno de ejemplo (sin valores reales)
├── docker-compose.yml
├── backend/
│   ├── ingesta/              # descarga y carga de datos
│   ├── api/                  # API FastAPI (Bloque 3)
│   ├── comun/                # configuración, conexión a BD, modelos compartidos
│   ├── sql/                  # migraciones SQL numeradas
│   ├── tests/                # pytest (con fixtures de JSON grabados)
│   ├── Dockerfile
│   └── requirements.txt
├── analisis/                 # notebooks de análisis y del modelo
├── infra/                    # infraestructura AWS (Bloque 2)
├── app-android/              # proyecto de Android Studio (Bloque 4)
└── docs/
    ├── bloques/              # BLOQUE_01.md, BLOQUE_02.md...
    ├── explicaciones/        # explicación en español sencillo de cada bloque
    └── datos_gbfs.md
```

## Reglas de trabajo

### Idioma y explicaciones
- **Responde siempre en español.**
- Iván es junior y está aprendiendo: código claro, **comentarios en español** y cada decisión explicada.
- Al terminar cada bloque, escribe `docs/explicaciones/bloque_XX.md` en español sencillo: qué se ha hecho, por qué, qué conceptos aparecen y un guion breve para explicarlo en una entrevista.
- Identificadores en español sin tildes ni ñ (`estaciones`, `anio`), salvo los nombres que vienen de GBFS o de librerías.

### Git
- Cada bloque se trabaja en su rama: `bloque-01`, `bloque-02`...
- Commits pequeños con prefijos: `feat:`, `fix:`, `docs:`, `test:`, `chore:`, `build:`, `refactor:`.
- **NO hagas push ni merge**: lo hace Iván después de revisar.
- **No reescribas el historial** (`--force`, `rebase` de commits subidos) sin preguntar.

### Forma de avanzar
- Haz los pasos de cada bloque **en orden**. Al terminar cada paso, ejecuta su verificación antes de seguir.
- **Para y pregunta** si un paso necesita algo de Iván (instalar un programa, crear una cuenta, decidir algo con coste) o si una verificación falla y no sabes por qué.
- Si algo es ambiguo y no tiene coste ni riesgo, elige lo más razonable, apúntalo en la explicación del bloque y sigue.
- No adelantes trabajo de bloques futuros.

### Calidad
- Todo el código Python pasa `ruff` y tiene tests con `pytest`.
- **Los tests no llaman a internet**: usan JSON grabados en `backend/tests/fixtures/`.
- Versiones de dependencias **fijadas** en `requirements.txt`.
- Nada de números inventados en documentación: todos salen de los datos o de las salidas.

## Seguridad y costes (obligatorio)

- **Nunca** escribas claves, contraseñas o tokens en el código, en los commits ni en los docs. Van en `.env` (local, ignorado por git) y en **SSM Parameter Store** o los secretos de GitHub (producción). `.env.example` solo lleva nombres de variables, sin valores reales.
- `.gitignore` incluye desde el principio: `.env`, `*.local.*`, `local.properties`, `*.keystore`, `*.jks`, `google-services.json`, `.aws/`, `data/`.
- **AWS: no crees, modifiques ni borres ningún recurso sin que Iván lo confirme antes**, indicando qué recurso, para qué y su coste estimado (objetivo: **0 € al mes**). Antes de crear nada debe existir una **alerta de presupuesto**.
- No uses la cuenta raíz de AWS: un usuario IAM con permisos mínimos y MFA.
- Los contenedores se ejecutan con un **usuario no root**.
- Las consultas SQL siempre con **parámetros**, nunca concatenando texto.
- La IA (Bloque 5) tendrá límite de peticiones y de gasto, y nunca podrá ejecutar SQL libre.

## Datos: el feed GBFS de BiciMAD

- Índice del feed: `https://madrid.publicbikesystem.net/customer/gbfs/v2/gbfs.json`
- Publicado por el Ayuntamiento de Madrid / EMT como datos abiertos. Condiciones de uso: `https://mobilitylabs.emtmadrid.es/sip/terms-of-use`
- `gbfs.json` es un índice: las URL de `station_information` (datos fijos) y `station_status` (tiempo real) se leen de ahí, **nunca se escriben a mano**.
- Respeta el `ttl` del feed: no descargues más a menudo de lo que se actualiza. Identifícate con un `User-Agent` del proyecto.

## Hoja de ruta

| Bloque | Contenido | Estado |
|---|---|---|
| 01 | Fundamentos: repositorio, exploración del feed, PostgreSQL con Docker, ingesta local, tests y CI | Hecho |
| 02 | AWS: cuenta segura, S3, ingesta en Lambda programada, base de datos en la nube, monitorización | Pendiente |
| 03 | Capas de datos, calidad, API FastAPI, análisis y modelo de predicción | Pendiente |
| 04 | App Android: mapa, fichas de estación, favoritas, predicción | Pendiente |
| 05 | Asistente de IA, publicación, README final y post | Pendiente |

Al terminar un bloque, actualiza la columna **Estado** y la sección siguiente.

## Estado actual

- Bloque en curso: **02**
- Notas del Bloque 01:
  - Repositorio propio creado con `git init` dentro de la carpeta (la carpeta de usuario tiene un repo git accidental que no se toca).
  - En local, PostgreSQL de Docker en `127.0.0.1:5433` (el 5432 lo usa un PostgreSQL de Windows; `localhost` tarda 10 s por IPv6).
  - Ingesta cada 5 min; lecturas con `last_reported = 0` se descartan. 53 tests, base de pruebas `bicimad_test`.
  - Scripts como módulos: `python -m backend.comun.migrar`, `python -m backend.ingesta`, `python -m backend.ingesta.calidad`.
