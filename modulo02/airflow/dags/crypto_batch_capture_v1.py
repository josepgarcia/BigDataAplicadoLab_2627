from datetime import datetime as fecha, timezone, timedelta
from decimal import Decimal, InvalidOperation
import hashlib
import json
import logging
from pathlib import Path

from airflow.sdk import dag, task, get_current_context
from pendulum import datetime


@dag(
    dag_id="crypto_batch_capture_v1",
    description="Captura batch controlada de una cotización para M02",
    schedule="0 * * * *",
    start_date=datetime(2026, 1, 1, tz="UTC"),
    catchup=False,
    max_active_runs=1,
    params={"fallo_transitorio": False, "precio_invalido": False},
    tags=["bda", "crypto", "batch"],
)
def crypto_batch_capture_v1():
    @task(retries=2, retry_delay=timedelta(minutes=1))
    def capturar_cotizacion() -> dict:
        contexto = get_current_context()
        if contexto["params"]["fallo_transitorio"] and contexto["ti"].try_number == 1:
            raise ConnectionError("Fallo transitorio simulado en el primer intento")
        return {
            "schema_version": "crypto.ticker.v1",
            "event_id": "batch-demo:BTCUSDT:2026-03-09T13:00:00Z",
            "symbol": "BTCUSDT",
            "price": "-1" if contexto["params"]["precio_invalido"] else "68421.73",
            "quote_currency": "USDT",
            "event_time": "2026-03-09T13:00:00Z",
            "ingested_at": fecha.now(timezone.utc).isoformat().replace("+00:00", "Z"),
            "source": "airflow-controlled-sample",
        }

    @task(retries=0)
    def validar_contrato(evento: dict) -> dict:
        obligatorios = {
            "schema_version", "event_id", "symbol", "price",
            "quote_currency", "event_time", "ingested_at", "source",
        }
        faltan = obligatorios.difference(evento)
        if faltan:
            raise ValueError(f"Faltan campos: {sorted(faltan)}")
        if any(not isinstance(evento[campo], str) or not evento[campo] for campo in obligatorios):
            raise ValueError("Los campos obligatorios deben ser textos no vacíos")
        if evento["schema_version"] != "crypto.ticker.v1":
            raise ValueError("Versión de contrato no admitida")
        if evento["symbol"] != "BTCUSDT" or evento["quote_currency"] != "USDT":
            raise ValueError("La muestra controlada solo contiene BTC cotizado en USDT")
        for campo in ("event_time", "ingested_at"):
            instante = fecha.fromisoformat(evento[campo].replace("Z", "+00:00"))
            if instante.tzinfo is None or instante.utcoffset() != timedelta(0):
                raise ValueError(f"{campo} debe estar en UTC explícita")
        try:
            precio = Decimal(evento["price"])
            if not precio.is_finite() or precio <= 0:
                raise ValueError("El precio debe ser finito y positivo")
        except InvalidOperation as error:
            raise ValueError("El precio no es decimal") from error
        return evento

    @task
    def registrar_ejecucion(evento: dict) -> None:
        destino = Path("/opt/airflow/resultados")
        destino.mkdir(parents=True, exist_ok=True)
        nombre = hashlib.sha256(evento["event_id"].encode("utf-8")).hexdigest()
        salida = destino / f"{nombre}.json"
        temporal = salida.with_suffix(".tmp")
        temporal.write_text(json.dumps(evento, ensure_ascii=False) + "\n", encoding="utf-8")
        temporal.replace(salida)
        logging.info("Captura completada: %s; resultado=%s", evento["event_id"], salida)

    registrar_ejecucion(validar_contrato(capturar_cotizacion()))


crypto_batch_capture_v1()
