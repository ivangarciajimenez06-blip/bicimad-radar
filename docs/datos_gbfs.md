# Datos: el feed GBFS de BiciMAD

> Todos los números de este documento salen de la exploración del **3 de diciembre de 2026 a las 09:52 UTC**
> (`python -m backend.ingesta.explorar_feed`). Las copias exactas están en `backend/tests/fixtures/`.

## Qué es GBFS

**GBFS** (*General Bikeshare Feed Specification*) es un estándar abierto para publicar datos de sistemas de bicicleta compartida.
Son archivos JSON en URL públicas. BiciMAD publica la **versión 2.3**. No hace falta registro ni clave.

- Índice: `https://madrid.publicbikesystem.net/customer/gbfs/v2/gbfs.json`
- Publicado por el Ayuntamiento de Madrid / EMT como datos abiertos.
- Condiciones de uso: <https://mobilitylabs.emtmadrid.es/sip/terms-of-use>

Todos los archivos tienen la misma "envoltura":

```json
{ "last_updated": 1796291527, "ttl": 11, "version": "2.3", "data": { ... } }
```

- `last_updated`: cuándo se generaron los datos (marca de tiempo Unix, en segundos, UTC).
- `ttl` (*time to live*): durante cuántos segundos los datos se consideran actuales. Descargar más a menudo no aporta nada.

## Los feeds

### `gbfs.json` (índice)

Lista, por idioma, el nombre y la URL de cada feed. Idiomas disponibles: `en`, `es`, `fr`, `nl`. Usamos **`es`**.
Feeds publicados: `gbfs_versions`, `geofencing_zones`, `station_information`, `station_status`, `system_information`,
`system_pricing_plans`, `system_regions`, `vehicle_types`.

**Regla del proyecto:** las URL de `station_information` y `station_status` se leen siempre de este índice; nunca se escriben a mano.

### `station_information` (datos fijos de cada estación)

679 estaciones. Cambia muy poco (altas, bajas, cambios de capacidad).

| Campo | Tipo | Lo usamos | Significado |
|---|---|---|---|
| `station_id` | texto | ✅ | Identificador de la estación en GBFS (p. ej. `"1406"`). Es texto aunque parezca número. |
| `name` | texto | ✅ | Nombre visible, con el número delante (p. ej. `"2 - Metro Callao"`). |
| `address` | texto | ✅ | Dirección (p. ej. `"Calle Miguel Moya, 1"`). Presente en las 679. |
| `lat`, `lon` | decimal | ✅ | Coordenadas WGS84. |
| `capacity` | entero | ✅ | Número total de anclajes. |
| `short_name` | texto | — | Número de la estación para el usuario (`"2"`). |
| `physical_configuration` | texto | — | `ELECTRICBIKESTATION` (629), `REGULAR` (49), falta en 1. |
| `is_virtual_station` | booleano | — | `true` en 1 estación (ver rarezas). |
| `is_charging_station` | booleano | — | Si carga las bicis eléctricas: `true` en 629. |
| `external_id`, `obcn`, `groups`, `rental_methods`, `rental_uris`, `station_area`, `geofenced_capacity`, `altitude`, `nearby_distance`, `_bluetooth_id`, `_ride_code_support`, `cross_street`, `post_code` | varios | — | Datos internos o que no necesitamos de momento. `cross_street` solo aparece en 5 y `post_code` en 83. |

### `station_status` (estado en tiempo real)

679 estaciones (los mismos `station_id` que en `station_information`, sin que falte ni sobre ninguno).

