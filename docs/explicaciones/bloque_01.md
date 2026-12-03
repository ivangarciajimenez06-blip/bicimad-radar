# Bloque 01 · Fundamentos y pipeline en local (explicado en sencillo)

## Docker: imagen, contenedor, volumen y healthcheck

- **Imagen**: una "plantilla" de solo lectura con todo lo necesario para ejecutar un programa (sistema base, librerías, el propio programa).
  Por ejemplo, `postgres:16-alpine` es PostgreSQL 16 sobre Alpine Linux, una distribución muy pequeña.
- **Contenedor**: una imagen en marcha. Es como un proceso aislado con su propio sistema de archivos y red.
  Se puede parar, borrar y volver a crear en segundos a partir de la misma imagen.
- **Volumen**: una carpeta gestionada por Docker que vive **fuera** del contenedor. Si borramos el contenedor de PostgreSQL,
  los datos siguen en el volumen `datos_postgres`. Solo se borran con `docker compose down -v`.
- **Healthcheck**: una orden que Docker ejecuta cada pocos segundos para saber si el servicio está *de verdad* listo,
  no solo arrancado. PostgreSQL tarda unos segundos en aceptar conexiones después de arrancar; con
  `pg_isready` sabemos cuándo está listo, y los servicios que dependen de él (`depends_on: condition: service_healthy`)
  esperan a ese momento en vez de fallar al conectar. Adminer no trae healthcheck propio, así que le pusimos uno que pide la página principal.
- **Docker Compose**: un archivo (`docker-compose.yml`) que describe varios contenedores que trabajan juntos y los arranca con una sola orden.

### Decisiones del Paso 3

- Los puertos se publican solo en `127.0.0.1`: la base de datos y Adminer no son accesibles desde otros equipos de la red.
- PostgreSQL se publica en el puerto **5433** de Windows (dentro de Docker sigue siendo el 5432) porque en este ordenador
  ya hay un PostgreSQL instalado escuchando en el 5432.
- Las credenciales se leen del `.env` (que no se sube a git). La contraseña local se generó aleatoriamente.
- Adminer está fijado a la versión `4.8.1` para que no cambie sin avisar.

## Migraciones y modelo de datos

### Qué es una migración

Una **migración** es un archivo SQL numerado (`001_estaciones.sql`, `002_...`) que cambia la estructura de la base de datos.
`python -m backend.comun.migrar` los aplica en orden y apunta cada uno en la tabla `migraciones`.
Así, cualquiera (tu ordenador, Docker, la CI o AWS) llega exactamente a la misma estructura, y volver a ejecutarlo no rompe nada:
solo aplica las que faltan. Cada migración se aplica dentro de una transacción (o entra entera o no entra) y con un
"candado" de PostgreSQL (`pg_advisory_xact_lock`) para que dos procesos no migren a la vez.

> Decisión: se ejecuta como `python -m backend.comun.migrar` (y no `python backend/comun/migrar.py`) porque así Python
> encuentra el paquete `backend` sin trucos con las rutas.

### Las tres tablas

| Tabla | Qué guarda | Crece... |
|---|---|---|
| `estaciones` | Datos fijos: nombre, dirección, coordenadas, capacidad, fechas de alta y de último cambio | Casi nada (679 filas) |
| `estado_estaciones` | Una fila por estación y lectura: bicis, anclajes, averiados, si alquila/devuelve, `last_reported` y momento de descarga | Mucho (cada 5 minutos) |
| `ejecuciones_ingesta` | Una fila por ejecución: inicio, fin, estado, contadores y error | Una fila cada 5 minutos |

**¿Por qué separar datos fijos y lecturas?** Es la idea de *normalizar*: el nombre o las coordenadas de una estación
no cambian cada 5 minutos, así que repetirlos en cada lectura gastaría espacio y, si cambiasen, habría que corregirlos en miles de filas.
Las lecturas solo guardan el `station_id` y apuntan a `estaciones` con una **clave foránea** (no se puede guardar una lectura de una estación que no existe).

**¿Por qué la restricción única `(station_id, last_reported)`?** El feed se regenera cada ~10 segundos, pero cada estación
solo envía datos nuevos cada 1–3 minutos (y las que están fuera de servicio, nunca). Si descargamos y la estación no ha informado
de nada nuevo, la lectura es idéntica a la anterior. La restricción hace que la base de datos **rechace el duplicado**; con
`ON CONFLICT DO NOTHING` ese rechazo no es un error, simplemente no se inserta. Además, el índice que crea sirve para las
consultas típicas "lecturas de la estación X entre tal y tal fecha".

