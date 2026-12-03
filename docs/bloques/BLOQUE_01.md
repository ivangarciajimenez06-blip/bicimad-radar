# Bloque 01 · Fundamentos y pipeline en local

> Va en `docs/bloques/BLOQUE_01.md`. Léelo junto con `CLAUDE.md` (reglas, seguridad y estructura).

## Objetivo del bloque

Al terminar, en el ordenador de Iván:

- Existe el repositorio con su estructura, sus reglas de seguridad y su CI.
- PostgreSQL corre en Docker.
- Un contenedor de ingesta descarga el estado de todas las estaciones de BiciMAD cada pocos minutos y lo guarda en la base de datos, sin duplicados.
- Hay tests automáticos que se ejecutan en GitHub en cada push.

## Antes de empezar (comprueba y, si falta algo, para y avisa a Iván)

- Git, Python 3.12 y **Docker Desktop** instalados (`git --version`, `python --version`, `docker --version`, `docker compose version`).
- Docker Desktop **abierto** (en Windows necesita WSL 2).
- Estás en la raíz del repositorio `bicimad-radar`, que Iván ha creado en GitHub y clonado.
- Crea la rama `bloque-01`.

---

## Paso 1 · Estructura del repositorio y entorno

**Tareas**
1. Crea la estructura de carpetas de `CLAUDE.md` (con `.gitkeep` en las vacías).
2. `.gitignore` con la plantilla de Python más todo lo de la sección de seguridad de `CLAUDE.md`, y `.gitattributes` para normalizar finales de línea (`* text=auto`, binarios marcados).
3. Entorno virtual `.venv` en la raíz y `backend/requirements.txt` con versiones fijadas (lo mínimo para este bloque: requests o httpx, pydantic, pydantic-settings, psycopg, pytest, ruff).
4. `.env.example` con las variables que se usarán (conexión a PostgreSQL, URL del feed, intervalo de ingesta, nivel de log), sin valores secretos.
5. `README.md` inicial: qué es el proyecto (3 líneas), estado "en desarrollo", hoja de ruta y cómo arrancarlo (provisional).
6. `DIARIO.md` vacío con el formato: título del bloque, Hecho, Aprendido, Problemas y cómo los resolví.

**Verificación**: `git status` no muestra `.venv` ni `.env`; `pip install -r backend/requirements.txt` funciona en un entorno limpio.

---

## Paso 2 · Explorar el feed GBFS

**Tareas**
1. Script `backend/ingesta/explorar_feed.py` que lea `gbfs.json`, descubra las URL de los feeds y muestre: idioma, feeds disponibles, `ttl`, `last_updated`, nº de estaciones, columnas de `station_information` y `station_status`, y totales de bicis y anclajes libres.
2. Guarda una copia real de `gbfs.json`, `station_information.json` y `station_status.json` en `backend/tests/fixtures/` (los usarán los tests).
3. Documenta en `docs/datos_gbfs.md`: qué contiene cada feed, el significado de cada campo que vamos a usar, el `ttl` real, el nº de estaciones y cualquier rareza (estaciones no instaladas, campos vacíos, tipos de datos).
4. Decide y justifica el **intervalo de ingesta** a partir del `ttl` (no más frecuente que el `ttl`; entre 5 y 10 minutos es lo razonable para el volumen y el coste).

**Verificación**: el script funciona. **Si el feed pide registro o clave, para y avisa a Iván** (la alternativa sería la API de MobilityLabs de la EMT, con registro gratuito).

---

## Paso 3 · PostgreSQL con Docker Compose

**Tareas**
1. `docker-compose.yml` con:
   - `db`: PostgreSQL 16, volumen con nombre para los datos, `healthcheck`, credenciales leídas del `.env`.
   - `adminer`: interfaz web para ver la base de datos en el navegador (solo en local).
2. Crea el `.env` local a partir de `.env.example` con una contraseña local (no se sube).
3. Explica en la documentación del bloque qué es una imagen, un contenedor, un volumen y por qué el `healthcheck`.

**Verificación**: `docker compose up -d` arranca los dos servicios en estado *healthy*; Adminer abre en el navegador y conecta con la base de datos.

---

## Paso 4 · Modelo de datos y migraciones

**Tareas**
1. Migraciones SQL numeradas en `backend/sql/` (`001_...sql`, `002_...sql`) y un script pequeño `backend/comun/migrar.py` que las aplica en orden y registra cuáles se han aplicado (tabla `migraciones`).
2. Tablas:
   - `estaciones`: datos fijos (id de GBFS, nombre, dirección si existe, latitud, longitud, capacidad, fechas de alta y de última actualización).
   - `estado_estaciones`: una fila por estación y lectura (bicis disponibles, anclajes libres, instalada/alquilando/devolviendo, `last_reported` del feed y momento de la descarga). **Restricción única** por estación + `last_reported` para que no haya duplicados.
   - `ejecuciones_ingesta`: registro de cada ejecución (inicio, fin, estado, nº de filas insertadas, error si lo hubo).
