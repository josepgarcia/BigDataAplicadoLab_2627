# Worker de Kafka Connect: imagen oficial de Kafka + plugin oficial connect-file
# (FileStreamSource/FileStreamSink) de la misma versión, verificado con su SHA-512.
FROM curlimages/curl:8.17.0 AS connect_file

ARG KAFKA_VERSION=4.3.1

RUN curl --fail --location --silent --show-error \
    "https://repo.maven.apache.org/maven2/org/apache/kafka/connect-file/${KAFKA_VERSION}/connect-file-${KAFKA_VERSION}.jar" \
    --output /tmp/connect-file.jar \
    && curl --fail --location --silent --show-error \
    "https://repo.maven.apache.org/maven2/org/apache/kafka/connect-file/${KAFKA_VERSION}/connect-file-${KAFKA_VERSION}.jar.sha512" \
    --output /tmp/connect-file.sha512 \
    && cd /tmp \
    && printf '%s  connect-file.jar\n' "$(tr -d '\r\n' < connect-file.sha512)" | sha512sum -c -

FROM apache/kafka:4.3.1

USER root

RUN mkdir -p /opt/kafka/plugins/connect-file

COPY --from=connect_file /tmp/connect-file.jar /opt/kafka/plugins/connect-file/connect-file-4.3.1.jar
COPY connect-distributed.properties /opt/kafka/config/connect-distributed.properties

# Repo clonado en Windows (CRLF): se normaliza la configuración copiada.
RUN sed -i 's/\r$//' /opt/kafka/config/connect-distributed.properties \
    && chown -R appuser:appuser /opt/kafka/plugins

USER appuser
