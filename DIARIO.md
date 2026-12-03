# Diario de BiciMAD Radar

Una entrada por bloque, en primera persona y con números reales.

Formato de cada entrada:

```
## Bloque XX · Título del bloque

### Hecho
- ...

### Aprendido
- ...

### Problemas y cómo los resolví
- ...
```

---

## Bloque 01 · Fundamentos y pipeline en local

### Hecho
- Creé el repositorio con su estructura, `.gitignore` de seguridad, `.gitattributes` y dependencias fijadas.
- Exploré el feed GBFS: 679 estaciones, `ttl` de 10–15 s. Elegí ingerir cada 5 minutos.
- Levanté PostgreSQL 16 y Adminer con Docker Compose, con healthchecks.
- Diseñé tres tablas con migraciones numeradas: `estaciones`, `estado_estaciones` y `ejecuciones_ingesta`.
- Programé la ingesta: descarga con reintentos, copia bruta, validación con pydantic, upsert y carga sin duplicados.
- La metí en un contenedor sin root que se ejecuta cada 5 minutos: 8 ejecuciones en 35 minutos, todas correctas, 6.005 lecturas en total.
- Escribí 53 tests sin internet y una CI en GitHub Actions con PostgreSQL. Añadí un script de calidad de datos.

### Aprendido
- La diferencia entre imagen, contenedor y volumen, y por qué importan el healthcheck y el orden de las capas del Dockerfile.
- Qué es la idempotencia y cómo la garantizan una restricción única y `ON CONFLICT DO NOTHING`.
- Que `last_reported` (cuándo informó la estación) no es lo mismo que `last_updated` (cuándo se generó el archivo).
- Por qué los tests no deben depender de internet y cómo sustituir la descarga con inyección de dependencias.

### Problemas y cómo los resolví
- La carpeta del proyecto caía dentro de un repositorio git accidental en mi carpeta de usuario: creé un repositorio propio dentro del proyecto.
- Ya tenía PostgreSQL instalado en Windows en el puerto 5432: publiqué el de Docker en el 5433.
- Los tests tardaban 122 s porque en Windows `localhost` prueba antes IPv6 y cada conexión esperaba 10 s. Con `127.0.0.1` bajaron a 3 s.
- Una estación virtual trae `last_reported = 0`: decidí descartar esa lectura y contarla en el log.