**Comprobaciones (`CHECK`)**: cantidades ≥ 0, capacidad ≥ 0, nombre no vacío, coordenadas dentro de Madrid
(latitud 40,30–40,65; longitud -3,90 a -3,50), estado de ejecución solo `en_curso`/`correcta`/`fallida` y `fin ≥ inicio`.
Son la última barrera: aunque el código Python tuviese un error, la base de datos no aceptaría datos imposibles.

**Nombres**: `station_id` y `last_reported` conservan el nombre de GBFS para que se vea de dónde salen; el resto está en español.
Además de lo que pedía el bloque, se guardan `bicis_averiadas` y `anclajes_averiados` (son baratos y permiten comprobar la calidad)
y `ejecucion_id` en cada lectura (para saber qué ejecución la trajo).

## La ingesta

`python -m backend.ingesta` hace **una** ejecución:

1. Registra el inicio en `ejecuciones_ingesta` (se guarda enseguida: aunque luego falle todo, queda constancia del intento).
2. Descarga `gbfs.json` y, de las URL que publica, `station_information` y `station_status`.
   - `timeout` de 15 s por petición, `User-Agent` propio del proyecto.
   - **Reintentos con espera creciente** (1 s, 2 s...): si el servidor falla un momento (error 5xx, sin conexión, timeout),
     se vuelve a intentar. Los errores 4xx no se reintentan porque repetir no los arregla.
3. Guarda la **copia bruta** de `station_status` en `data/raw/AAAA/MM/DD/HHMMSS_station_status.json`, antes de validar nada:
   si mañana cambiamos las reglas, podemos reprocesar el pasado. Está detrás de una sola función (`guardar_json_bruto`)
   que en el Bloque 2 se cambiará por una que escriba en S3.
4. **Valida** cada estación y cada lectura con modelos `pydantic`. Lo que no cumple se descarta, se cuenta y se explica en el log
   (p. ej. la estación virtual 2477, con `last_reported = 0`), sin romper la ejecución.
5. Guarda en **una sola transacción** (o entra todo o nada):
   - **Upsert** de `estaciones`: `INSERT ... ON CONFLICT (station_id) DO UPDATE ... WHERE ... IS DISTINCT FROM ...`.
     Inserta las nuevas y actualiza las existentes **solo si algo ha cambiado**, así `fecha_actualizacion` es fiable.
   - Inserción de lecturas con `ON CONFLICT (station_id, last_reported) DO NOTHING`: las repetidas se ignoran.
6. Cierra la ejecución como `correcta` o `fallida` con sus contadores (o el error).

### Idempotencia

Una operación es **idempotente** si hacerla dos veces deja el mismo resultado que hacerla una. Nuestra ingesta lo es:
si el feed no ha cambiado, la segunda ejecución no añade nada. Es importante porque en producción una ejecución puede
repetirse (un reintento de AWS, alguien que la lanza a mano...) y no queremos datos duplicados que falseen los análisis.

Prueba real (3/12/2026): la 1ª ejecución guardó 679 estaciones y 678 lecturas (1 descartada). La 2ª, 22 segundos después,
no cambió ninguna estación, ignoró 666 lecturas repetidas e insertó 12, que eran lecturas realmente nuevas
(las 12 tenían un `last_reported` posterior). Cada ejecución tardó unos 0,5 segundos.

### Otras decisiones

- **Inyección de dependencias**: `ejecutar_ingesta` recibe como parámetros la función de descarga y la de guardado del bruto.
  En producción son las reales; en los tests se cambian por otras que leen los JSON grabados.
- Si una lectura es de una estación que no está en `estaciones`, se descarta (si no, rompería la clave foránea y con ella toda la transacción).
- La conexión trabaja en modo *autocommit* y las transacciones se marcan con `with conexion.transaction():` para que se vea dónde empiezan y acaban.
- Todas las consultas usan parámetros (`%(nombre)s`), nunca texto concatenado: evita la **inyección SQL**.

## La ingesta en Docker

### Dockerfile: capas, caché y usuario no root