3. Claves, `NOT NULL`, `CHECK` razonables (cantidades ≥ 0, latitud/longitud de Madrid) e índices para las consultas típicas (por estación y fecha).
4. Explica el diseño en la documentación del bloque (por qué separar datos fijos y lecturas, por qué la restricción única).

**Verificación**: `python backend/comun/migrar.py` crea las tablas; ejecutarlo dos veces no da error ni aplica nada de nuevo.

---

## Paso 5 · Ingesta

**Tareas**
1. `backend/comun/config.py`: configuración con `pydantic-settings` leída del entorno (nada escrito a mano en el código).
2. `backend/ingesta/`:
   - Descarga de `gbfs.json` → `station_information` y `station_status`, con `timeout`, `User-Agent` del proyecto y reintentos con espera creciente.
   - Validación de los datos con modelos `pydantic` (lo que no cumpla se descarta y se cuenta en el log, sin romper la ejecución).
   - **Upsert** de `estaciones` e inserción de `estado_estaciones` ignorando duplicados (`ON CONFLICT DO NOTHING`).
   - Copia del JSON bruto en `data/raw/AAAA/MM/DD/HHMMSS_station_status.json` (en el Bloque 2 esto irá a S3; deja la escritura detrás de una función para cambiarla fácilmente).
   - Registro en `ejecuciones_ingesta` y logs claros.
3. Punto de entrada: `python -m backend.ingesta` (o equivalente) que hace **una** ejecución.

**Verificación**: ejecutar la ingesta dos veces seguidas inserta las estaciones la primera vez y **no duplica** lecturas si el feed no ha cambiado. Muestra en el resumen las filas de cada tabla.

---

## Paso 6 · Tests

**Tareas**
1. `pytest` con los JSON de `backend/tests/fixtures/` (**sin internet**; la descarga se sustituye por los fixtures).
2. Casos mínimos:
   - Los modelos pydantic aceptan los datos reales y rechazan datos malos (cantidades negativas, coordenadas fuera de Madrid, campos que faltan).
   - Una ingesta completa contra la base de datos de Docker inserta lo esperado.
   - **Idempotencia**: dos ingestas con el mismo JSON no duplican filas.
   - Si la descarga falla, se registra la ejecución como fallida y no se rompe nada.
3. Que los tests de base de datos usen una base de datos de pruebas separada (otra base dentro del mismo contenedor), nunca la de desarrollo.

**Verificación**: `pytest` pasa entero; `ruff check` sin errores.

---

## Paso 7 · Dockerizar la ingesta y programarla en local

**Tareas**
1. `backend/Dockerfile`: imagen `python:3.12-slim`, dependencias primero (para aprovechar la caché de capas), **usuario no root**, sin copiar `.env` ni datos (`.dockerignore`).
2. Servicio `ingesta` en `docker-compose.yml` que espera a que `db` esté *healthy*, aplica las migraciones y ejecuta la ingesta **cada N minutos** (el intervalo del Paso 2, configurable por variable de entorno). Una implementación sencilla con un bucle y espera es suficiente: en producción lo hará EventBridge.
3. Logs legibles con `docker compose logs -f ingesta`.

**Verificación**: `docker compose up -d --build` y, tras **al menos 30 minutos**, la tabla `estado_estaciones` tiene lecturas de varias ejecuciones y `ejecuciones_ingesta` las registra todas como correctas. Muestra los números.

---

## Paso 8 · CI, calidad de datos y documentación

**Tareas**
1. GitHub Actions (`.github/workflows/ci.yml`): en cada push y pull request, instala dependencias, ejecuta `ruff` y `pytest` con un servicio PostgreSQL. Sin secretos reales.
2. `backend/ingesta/calidad.py`: comprobaciones sobre los datos guardados, con un resumen por pantalla:
   - Ejecuciones fallidas y huecos entre ejecuciones mayores que el doble del intervalo.
   - Estaciones sin lecturas recientes.
   - Lecturas imposibles (bicis + anclajes > capacidad, por ejemplo).
3. `docs/explicaciones/bloque_01.md` (ver reglas en `CLAUDE.md`), incluyendo: Docker (imagen, contenedor, volumen, capas, usuario no root), migraciones, idempotencia, `ON CONFLICT`, por qué los tests no usan internet y qué hace la CI.
4. Actualiza el `README.md` (cómo arrancar todo con Docker en 3 comandos) y `CLAUDE.md` (estado del Bloque 01 y notas).
5. Añade a `DIARIO.md` la entrada del Bloque 01 en primera persona, con números reales.

**Verificación**: la CI pasa en local (`act` no es necesario: basta con ejecutar los mismos comandos) y el workflow es válido. `calidad.py` funciona sobre los datos acumulados.

---

## Al terminar el bloque

Haz un resumen breve con:

1. Commits hechos.
2. Datos del feed: nº de estaciones, `ttl` e intervalo elegido.
3. Filas en cada tabla tras la prueba del Paso 7 y resultado de `calidad.py`.
4. Resultado de `pytest`, `ruff` y la CI.
5. Decisiones que hayas tomado por ambigüedad y cualquier cosa que Iván deba revisar.

**No hagas push ni merge.** Iván revisará y después recibirá el Bloque 02 (AWS).
