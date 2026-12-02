"""Persistencia local antes de confirmar; FALLO_COMMIT=antes/despues provoca un fallo."""

import argparse
import json
import os
from pathlib import Path

from kafka import KafkaConsumer
from kafka.structs import OffsetAndMetadata, TopicPartition


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--topic", default="crypto.ticker.v1")
    parser.add_argument("--group", default="archivo-v1")
    parser.add_argument("--output", default="cotizaciones-recibidas.jsonl")
    parser.add_argument("--bootstrap-server", default=os.environ.get("BDA_KAFKA_BOOTSTRAP", "localhost:9092"))
    args = parser.parse_args()
    salida = Path(args.output)
    consumer = KafkaConsumer(
        args.topic,
        bootstrap_servers=args.bootstrap_server,
        group_id=args.group,
        auto_offset_reset="earliest",
        enable_auto_commit=False,
        key_deserializer=lambda clave: clave.decode("utf-8") if clave else None,
        value_deserializer=lambda valor: json.loads(valor.decode("utf-8")),
    )
    try:
        for mensaje in consumer:
            registro = {
                "kafka_key": mensaje.key,
                "kafka_partition": mensaje.partition,
                "kafka_offset": mensaje.offset,
                "event": mensaje.value,
            }
            with salida.open("a", encoding="utf-8") as archivo:
                archivo.write(json.dumps(registro, ensure_ascii=False) + "\n")
                archivo.flush()
                os.fsync(archivo.fileno())
            if os.environ.get("FALLO_COMMIT") == "antes":
                raise RuntimeError("Fallo didáctico después de escribir y antes del commit")
            particion = TopicPartition(mensaje.topic, mensaje.partition)
            consumer.commit({particion: OffsetAndMetadata(offset=mensaje.offset + 1, metadata="")})
            print(f"Confirmado siguiente offset {mensaje.offset + 1} de partición {mensaje.partition}", flush=True)
            if os.environ.get("FALLO_COMMIT") == "despues":
                raise RuntimeError("Fallo didáctico después del commit")
    except KeyboardInterrupt:
        pass
    finally:
        consumer.close()


if __name__ == "__main__":
    main()
