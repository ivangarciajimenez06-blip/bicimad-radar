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
