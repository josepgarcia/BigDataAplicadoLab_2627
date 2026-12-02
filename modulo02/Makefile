.PHONY: help build up up-connect up-airflow down clean status logs shell-kafka topics groups \
	venv airflow-password test test-kafka test-connect test-airflow

# Autodetección de Docker Compose (V2 "docker compose" o V1 "docker-compose")
DOCKER_COMPOSE := $(shell \
	if docker compose version >/dev/null 2>&1; then echo "docker compose"; \
	elif command -v docker-compose >/dev/null 2>&1; then echo "docker-compose"; \
	else echo "docker compose"; fi)

# Git Bash (Windows) convierte rutas como /opt/kafka/bin en C:/Program Files/Git/opt/...
# al pasarlas a docker; esto lo desactiva. Sin efecto en Linux, macOS ni WSL.
export MSYS_NO_PATHCONV := 1

# Connect escribe en ./connect-data con el UID del anfitrión (salvo que .env diga otra cosa).
export BDA_LAB_UID ?= $(shell id -u 2>/dev/null || echo 1000)

DC := $(DOCKER_COMPOSE)
TODOS := --profile connect --profile airflow
KAFKA_BIN := $(DC) exec kafka /opt/kafka/bin
PY := python/.venv/bin/python

help: ## Mostrar esta ayuda
	@echo "Módulo 02 - Ingesta: Kafka 4.3.1 (KRaft) · Kafka Connect · Airflow 3.3.0"
	@echo ""
	@grep -E '^[a-zA-Z_-]+:.*?## .*$$' $(MAKEFILE_LIST) | awk 'BEGIN {FS = ":.*?## "}; {printf "  \033[36m%-17s\033[0m %s\n", $$1, $$2}'
	@echo ""
	@echo "Sin make: docker compose up -d kafka | connect | airflow (ver README)."

build: ## Construir la imagen de Connect (bda-m02-connect:4.3.1)
	$(DC) build connect

up: ## Bloques 02-03: levantar solo Kafka y esperar a que esté sano
	@echo "🚀 Levantando Kafka (KRaft, 1 broker)..."
	$(DC) up -d --wait kafka
	@echo "✅ Kafka listo: localhost:9092 desde el anfitrión, kafka:29092 entre contenedores"

up-connect: ## Bloque 04: levantar Kafka Connect (y Kafka si no está)
	@echo "🚀 Levantando Kafka Connect..."
	$(DC) up -d --wait connect
	@echo "✅ Connect listo: http://localhost:8083/connector-plugins"

up-airflow: ## Bloque 05: levantar Airflow (independiente de Kafka)
	@echo "🚀 Levantando Airflow standalone..."
	$(DC) up -d --wait airflow
	@echo "✅ Airflow listo: http://localhost:8081 (usuario y contraseña: make airflow-password)"

down: ## Parar y eliminar contenedores (los volúmenes se conservan)
	@echo "⏹️  Parando el módulo (eventos, offsets e historial de Airflow se conservan)..."
	$(DC) $(TODOS) down

clean: ## Parar y BORRAR volúmenes: se pierden eventos, offsets, conectores e historial de Airflow
	@echo "⚠️  Se eliminan los volúmenes de Kafka y Airflow."
	$(DC) $(TODOS) down -v
	@echo "✅ Limpieza completada (los ficheros de connect-data/ no se tocan)"

status: ## Ver estado de los contenedores
	@$(DC) $(TODOS) ps -a

logs: ## Últimas líneas de los registros de todos los servicios
	@$(DC) $(TODOS) logs --tail 30

shell-kafka: ## Shell dentro del broker (comandos en /opt/kafka/bin)
	$(DC) exec kafka bash

topics: ## Listar los topics
	@$(KAFKA_BIN)/kafka-topics.sh --bootstrap-server kafka:29092 --list

groups: ## Estado de todos los grupos de consumidores (offsets y lag)
	@$(KAFKA_BIN)/kafka-consumer-groups.sh --bootstrap-server kafka:29092 --describe --all-groups

venv: ## Crear python/.venv con kafka-python para los clientes del anfitrión
	@command -v python3 >/dev/null || { echo "⚠️  Falta python3 en el anfitrión"; exit 1; }
	@test -d python/.venv || python3 -m venv python/.venv
	@$(PY) -m pip install -q -r python/requirements.txt
	@$(PY) -c "from kafka import KafkaProducer, KafkaConsumer; print('✅ Cliente Kafka disponible')"

airflow-password: ## Mostrar usuario y contraseña generados de Airflow (no los publiques)
	@$(DC) exec airflow cat /opt/airflow/simple_auth_manager_passwords.json.generated; echo

test: test-kafka test-connect test-airflow ## Prueba de humo completa (Kafka + Connect + Airflow)

test-kafka: up venv ## Prueba de Kafka: consola, clientes Python del anfitrión, claves y grupos
	@bash -c "$$(tr -d '\r' < prueba-kafka.sh)" # sin \r por si el repo se clonó con CRLF

test-connect: up-connect ## Prueba de Connect: fichero → Kafka → fichero y DLQ
	@bash -c "$$(tr -d '\r' < prueba-connect.sh)" # sin \r por si el repo se clonó con CRLF

test-airflow: up-airflow ## Prueba de Airflow: DAG correcto, reintento y dato inválido
	@bash -c "$$(tr -d '\r' < prueba-airflow.sh)" # sin \r por si el repo se clonó con CRLF
