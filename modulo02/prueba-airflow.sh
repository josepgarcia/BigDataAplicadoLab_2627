#!/bin/bash
# Prueba de humo de Airflow (bloque 05): ejecución correcta, fallo transitorio con
# reintento y dato inválido, lanzadas por el scheduler. Tarda ~2 min (retry_delay = 1 min).
set -euo pipefail
cd "$(dirname "${BASH_SOURCE[0]:-.}")"

DC="docker compose"
docker compose version >/dev/null 2>&1 || DC="docker-compose"
readonly DAG="crypto_batch_capture_v1"
readonly SUFIJO="$(date +%Y%m%d%H%M%S)"
FALLOS=0

af() { $DC exec -T airflow airflow "$@" 2>/dev/null; }
ok() { echo "✅ $1"; }
ko() { echo "❌ $1"; FALLOS=$((FALLOS + 1)); }
estado_run() { af dags list-runs "$DAG" -o plain | awk -v r="$1" '$2 == r {print $3}'; }
estado_tarea() { # run tarea
  af tasks states-for-dag-run "$DAG" "$1" -o json \
    | $DC exec -T airflow python -c "import json,sys; print({t['task_id']: t['state'] for t in json.load(sys.stdin)}.get('$2'))"
}

echo "📦 Esperando a que el DAG esté cargado..."
for _ in $(seq 1 30); do af dags list | grep -q "$DAG" && break; sleep 3; done
af dags list | grep -q "$DAG" && ok "DAG $DAG visible" || { ko "el DAG no aparece en airflow dags list"; exit 1; }
PAUSADO="$(af dags list -o plain | awk -v d="$DAG" '$1 == d {print $4}')"
af dags unpause "$DAG" >/dev/null

af dags trigger "$DAG" --run-id "prueba-ok-$SUFIJO" --conf '{"fallo_transitorio": false, "precio_invalido": false}' >/dev/null
af dags trigger "$DAG" --run-id "prueba-transitorio-$SUFIJO" --conf '{"fallo_transitorio": true, "precio_invalido": false}' >/dev/null
af dags trigger "$DAG" --run-id "prueba-invalido-$SUFIJO" --conf '{"fallo_transitorio": false, "precio_invalido": true}' >/dev/null

echo "⏳ Esperando a las tres ejecuciones (el reintento espera 1 minuto)..."
for _ in $(seq 1 40); do
  E="$(estado_run "prueba-transitorio-$SUFIJO")"
  [[ "$E" == success || "$E" == failed ]] && break
  sleep 5
done
[[ "$(estado_run "prueba-ok-$SUFIJO")" == success ]] && ok "ejecución correcta: success" || ko "ejecución correcta: $(estado_run "prueba-ok-$SUFIJO")"
INTENTOS="$($DC exec -T airflow bash -c "ls /opt/airflow/logs/dag_id=$DAG/run_id=prueba-transitorio-$SUFIJO/task_id=capturar_cotizacion/ | wc -l" | tr -d ' ')"
if [[ "$(estado_run "prueba-transitorio-$SUFIJO")" == success && "$INTENTOS" == 2 ]]; then
  ok "fallo transitorio: falla el intento 1 y el reintento termina en success"
else
  ko "fallo transitorio: run=$(estado_run "prueba-transitorio-$SUFIJO"), intentos=$INTENTOS"
fi
V="$(estado_tarea "prueba-invalido-$SUFIJO" validar_contrato)"; R="$(estado_tarea "prueba-invalido-$SUFIJO" registrar_ejecucion)"
[[ "$V" == failed && "$R" == upstream_failed ]] && ok "dato inválido: validar_contrato failed y registrar_ejecucion upstream_failed" \
  || ko "dato inválido: validar=$V registrar=$R"
$DC exec -T airflow bash -c 'ls /opt/airflow/resultados/*.json >/dev/null' && ok "JSON de salida en /opt/airflow/resultados" || ko "no hay JSON de salida"

[[ "$PAUSADO" == True ]] && af dags pause "$DAG" >/dev/null && echo "⏸️  DAG pausado de nuevo (como estaba)"

echo ""
if [[ "$FALLOS" -eq 0 ]]; then echo "🚀 Airflow OK"; else echo "⚠️  $FALLOS comprobaciones fallidas"; exit 1; fi
