"""Votación de Eurovisión (práctica 2025/26 adaptada): clave = votante ficticio."""

import argparse
import json
import os
import random
import time
from collections import defaultdict

from kafka import KafkaProducer

TOPIC = "votos-eurovision"
# Identificadores ficticios de votante: no son datos personales.
VOTANTES = ["V06", "V17", "V23", "V42", "V58", "V77"]  # con 3 particiones: dos votantes en cada una
CANDIDATOS = ["Alice", "Bob", "Charlie", "Diana"]
ORIGENES = ["App iOS", "App Android", "Web"]


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--votos", type=int, default=20, help="número de votos que se envían")
    parser.add_argument("--pausa", type=float, default=0.5, help="segundos entre votos")
    parser.add_argument("--topic", default=TOPIC)
    parser.add_argument("--bootstrap-server", default=os.environ.get("BDA_KAFKA_BOOTSTRAP", "localhost:9092"))
    args = parser.parse_args()
    if args.votos < 1:
        parser.error("--votos debe ser positivo")

    producer = KafkaProducer(
        bootstrap_servers=args.bootstrap_server,
        key_serializer=lambda clave: clave.encode("utf-8"),
        value_serializer=lambda valor: json.dumps(valor, ensure_ascii=False).encode("utf-8"),
        acks="all",
    )
    particiones = producer.partitions_for(args.topic) or set()
    print(f"📱 App de votación: topic={args.topic}, particiones={len(particiones)}")
    if len(particiones) < 3:
        print("⚠️  El topic no tiene 3 particiones: créalo antes con --partitions 3 (ver README).")

    reparto = defaultdict(set)
    try:
        for id_voto in range(1, args.votos + 1):
            votante = random.choice(VOTANTES)
            voto = {"id_voto": id_voto, "candidato": random.choice(CANDIDATOS), "origen": random.choice(ORIGENES)}
            # La clave (votante) decide la partición: mismo votante -> misma partición.
            metadata = producer.send(args.topic, key=votante, value=voto).get(timeout=10)
            reparto[votante].add(metadata.partition)
            print(f"Enviado key={votante} -> partición={metadata.partition} offset={metadata.offset} {voto}")
            time.sleep(args.pausa)
    except KeyboardInterrupt:
        pass
    finally:
        producer.close(timeout=10)

    print("\n📊 Particiones usadas por cada votante:")
    for votante in sorted(reparto):
        print(f"  {votante} -> {sorted(reparto[votante])}")


if __name__ == "__main__":
    main()
