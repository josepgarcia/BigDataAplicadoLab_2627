# Módulo 02 - Ingesta de datos

Kafka 4.3.1 en modo KRaft para los bloques **02 Kafka** y **03 Productores, consumidores y recuperación**, Kafka Connect para el bloque **04** y Airflow 3.3.0 para el bloque **05**. Cada servicio se enciende cuando lo pide el bloque.

| Servicio | Cuándo | Contenedor | Puerto en el anfitrión | Dirección interna |
|---|---|---|---|---|
| `kafka` | Bloques 02–05 | `m02-kafka` | 9092 (clientes Python) | `kafka:29092` (contenedores y comandos dentro del broker) |
| `connect` (perfil `connect`) | Bloque 04 | `m02-connect` | 8083 (API REST) | `/data` = carpeta `connect-data/` |
| `airflow` (perfil `airflow`) | Bloque 05 | `m02-airflow` | 8081 (UI) | `/opt/airflow` en volumen; DAGs desde `airflow/dags/` |

- Un broker que también es controlador KRaft. Factor de réplica 1.
- El volumen `kafka-data` guarda los eventos, los offsets confirmados de los grupos y los conectores. El volumen `airflow-home` guarda el historial, los logs, las credenciales generadas y los resultados.
- Puertos publicados solo en `127.0.0.1`. No coinciden con los de `modulo01`, así que los dos módulos pueden funcionar a la vez si hay memoria.
- Memoria limitada a 1 GB para Kafka, 1 GB para Connect y 3 GB para Airflow.

## Procedencia

Este módulo parte de `modulo2kafka` del curso 2025/26 y del patrón de perfiles de su `modulo3`. Connect y Airflow no existían el curso pasado y vienen del laboratorio de los apuntes.

| Del curso pasado | Qué cambia |
|---|---|
| Un broker KRaft (`broker,controller`), `CLUSTER_ID` fijo y volumen `kafka-data` | Imagen `apache/kafka:4.3.1` fijada (antes `confluentinc/cp-kafka:latest`), así que los comandos de los apuntes están en `/opt/kafka/bin/*.sh`. Hay dos listeners: `localhost:9092` para el anfitrión y `kafka:29092` para los contenedores. Antes solo existía `localhost:9092`, que no sirve a Connect. |
| Productor y consumidor de Eurovisión (`votos-eurovision`, `grupo-escrutinio`) | Usan `kafka-python==3.0.11` y aceptan `--bootstrap-server`. Los votantes ficticios (`V06`…`V77`) se reparten dos por partición. El consumidor muestra qué particiones le asigna Kafka. |
| Contenedor llamado `kafka-broker-1` | El servicio se llama `kafka`, como en los apuntes (`docker compose exec kafka ...`). |
| Perfiles de Compose (`modulo3`) | `connect` y `airflow` están en perfiles. `docker compose up -d` sin más solo arranca Kafka. |

## Requisitos

