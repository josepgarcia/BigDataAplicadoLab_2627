"""Publica la muestra adaptada del bloque 01, sin un segundo contrato literal."""

import argparse
import json
import os

from kafka import KafkaProducer

from fuente_controlada import obtener_muestra


TOPIC = "crypto.ticker.v1"


def serializar_json(valor: dict) -> bytes:
    return json.dumps(valor, ensure_ascii=False).encode("utf-8")


def crear_productor(bootstrap_servers: str | None = None) -> KafkaProducer:
    return KafkaProducer(
        bootstrap_servers=bootstrap_servers or os.environ.get("BDA_KAFKA_BOOTSTRAP", "localhost:9092"),
        key_serializer=lambda clave: clave.encode("utf-8"),
        value_serializer=serializar_json,
        acks="all",
        retries=3,
        max_in_flight_requests_per_connection=1,
        enable_idempotence=False,
    )


def publicar_evento(producer: KafkaProducer, evento: dict, topic: str = TOPIC):
    """Recibe el contrato ya adaptado y espera la confirmación de este envío."""
    return producer.send(topic, key=evento["symbol"], value=evento).get(timeout=10)


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--symbol", choices=["BTCUSDT", "ETHUSDT", "SOLUSDT"], default="BTCUSDT")
    parser.add_argument("--cantidad", type=int, default=1)
    parser.add_argument("--topic", default=TOPIC)
    parser.add_argument("--bootstrap-server", default=None)
    args = parser.parse_args()
    if args.cantidad < 1:
        parser.error("--cantidad debe ser positiva")
    evento = obtener_muestra(args.symbol)
    producer = crear_productor(args.bootstrap_server)
    try:
        for _ in range(args.cantidad):
            metadata = publicar_evento(producer, evento, args.topic)
            print(f"Publicado en topic={metadata.topic}, partición={metadata.partition}, offset={metadata.offset}")
    finally:
        producer.close(timeout=10)


if __name__ == "__main__":
    main()
