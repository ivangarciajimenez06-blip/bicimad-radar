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
