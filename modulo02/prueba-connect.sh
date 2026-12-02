#!/bin/bash
# Prueba de humo de Kafka Connect (bloque 04): fichero -> Kafka -> fichero y DLQ.
# Usa conectores, topics y ficheros prueba-<fecha> propios y los borra al acabar.
set -euo pipefail
cd "$(dirname "${BASH_SOURCE[0]:-.}")"

DC="docker compose"
docker compose version >/dev/null 2>&1 || DC="docker-compose"
readonly SUFIJO="$(date +%Y%m%d%H%M%S)"
readonly API="http://localhost:${BDA_CONNECT_PORT:-8083}"
readonly ENTRADA="prueba-${SUFIJO}.txt"
readonly SALIDA="prueba-${SUFIJO}-salida.txt"
readonly VALIDOS="prueba-${SUFIJO}-validos.txt"
readonly T_TEXTO="prueba.${SUFIJO}.texto"
readonly T_JSON="prueba.${SUFIJO}.json"
readonly T_DLQ="prueba.${SUFIJO}.dlq"
FALLOS=0

kafka() { $DC exec -T kafka /opt/kafka/bin/"$@" 2>/dev/null; }
ok() { echo "✅ $1"; }
ko() { echo "❌ $1"; FALLOS=$((FALLOS + 1)); }
registrar() { curl -fsS -X POST -H 'Content-Type: application/json' --data "$1" "$API/connectors" >/dev/null; }
estado() { curl -fsS "$API/connectors/$1/status" | grep -o '"state":"[A-Z]*"' | sort -u | tr '\n' ' '; }
esperar_linea() { # fichero texto
  local i
  for i in $(seq 1 20); do
    grep -qF -- "$2" "connect-data/$1" 2>/dev/null && return 0
    sleep 1
  done
  return 1
}
limpiar() {
  local c t
  for c in "prueba-${SUFIJO}-source" "prueba-${SUFIJO}-sink" "prueba-${SUFIJO}-dlq"; do
    curl -fsS -X DELETE "$API/connectors/$c" >/dev/null 2>&1 || true
  done
  for c in sink dlq; do
    kafka kafka-consumer-groups.sh --bootstrap-server kafka:29092 --delete --group "connect-prueba-${SUFIJO}-$c" >/dev/null || true
  done
  kafka kafka-consumer-groups.sh --bootstrap-server kafka:29092 --delete --group "prueba-${SUFIJO}-consola" >/dev/null || true
  for t in "$T_TEXTO" "$T_JSON" "$T_DLQ"; do
    kafka kafka-topics.sh --bootstrap-server kafka:29092 --delete --if-exists --topic "$t" || true
  done
  $DC exec -T connect sh -c "rm -f /data/prueba-${SUFIJO}*" 2>/dev/null || true
}
trap limpiar EXIT

echo "📦 Plugins y permisos del montaje /data"
curl -fsS "$API/connector-plugins" | grep -q FileStreamSourceConnector && ok "plugin FileStream cargado" || ko "falta el plugin FileStream"
$DC exec -T connect sh -c 'test -r /data/cotizaciones.txt && test -w /data' && ok "Connect lee y escribe en /data (connect-data/)" \
  || ko "Connect no puede escribir en /data: revisa BDA_LAB_UID (id -u) en .env"

echo "📦 Fichero -> Kafka -> fichero"
printf '%s\n' 'BTCUSDT|68421.73' 'ETHUSDT|3120.42' > "connect-data/$ENTRADA"
registrar "{\"name\":\"prueba-${SUFIJO}-source\",\"config\":{\"connector.class\":\"FileStreamSource\",\"tasks.max\":\"1\",\"file\":\"/data/$ENTRADA\",\"topic\":\"$T_TEXTO\"}}"
registrar "{\"name\":\"prueba-${SUFIJO}-sink\",\"config\":{\"connector.class\":\"FileStreamSink\",\"tasks.max\":\"1\",\"file\":\"/data/$SALIDA\",\"topics\":\"$T_TEXTO\"}}"
echo 'SOLUSDT|151.09' >> "connect-data/$ENTRADA"
esperar_linea "$SALIDA" 'SOLUSDT|151.09' && ok "la línea añadida llega al fichero de salida" || ko "no llegó la línea al fichero de salida"
[[ "$(estado "prueba-${SUFIJO}-source")" == '"state":"RUNNING" ' ]] && ok "source y su tarea RUNNING" || ko "source: $(estado "prueba-${SUFIJO}-source")"

echo "📦 JSON inválido a la DLQ"
kafka kafka-topics.sh --bootstrap-server kafka:29092 --create --topic "$T_JSON" --partitions 1 --replication-factor 1 >/dev/null
registrar "{\"name\":\"prueba-${SUFIJO}-dlq\",\"config\":{\"connector.class\":\"FileStreamSink\",\"tasks.max\":\"1\",\"file\":\"/data/$VALIDOS\",\"topics\":\"$T_JSON\",\"value.converter\":\"org.apache.kafka.connect.json.JsonConverter\",\"value.converter.schemas.enable\":\"false\",\"errors.tolerance\":\"all\",\"errors.deadletterqueue.topic.name\":\"$T_DLQ\",\"errors.deadletterqueue.topic.replication.factor\":\"1\",\"errors.deadletterqueue.context.headers.enable\":\"true\"}}"
printf '%s\n' '{"muestra":"valida"}' 'no-es-json' '{"muestra":"despues"}' | kafka kafka-console-producer.sh --bootstrap-server kafka:29092 --topic "$T_JSON"
esperar_linea "$VALIDOS" '{muestra=despues}' && ok "los JSON válidos llegan al destino (también el posterior al error)" || ko "faltan JSON válidos en el destino"
DLQ="$(kafka kafka-console-consumer.sh --bootstrap-server kafka:29092 --topic "$T_DLQ" --group "prueba-${SUFIJO}-consola" --from-beginning --max-messages 1 --timeout-ms 20000 || true)"
[[ "$DLQ" == "no-es-json" ]] && ok "el registro inválido está en la DLQ" || ko "DLQ: '$DLQ'"
[[ "$(estado "prueba-${SUFIJO}-dlq")" == '"state":"RUNNING" ' ]] && ok "el sink sigue RUNNING tras el error" || ko "sink DLQ: $(estado "prueba-${SUFIJO}-dlq")"

echo ""
if [[ "$FALLOS" -eq 0 ]]; then echo "🚀 Connect OK"; else echo "⚠️  $FALLOS comprobaciones fallidas"; exit 1; fi