- Docker y Docker Compose v2.
- Python 3.11 o posterior en el anfitrión para los clientes del bloque 03 (`kafka-python`).
- Make es opcional. Todas las órdenes tienen su equivalente `docker compose`.
- **Memoria** (medida en reposo): Kafka unos 370 MB, Connect unos 390 MB y Airflow unos 920 MB. Con los tres a la vez son unos 1,7 GB. En Docker Desktop asigna al menos 4 GB.
- La primera vez se descargan unos 2 GB de imágenes y se construye Connect, que necesita Internet para bajar `connect-file-4.3.1.jar` de Maven Central.
- Windows: ver [Uso en Windows 11](../README.md#uso-en-windows-11).

## Arranque

Todo se ejecuta **desde esta carpeta (`modulo02/`)** en una terminal del anfitrión. No hace falta `--env-file` ni `-f`, porque Compose lee `compose.yaml` y, si existe, `.env`.

| Bloque | Sin make | Con make |
|---|---|---|
| 02–03 Kafka | `docker compose up -d --wait kafka` | `make up` |
| 04 Connect | `docker compose up -d --wait connect` | `make up-connect` |
| 05 Airflow | `docker compose up -d --wait airflow` | `make up-airflow` |
| Estado | `docker compose --profile "*" ps` | `make status` |
| Parar sin perder datos | `docker compose --profile "*" down` | `make down` |
| Borrar todo (eventos, offsets, historial) | `docker compose --profile "*" down -v` | `make clean` |

`--wait` devuelve el control cuando el servicio está `healthy`. Al nombrar `connect` o `airflow`, su perfil se activa solo. Connect arranca también Kafka si no estaba en marcha. Airflow no depende de Kafka.

Para cambiar puertos o el UID de Connect, copia `.env.example` a `.env` y edítalo. Si cambias `BDA_KAFKA_PORT`, pasa también `--bootstrap-server localhost:<puerto>` a los scripts Python.

`make help` lista el resto: `shell-kafka`, `topics`, `groups`, `venv`, `airflow-password` y `test`.

## Recorrido

### Bloque 02: Kafka en KRaft

Terminal 1, en `modulo02/`:

```bash
docker compose up -d --wait kafka
docker compose ps                     # m02-kafka ... (healthy)
docker compose exec kafka bash        # entra en el broker
```

Dentro del broker (el prompt cambia a `.../$`):

```bash
/opt/kafka/bin/kafka-topics.sh --bootstrap-server kafka:29092 --create \
  --topic crypto.ticker.v1 --partitions 3 --replication-factor 1 --config retention.ms=604800000
/opt/kafka/bin/kafka-topics.sh --bootstrap-server kafka:29092 --describe --topic crypto.ticker.v1
```

Salida esperada: `Created topic crypto.ticker.v1.` y tres líneas `Partition: 0|1|2  Leader: 1  Replicas: 1  Isr: 1`. El aviso `WARNING: Due to limitations in metric names, topics with a period ('.') ...` es normal.

Consumidor en la terminal 1 (dentro del broker) y productor en una terminal 2 (`docker compose exec kafka bash`). Usa las órdenes de los apuntes con `--bootstrap-server kafka:29092`. Al arrancar, el consumidor muestra el aviso `The consumer rebalance protocol (KIP-848) is production-ready!...`; se puede ignorar. Detén el consumidor con Ctrl-C, publica otro evento y vuelve a lanzarlo con `--from-beginning`: aparecen los dos eventos.

### Bloque 03: clientes Python, grupos y recuperación

Prepara el entorno una vez. En `modulo02/` ejecuta `make venv`, o a mano:

```bash
cd python
python3 -m venv .venv
source .venv/bin/activate             # PowerShell: .venv\Scripts\Activate.ps1
python -m pip install -r requirements.txt
```

En cada terminal nueva: `cd modulo02/python && source .venv/bin/activate`.

```bash
python productor_cotizaciones.py --symbol BTCUSDT    # Publicado en topic=crypto.ticker.v1, partición=N, offset=M
python consumidor_inspeccion.py                      # cliente=inspeccion-demo partición=... key=BTCUSDT ...
```

Se ven avisos `DeprecationWarning: key_serializer does not implement kafka.serializer.Serializer`. Son normales con la versión fijada. Para ocultarlos: `export PYTHONWARNINGS=ignore`.

**Kafka conserva los offsets.** Para el consumidor, publica otro evento y vuelve a lanzar `consumidor_inspeccion.py` con el mismo grupo. Solo lee el evento nuevo.

**Recrear el broker conservando el volumen.** En `modulo02/`:

```bash
docker compose up -d --wait --force-recreate kafka     # contenedor nuevo, mismo volumen
docker compose exec kafka /opt/kafka/bin/kafka-consumer-groups.sh \
  --bootstrap-server kafka:29092 --describe --all-groups
```

El contenedor es nuevo, pero los topics, los mensajes y el `CURRENT-OFFSET` de cada grupo son los mismos que antes. `down` seguido de `up` da el mismo resultado. `down -v` sí lo borraría todo.

#### Eurovisión: claves, particiones y grupos

Esta es la práctica del curso pasado, con identificadores ficticios de votante. Primero crea el topic con 3 particiones. Si no lo creas, el productor lo crea automáticamente con **1** partición y el reparto no se ve:

```bash
# modulo02/
docker compose exec kafka /opt/kafka/bin/kafka-topics.sh --bootstrap-server kafka:29092 \
  --create --topic votos-eurovision --partitions 3 --replication-factor 1
```

En cuatro terminales (`modulo02/python`, con el entorno activo), una orden por terminal:

```bash
python consumidor_votos.py --client-id terminal-a     # y terminal-b, terminal-c, terminal-d
```

Cada consumidor muestra `📌 terminal-x: particiones asignadas [N]`. Con el cuarto, uno queda en `sin particiones asignadas en este reparto`. Durante los repartos intermedios también se ven mensajes vacíos: lo que cuenta es el último. En una quinta terminal:

```bash
python productor_votos.py --votos 20
```

Cada voto muestra `key=V17 -> partición=2 ...` y el productor termina con el resumen `V17 -> [2]`: cada votante va siempre a la misma partición. Para verlo desde el broker:

```bash
docker compose exec kafka /opt/kafka/bin/kafka-consumer-groups.sh --bootstrap-server kafka:29092 \
  --describe --group grupo-escrutinio --members --verbose     # un CLIENT-ID con #PARTITIONS 0
```

Cierra con Ctrl-C un consumidor que tenga partición. A los pocos segundos, el que no tenía ninguna la recibe. Si en vez de pulsar Ctrl-C cierras la ventana, Kafka tarda hasta 45 s (`session.timeout.ms`) en repartir.

La misma práctica con `crypto.ticker.v1` (`consumidor_inspeccion.py --group procesamiento-demo-v1 --client-id terminal-a --max-messages 0`) y la recuperación con `consumidor_archivo.py` y `FALLO_COMMIT` funcionan tal como vienen en los apuntes. En un topic nuevo, el JSONL termina con los offsets `0, 0, 1, 2`.

### Bloque 04: Kafka Connect

```bash
# modulo02/
docker compose up -d --wait connect           # la primera vez construye bda-m02-connect:4.3.1
curl --fail --show-error http://localhost:8083/connector-plugins     # FileStreamSinkConnector y FileStreamSourceConnector
docker compose exec connect sh -c 'id; test -r /data/cotizaciones.txt && test -w /data && echo PERMISOS_OK'
```

Después vienen los conectores de los apuntes con `--data @kafka-connect/file-source.json` (y `file-sink.json`, `file-sink-dlq.json`). Las rutas son relativas a `modulo02/`. Al añadir líneas a `connect-data/cotizaciones.txt`, aparecen en `connect-data/cotizaciones-salida.txt`. Ese fichero no está en git: Connect lo crea al arrancar copiando `cotizaciones.ejemplo.txt` (tres líneas), así que tus líneas no ensucian el repositorio. No lo borres ni lo trunques durante el bloque: el source guarda su posición en Connect. Un segundo POST con el mismo nombre devuelve `409`. Para probar la DLQ, `no-es-json` llega a `laboratorio.connect.dlq.v1` y el sink sigue `RUNNING`. Al leer la DLQ con `print.headers=true`, la cabecera `__connect.errors.exception.stacktrace` ocupa decenas de líneas y el valor `no-es-json` aparece al final.

Para reiniciar solo el worker: `docker compose stop connect && docker compose start connect`. Los conectores y sus offsets siguen en Kafka y no se duplican líneas.

### Bloque 05: Airflow

```bash
# modulo02/
docker compose up -d --wait airflow
make airflow-password       # o: docker compose exec airflow cat /opt/airflow/simple_auth_manager_passwords.json.generated
```

Abre `http://localhost:8081` con el usuario `admin` y la contraseña generada. No la copies en las entregas.

```bash
docker compose exec airflow airflow dags list
docker compose exec airflow airflow dags test crypto_batch_capture_v1 -f /opt/airflow/dags/crypto_batch_capture_v1.py
docker compose exec airflow bash -c 'ls /opt/airflow/resultados && head -n 1 /opt/airflow/resultados/*.json'
```

El DAG empieza pausado. Actívalo en la UI y lanza ejecuciones con parámetros:

- `{"fallo_transitorio": true}`: la captura falla en el intento 1, espera 1 minuto y el intento 2 termina en `success`.
- `{"precio_invalido": true}`: `validar_contrato` queda en `failed` y `registrar_ejecucion` en `upstream_failed`.

Al activarlo se lanza también la ejecución horaria más reciente. Pausa el DAG al terminar.

Para recrear el servicio conservando el volumen: `docker compose up -d --wait --force-recreate airflow` (o `docker compose restart airflow`). El historial de ejecuciones, los logs y el JSON siguen ahí.

## Pruebas

```bash
make test           # test-kafka + test-connect + test-airflow (~2,5 min con imágenes descargadas)
```

- `test-kafka`: consola del broker, clientes Python desde el anfitrión, reanudación por offset confirmado y Eurovisión (misma clave → misma partición).
- `test-connect`: plugin, permisos de `/data`, fichero → Kafka → fichero y JSON inválido a la DLQ con el sink en `RUNNING`.
- `test-airflow`: ejecución correcta, fallo transitorio con reintento y dato inválido, lanzados por el scheduler.

Las pruebas usan topics, conectores, grupos y ficheros `prueba-<fecha>` propios y los borran al acabar. No tocan los de las prácticas.

## Diagnóstico

| Síntoma | Causa probable | Qué hacer |
|---|---|---|
| `Bind for 127.0.0.1:9092 failed: port is already allocated` | Otro Kafka (el del curso pasado, otro laboratorio) usa el puerto | `docker ps` para localizarlo y pararlo, o pon `BDA_KAFKA_PORT=19092` en `.env` y usa `--bootstrap-server localhost:19092` |
| Python: `NoBrokersAvailable` | Kafka parado o puerto distinto | `docker compose ps`; comprueba el puerto. Desde el anfitrión es `localhost:9092`, nunca `kafka:29092` |
| Un comando dentro de un contenedor no conecta con `localhost:9092` | Dentro de un contenedor, `localhost` es ese mismo contenedor | Dentro de contenedores, usa `kafka:29092` |
| `connect` no llega a `healthy` | Kafka no está sano o falta memoria | `docker compose logs --tail 50 connect` |
| El sink queda `FAILED` con `AccessDeniedException` en `/data/...` | En Linux, tu UID no es 1000 | `id -u`; pon ese valor en `BDA_LAB_UID` de `.env` y ejecuta `docker compose up -d connect` |
| Al construir Connect: `sha512sum: WARNING` o error de `curl` | Sin acceso a Maven Central o descarga corrupta | Revisa la red y repite `docker compose build connect` |
| Un consumidor del grupo no recibe nada | Hay más consumidores que particiones, o todas sus claves caen en otra partición | `kafka-consumer-groups.sh --describe --group ... --members --verbose` |
| `votos-eurovision` con 1 partición | El productor lo creó antes que `kafka-topics.sh --create` | Usa otro nombre de topic (`--topic votos-eurovision-v2` en los dos scripts) y créalo con 3 particiones |
| Tras `docker compose down`, `m02-connect` o `m02-airflow` siguen en marcha | `down` sin perfil solo actúa sobre Kafka | `docker compose --profile "*" down` (o `make down`) |
| Airflow: la UI no responde | Todavía está arrancando | `docker compose logs -f airflow`; `docker compose ps` debe mostrar `healthy` |

## Qué demuestra y qué no

Demuestra publicación y lectura, claves y particiones, grupos de consumidores y reparto, offsets confirmados que sobreviven a la recreación del broker, integración declarativa con Connect y una DLQ, y orquestación con reintentos en Airflow.

No demuestra replicación ni alta disponibilidad (un solo broker y réplica 1), escalado horizontal real (todo corre en un equipo) ni un despliegue de producción: no hay autenticación ni cifrado, y Airflow funciona en modo `standalone` con SQLite.
