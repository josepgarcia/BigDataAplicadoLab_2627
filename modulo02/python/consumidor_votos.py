"""Centro de escrutinio (práctica 2025/26 adaptada): consumidor de un grupo."""

import argparse
import json
import os
import signal

from kafka import ConsumerRebalanceListener, KafkaConsumer

TOPIC = "votos-eurovision"


class MostrarAsignacion(ConsumerRebalanceListener):
    """Imprime las particiones que Kafka asigna a esta instancia tras cada reparto."""

    def __init__(self, client_id: str):
        self.client_id = client_id

    def on_partitions_revoked(self, revoked):
        pass

    def on_partitions_assigned(self, assigned):
        particiones = sorted(tp.partition for tp in assigned)
        if particiones:
            print(f"📌 {self.client_id}: particiones asignadas {particiones}", flush=True)
        else:
            print(f"📌 {self.client_id}: sin particiones asignadas en este reparto", flush=True)


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--topic", default=TOPIC)
    parser.add_argument("--group", default="grupo-escrutinio")
    parser.add_argument("--client-id", default="escrutinio")
    parser.add_argument("--bootstrap-server", default=os.environ.get("BDA_KAFKA_BOOTSTRAP", "localhost:9092"))
    args = parser.parse_args()
    # kill/cierre de la terminal se trata igual que Ctrl-C: el consumidor sale del grupo limpiamente.
    signal.signal(signal.SIGTERM, signal.default_int_handler)

    consumer = KafkaConsumer(
        bootstrap_servers=args.bootstrap_server,
        group_id=args.group,
        client_id=args.client_id,
        auto_offset_reset="earliest",
        value_deserializer=lambda m: json.loads(m.decode("utf-8")),
        key_deserializer=lambda k: k.decode("utf-8") if k else None,
    )
    consumer.subscribe([args.topic], listener=MostrarAsignacion(args.client_id))
    print(f"📊 {args.client_id} (grupo {args.group}) esperando votos... Ctrl-C para salir", flush=True)
    try:
        for mensaje in consumer:
            voto = mensaje.value
            print(f"{args.client_id}: voto #{voto['id_voto']} [partición {mensaje.partition}, offset {mensaje.offset}] "
                  f"key={mensaje.key} -> {voto['candidato']}", flush=True)
    except KeyboardInterrupt:
        pass
    finally:
        consumer.close()


if __name__ == "__main__":
    main()
