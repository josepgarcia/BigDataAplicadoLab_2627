"""Muestra offline y adaptación explícita; HTTP es una plantilla de proveedor."""

from datetime import UTC, datetime
from decimal import Decimal, InvalidOperation
from email.utils import parsedate_to_datetime
import json
import logging
import time

import requests


MUESTRAS = {
    "BTCUSDT": {"price": "68421.73", "event_time": "2026-03-09T13:00:00.123Z"},
    "ETHUSDT": {"price": "3120.42", "event_time": "2026-03-09T13:00:00.123Z"},
    "SOLUSDT": {"price": "151.09", "event_time": "2026-03-09T13:00:00.123Z"},
}


def ahora_utc() -> str:
    return datetime.now(UTC).isoformat(timespec="milliseconds").replace("+00:00", "Z")


def adaptar_cotizacion(datos: dict, symbol: str, source: str) -> dict:
    if symbol not in MUESTRAS:
        raise ValueError("Par no preparado para este ejemplo")
    if not isinstance(source, str) or not source:
        raise ValueError("source debe ser texto no vacío")
    if not isinstance(datos, dict):
        raise ValueError("La respuesta debe ser un objeto JSON")
    try:
        if not isinstance(datos["price"], str):
            raise ValueError("price debe ser texto decimal")
        precio = Decimal(datos["price"])
        if not precio.is_finite() or precio <= 0:
            raise ValueError("price debe ser finito y positivo")
        if not isinstance(datos["event_time"], str):
            raise ValueError("event_time debe ser texto ISO 8601")
        fecha = datetime.fromisoformat(datos["event_time"].replace("Z", "+00:00"))
        if fecha.tzinfo is None or fecha.utcoffset().total_seconds() != 0:
            raise ValueError("event_time debe estar en UTC explícito")
    except (KeyError, TypeError, InvalidOperation) as error:
        raise ValueError("Respuesta incompatible con el contrato preparado") from error
    instante = fecha.isoformat(timespec="milliseconds").replace("+00:00", "Z")
    return {
        "schema_version": "crypto.ticker.v1",
        "event_id": f"{source}:{symbol}:{instante}",
        "symbol": symbol,
        "price": str(precio),
        "quote_currency": "USDT",
        "event_time": instante,
        "ingested_at": ahora_utc(),
        "source": source,
    }


def obtener_muestra(symbol: str = "BTCUSDT") -> dict:
    """Devuelve siempre el mismo evento simulado del par; no consulta el mercado."""
    if symbol not in MUESTRAS:
        raise ValueError("Par no preparado para este ejemplo")
    return adaptar_cotizacion(MUESTRAS[symbol], symbol, "controlled-sample")


def segundos_retry_after(cabecera: str | None) -> float:
    if cabecera is None:
        return 5
    try:
        return max(0, float(int(cabecera)))
    except ValueError:
        try:
            fecha = parsedate_to_datetime(cabecera)
            return max(0, (fecha - datetime.now(UTC)).total_seconds())
        except (ValueError, TypeError, OverflowError) as error:
            raise ValueError("Retry-After inválido; revisar antes de volver a consultar") from error


def obtener_cotizacion(url: str, symbol: str) -> dict:
    """Plantilla: exige URL validada y respuesta adaptada al esquema preparado."""
    if not url.startswith("https://"):
        raise ValueError("Se requiere una URL HTTPS previamente validada")
    for intento in range(1, 4):
        try:
            respuesta = requests.get(url, params={"symbol": symbol}, timeout=10)
            if respuesta.status_code == 429:
                espera = segundos_retry_after(respuesta.headers.get("Retry-After"))
                if intento == 3:
                    raise RuntimeError("Agotados tres intentos: límite HTTP 429")
                if espera > 60:
                    raise RuntimeError("Retry-After supera el presupuesto; aplazar la captura")
                logging.warning("Límite de peticiones; se espera %s s", espera)
                time.sleep(espera)
                continue
            if 400 <= respuesta.status_code < 500:
                respuesta.raise_for_status()
            if respuesta.status_code >= 500:
                raise requests.ConnectionError(f"Servicio no disponible: {respuesta.status_code}")
            respuesta.raise_for_status()
        except (requests.Timeout, requests.ConnectionError) as error:
            logging.warning("Intento %s de 3 fallido: %s", intento, error)
            if intento == 3:
                raise
            time.sleep(2 ** (intento - 1))
            continue
        return adaptar_cotizacion(respuesta.json(), symbol, "api-rest")
    raise RuntimeError("Captura agotada sin resultado")


if __name__ == "__main__":
    logging.basicConfig(level=logging.INFO)
    print(json.dumps(obtener_muestra(), ensure_ascii=False))
