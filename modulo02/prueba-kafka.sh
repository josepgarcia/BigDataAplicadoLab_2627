#!/bin/bash
# Prueba de humo de Kafka (bloques 02-03). Usa topics prueba.<fecha>.* y los borra al acabar.
set -euo pipefail
cd "$(dirname "${BASH_SOURCE[0]:-.}")"

DC="docker compose"
docker compose version >/dev/null 2>&1 || DC="docker-compose"
export PYTHONWARNINGS=ignore
readonly SUFIJO="$(date +%Y%m%d%H%M%S)"
readonly T_CONSOLA="prueba.${SUFIJO}.consola"
readonly T_VOTOS="prueba.${SUFIJO}.votos"
readonly PY="python/.venv/bin/python"
readonly BOOTSTRAP="localhost:${BDA_KAFKA_PORT:-9092}"
FALLOS=0

kafka() { $DC exec -T kafka /opt/kafka/bin/"$@" 2>/dev/null; }
ok() { echo "✅ $1"; }
ko() { echo "❌ $1"; FALLOS=$((FALLOS + 1)); }
limpiar() {
  local topic
  for topic in "$T_CONSOLA" "$T_VOTOS"; do
    kafka kafka-topics.sh --bootstrap-server kafka:29092 --delete --if-exists --topic "$topic" || true
  done
  kafka kafka-consumer-groups.sh --bootstrap-server kafka:29092 --delete --group "prueba-${SUFIJO}" >/dev/null || true
  kafka kafka-consumer-groups.sh --bootstrap-server kafka:29092 --delete --group "prueba-${SUFIJO}-consola" >/dev/null || true
}
trap limpiar EXIT

echo "📦 Consola del contenedor (kafka:29092)"
kafka kafka-topics.sh --bootstrap-server kafka:29092 --create --topic "$T_CONSOLA" --partitions 3 --replication-factor 1 >/dev/null
echo 'BTCUSDT|{"symbol":"BTCUSDT","price":"68421.73"}' | kafka kafka-console-producer.sh \
  --bootstrap-server kafka:29092 --topic "$T_CONSOLA" --reader-property parse.key=true --reader-property key.separator='|'
LEIDO="$(kafka kafka-console-consumer.sh --bootstrap-server kafka:29092 --topic "$T_CONSOLA" --group "prueba-${SUFIJO}-consola" --from-beginning \
  --max-messages 1 --timeout-ms 15000 --formatter-property print.key=true --formatter-property key.separator=' | ' || true)"
[[ "$LEIDO" == "BTCUSDT | "* ]] && ok "publicación y lectura con clave en la consola" || ko "consola: no se leyó el evento ($LEIDO)"

echo "📦 Clientes Python del anfitrión ($BOOTSTRAP)"
"$PY" python/productor_cotizaciones.py --topic "$T_CONSOLA" --symbol ETHUSDT --bootstrap-server "$BOOTSTRAP" >/dev/null \
  && ok "productor_cotizaciones.py publica desde el anfitrión" || ko "productor_cotizaciones.py no publica en $BOOTSTRAP"
SALIDA="$("$PY" python/consumidor_inspeccion.py --topic "$T_CONSOLA" --group "prueba-${SUFIJO}" \
  --max-messages 2 --bootstrap-server "$BOOTSTRAP" 2>&1 || true)"
[[ "$(grep -c 'symbol=' <<<"$SALIDA")" == 2 ]] && ok "consumidor_inspeccion.py lee los 2 eventos" || ko "consumidor_inspeccion.py: $SALIDA"
"$PY" python/productor_cotizaciones.py --topic "$T_CONSOLA" --symbol SOLUSDT --bootstrap-server "$BOOTSTRAP" >/dev/null
SALIDA="$("$PY" python/consumidor_inspeccion.py --topic "$T_CONSOLA" --group "prueba-${SUFIJO}" \
  --max-messages 1 --bootstrap-server "$BOOTSTRAP" 2>&1 || true)"
grep -q 'symbol=SOLUSDT' <<<"$SALIDA" && ok "el grupo reanuda desde su offset confirmado (solo el evento nuevo)" \
  || ko "reanudación del grupo: $SALIDA"

echo "📦 Eurovisión: misma clave -> misma partición"
kafka kafka-topics.sh --bootstrap-server kafka:29092 --create --topic "$T_VOTOS" --partitions 3 --replication-factor 1 >/dev/null
SALIDA="$("$PY" python/productor_votos.py --topic "$T_VOTOS" --votos 30 --pausa 0 --bootstrap-server "$BOOTSTRAP")"
REPARTO="$(sed -n '/Particiones usadas/,$p' <<<"$SALIDA" | grep -- '->' || true)"
echo "$REPARTO"
if [[ -n "$REPARTO" ]] && ! grep -q ',' <<<"$REPARTO"; then
  ok "cada votante usa una sola partición"
else
  ko "algún votante aparece en varias particiones"
fi
USADAS="$(grep -o '\[[0-9]\]' <<<"$REPARTO" | sort -u | wc -l | tr -d ' ')"
[[ "$USADAS" == 3 ]] && ok "los votantes cubren las 3 particiones" || echo "⚠️  solo se usaron $USADAS particiones (azar: repite la prueba)"

echo ""
if [[ "$FALLOS" -eq 0 ]]; then echo "🚀 Kafka OK"; else echo "⚠️  $FALLOS comprobaciones fallidas"; exit 1; fi
