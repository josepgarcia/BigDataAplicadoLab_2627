"""Inspección; --max-messages 0 mantiene el consumidor para probar grupos."""

import argparse
import json
import os

from kafka import KafkaConsumer


def leer_valor(valor: bytes):
    """JSON si se puede; si no (mensaje escrito a mano), el texto tal cual."""
    texto = valor.decode("utf-8", errors="replace")
    try:
        return json.loads(texto)
    except json.JSONDecodeError:
        return texto


def describir(valor) -> str:
    if isinstance(valor, dict) and "symbol" in valor and "price" in valor:
        return f"symbol={valor['symbol']} price={valor['price']}"
    return f"valor no reconocido={valor!r}"  # un mensaje manual no detiene la inspección


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--topic", default="crypto.ticker.v1")
    parser.add_argument("--group", default="inspeccion-v1")
    parser.add_argument("--client-id", default="inspeccion-demo")
    parser.add_argument("--max-messages", type=int, default=5)
    parser.add_argument("--bootstrap-server", default=os.environ.get("BDA_KAFKA_BOOTSTRAP", "localhost:9092"))
    args = parser.parse_args()
    if args.max_messages < 0:
        parser.error("--max-messages no puede ser negativo")
    consumer = KafkaConsumer(
        args.topic,
        bootstrap_servers=args.bootstrap_server,
        group_id=args.group,
        client_id=args.client_id,
        auto_offset_reset="earliest",
        enable_auto_commit=True,
        key_deserializer=lambda clave: clave.decode("utf-8") if clave else None,
        value_deserializer=leer_valor,
    )
    try:
        for numero, mensaje in enumerate(consumer, start=1):
            print(f"cliente={args.client_id} partición={mensaje.partition} offset={mensaje.offset} key={mensaje.key} "
                  f"{describir(mensaje.value)}")
            if args.max_messages and numero >= args.max_messages:
                break
    except KeyboardInterrupt:
        pass
    finally:
        consumer.close()


if __name__ == "__main__":
    main()