`backend/Dockerfile` parte de `python:3.12-slim` (Python oficial sobre Debian reducido). Cada instrucción crea una **capa**:
Docker guarda cada capa en caché y, al reconstruir, reutiliza todas las que no han cambiado.
Por eso se copia **primero `requirements.txt`** y se instalan las dependencias, y **después** el código:
si solo cambia el código (lo habitual), la capa de dependencias se reutiliza y la imagen se construye en segundos.

El contenedor se ejecuta con el usuario **`bicimad` (uid 10001), no con `root`**. Si alguien aprovechara un fallo del programa,
no tendría permisos de administrador dentro del contenedor. Comprobado con `docker compose exec ingesta id`.

`.dockerignore` evita enviar a Docker el `.env` (secretos), `data/`, `.venv`, `.git`, los tests y la documentación:
la imagen solo lleva lo necesario para ejecutar la ingesta.

### El servicio `ingesta` de Docker Compose

- Espera a que `db` esté *healthy* (`depends_on: condition: service_healthy`).
- Al arrancar aplica las migraciones y luego ejecuta la ingesta cada `INTERVALO_INGESTA_MINUTOS` (5) minutos
  (`backend/ingesta/programador.py`). Descuenta lo que tarda cada ejecución para mantener el ritmo.
- Abre una conexión nueva en cada vuelta: si PostgreSQL se reinicia, la siguiente ejecución funciona sola.
- Atiende la señal `SIGTERM` que envía Docker al parar: termina enseguida en vez de esperar a que Docker lo mate a los 10 s.
- Recibe las variables del `.env` como entorno (no van dentro de la imagen) y cambia `POSTGRES_HOST` a `db`,
  que es el nombre del servicio dentro de la red de Docker.
- Comparte la carpeta `./data` con tu ordenador, así los JSON brutos se ven en `data/raw/`.
- Esto es una solución sencilla para local; en producción (Bloque 2) lo hará **AWS EventBridge**.

Logs: `docker compose logs -f ingesta`. Las horas de los logs del contenedor están en **UTC** (una hora menos que en Madrid en invierno).

## Tests

53 tests con `pytest`, en cuatro archivos:

| Archivo | Qué prueba | ¿Base de datos? |
|---|---|---|
| `test_modelos.py` | Los modelos aceptan los datos reales y rechazan los malos (negativos, coordenadas fuera de Madrid, campos que faltan, `last_reported = 0`) | No |
| `test_descarga.py` | Reintentos con espera creciente, no reintentar 4xx, URL leídas del índice, User-Agent, ruta del JSON bruto | No |
| `test_ingesta_bd.py` | Ingesta completa, idempotencia, solo lecturas nuevas, upsert, datos malos descartados, descarga fallida registrada | Sí |
| `test_calidad.py` | Cada comprobación de calidad detecta su problema y no da falsos positivos con los datos reales | Sí |

### Por qué los tests no usan internet

- **Repetibles**: el feed cambia cada pocos segundos. Con los JSON grabados (`backend/tests/fixtures/`), el resultado esperado es siempre el mismo (p. ej. "679 estaciones y 678 lecturas").
- **Rápidos y fiables**: no dependen de la red ni de que el servidor de BiciMAD funcione en ese momento. Los 53 tests tardan unos 3 segundos.
- **Respetuosos**: no cargamos el servidor público cada vez que alguien ejecuta los tests.
- **Permiten probar los fallos**: con `httpx.MockTransport` simulamos errores 503, 404 o respuestas que no son JSON, cosa imposible de forzar con el servidor real.

La descarga se sustituye gracias a la **inyección de dependencias** (`ejecutar_ingesta(..., descargar=descarga_falsa(...))`).
En la CI la URL del feed es falsa a propósito (`https://feed-falso.invalid/...`): si algún test intentase salir a internet, fallaría.

### Base de datos de pruebas separada

Los tests de base de datos usan `bicimad_test` (variable `POSTGRES_DB_TEST`), otra base dentro del mismo PostgreSQL de Docker.
Al empezar la sesión de tests se crea si no existe, se vacía entera y se migra; cada test empieza con las tablas vacías (`TRUNCATE`).
Hay una protección: si `POSTGRES_DB_TEST` fuese igual que `POSTGRES_DB`, los tests se niegan a ejecutarse. **Nunca tocan la base de desarrollo.**

## Integración continua (CI)

`.github/workflows/ci.yml` se ejecuta en GitHub en cada push y pull request:

1. Arranca un PostgreSQL 16 desechable como *service* (con su healthcheck).
2. Instala Python 3.12 y las dependencias de `requirements.txt` (con caché de pip).
3. `ruff check .` (errores y estilo) y `ruff format --check .` (formato).
4. `pytest -v`.

No usa ningún secreto: la contraseña de ese PostgreSQL es de usar y tirar. Los permisos del workflow son de solo lectura.
Si algo falla, GitHub marca el commit en rojo: nadie puede romper el proyecto sin enterarse.

## Comprobaciones de calidad

`python -m backend.ingesta.calidad` revisa los datos ya guardados:

- **Ejecuciones fallidas o atascadas** (en curso desde hace más de 30 minutos: el proceso murió).
- **Huecos** entre ejecuciones consecutivas mayores que el doble del intervalo (10 minutos): la ingesta estuvo parada.
- **Estaciones sin lecturas recientes** (por defecto, 1 hora; se cambia con `--horas-sin-lecturas`).
- **Lecturas imposibles**: bicis + anclajes por encima de la capacidad, o un `last_reported` posterior al momento de la descarga.

Limitación conocida: la capacidad se compara con la **actual** de la estación (no guardamos el historial de capacidades).

## Resultados reales (3/12/2026)

- Feed: 679 estaciones, `ttl` de unos 10–15 s → intervalo de ingesta de **5 minutos**.
- Prueba del Paso 7: el contenedor hizo **8 ejecuciones en 35 minutos** (10:07–10:42 UTC), todas correctas.
  Cada una insertó entre 663 y 666 lecturas nuevas e ignoró entre 12 y 15 repetidas (estaciones que no habían informado en esos 5 minutos).
- Total tras la prueba: 679 estaciones, **6.005 lecturas** y 10 ejecuciones (2 manuales + 8 del contenedor). La tabla de lecturas ocupa 1.160 kB (unos 198 bytes por fila, índices incluidos).
- `calidad.py`: 0 ejecuciones fallidas, 0 huecos, 0 lecturas imposibles y 12 estaciones sin lecturas en la última hora
  (la virtual y 11 fuera de servicio que dejaron de informar entre el 20/11 y el 2/12).
- 53 tests en verde en unos 3 segundos; `ruff` sin errores.

## Decisiones tomadas por ambigüedad

- El repositorio se creó con `git init` dentro de la carpeta (no había clon de GitHub). Falta añadir el remoto y subirlo.
- `httpx` en lugar de `requests` (timeouts claros y `MockTransport` para los tests).
- PostgreSQL publicado en el **5433** de Windows y conexión a `127.0.0.1` (ver más arriba).
- Las lecturas con `last_reported = 0` se descartan (no se pueden situar en el tiempo).
- Además de lo pedido, se guardan bicis/anclajes averiados y el `ejecucion_id` de cada lectura.
- Scripts ejecutados como módulos (`python -m backend.comun.migrar`) en vez de por ruta.
- `pytest` y `ruff` están en `requirements.txt`, así que también se instalan en la imagen Docker. Se podrían separar en un `requirements-dev.txt`.
- `actionlint` no se pudo ejecutar; el workflow se validó con Python y simulando la CI en una copia limpia.

## Guion para una entrevista (2 minutos)

> "BiciMAD Radar empieza con un pipeline de datos en local. Exploré primero el feed GBFS de BiciMAD: 679 estaciones, se regenera cada
> unos 10 segundos y tiene rarezas, como una estación virtual sin fecha de lectura. Con eso diseñé el modelo en PostgreSQL:
> una tabla de estaciones con los datos fijos, otra de lecturas que crece, y otra que registra cada ejecución.
> La ingesta lee del índice las URL, descarga con reintentos y espera creciente, guarda primero el JSON bruto, valida cada fila
> con pydantic y descarta lo inválido sin romperse, y carga todo en una transacción. Es idempotente: una restricción única por
> estación y `last_reported` más `ON CONFLICT DO NOTHING` impiden duplicados aunque se ejecute dos veces.
> Todo corre en Docker Compose, con un contenedor sin root que ingesta cada 5 minutos. Tengo 53 tests que no usan internet
> (JSON grabados y transportes HTTP simulados) y una base de pruebas separada, y GitHub Actions los ejecuta en cada push con un
> PostgreSQL real. Por último, un script de calidad detecta ejecuciones fallidas, huecos y lecturas imposibles."