| Campo | Tipo | Lo usamos | Significado |
|---|---|---|---|
| `station_id` | texto | ✅ | Enlaza con `station_information`. |
| `num_bikes_available` | entero | ✅ | Bicis que se pueden coger ahora. |
| `num_docks_available` | entero | ✅ | Anclajes libres para devolver una bici. |
| `num_bikes_disabled` | entero | ✅ | Bicis averiadas/bloqueadas en la estación. |
| `num_docks_disabled` | entero | ✅ | Anclajes averiados. |
| `is_installed` | booleano | ✅ | La estación está físicamente instalada. |
| `is_renting` | booleano | ✅ | Se pueden coger bicis. |
| `is_returning` | booleano | ✅ | Se pueden devolver bicis. |
| `last_reported` | entero (Unix) | ✅ | Última vez que **la estación** envió su estado. Es distinto de `last_updated` del archivo. |
| `status` | texto | — | `IN_SERVICE` (667) o `NOT_IN_SERVICE` (12). Coincide con `is_renting`/`is_returning`. |
| `num_bikes_overflow` | entero | — | Bicis dejadas fuera de anclaje en la zona de la estación (165 estaciones con alguna). |
| `vehicle_types_available`, `vehicle_docks_available` | lista | — | Desglose por tipo de vehículo. Solo existe un tipo: `EFIT` (bici eléctrica). |
| `traffic` | — | — | Siempre `null` en las 679. |

Totales en el momento de la exploración: **4.878 bicis disponibles** y **10.192 anclajes libres**.
112 estaciones tenían 0 bicis y 23 tenían 0 anclajes libres.

## Rarezas encontradas

1. **Estación virtual con `last_reported = 0`.** La estación `2477` ("Parking Recoletos - Estación Virtual") tiene
   `is_virtual_station = true`, no tiene `physical_configuration` ni `rental_methods`, y su `last_reported` vale `0`
   (es decir, 1 de enero de 1970). **Decisión:** una lectura sin `last_reported` válido no se puede situar en el tiempo,
   así que la ingesta **la descarta y la cuenta en el log**. La estación sí se guarda en `estaciones`.
2. **Estaciones fuera de servicio con datos antiguos.** 12 estaciones están `NOT_IN_SERVICE` (`is_renting` e `is_returning` a `false`,
   `is_installed` a `true`) y su `last_reported` tiene entre 0 y 13 días. Se guardan normalmente: como `last_reported` no cambia,
   la restricción única evita que se dupliquen en cada descarga.
3. **Bicis + anclajes no suman la capacidad.** En ninguna estación `bicis + anclajes (+ averiados)` supera `capacity`,
   pero en 664 de 679 suma **menos** (solo en 15 coincide). Es decir, `capacity` es un máximo, no una suma exacta.
   La comprobación de calidad buscará el caso imposible (suma **mayor** que la capacidad).
4. **`ttl` muy corto y variable.** El `ttl` fue 15 s en el índice, 9 s en `station_information` y 11 s en `station_status`.
   Parece indicar los segundos que faltan hasta la siguiente regeneración, no un valor fijo.
5. **Antigüedad de `last_reported`.** Sin contar los casos anteriores, la mediana es 67 s y el percentil 90, 162 s:
   cada estación informa más o menos cada 1–3 minutos.
6. **Campos opcionales.** `cross_street`, `post_code` y `station_area` no aparecen en todas las estaciones. Ninguno de los que usamos falta nunca
   (salvo el caso de la estación virtual).
7. **Coordenadas.** Latitud entre 40,333 y 40,516; longitud entre -3,816 y -3,549. La base de datos acepta un margen
   que cubre el municipio de Madrid (latitud 40,30–40,65; longitud -3,90 a -3,50).

## Intervalo de ingesta: 5 minutos

- **No más frecuente que el `ttl`:** el `ttl` es de unos 10–15 segundos, así que 5 minutos lo respeta de sobra.
- **Suficiente para el uso:** cada estación informa cada 1–3 minutos; con 5 minutos se ve bien cómo se vacían y llenan
  las estaciones a lo largo del día, que es lo que necesita el modelo de predicción.
- **Volumen y coste:** son 288 ejecuciones al día (unas 8.640 al mes), muy por debajo de los límites gratuitos de AWS Lambda
  del Bloque 2. Cada ejecución añade como mucho 679 lecturas (menos, porque las que no cambian se ignoran).
- **Respeto al servicio:** 3 peticiones (índice + 2 feeds) cada 5 minutos es una carga mínima para el servidor público.

Se configura con la variable `INTERVALO_INGESTA_MINUTOS` (valor por defecto: 5).
