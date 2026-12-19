ARG TRAVEL_DOCKERHUB_PREFIX=docker.io/
FROM ${TRAVEL_DOCKERHUB_PREFIX}library/maven:3.9-eclipse-temurin-21-noble AS build

WORKDIR /build
COPY pom.xml ./
RUN mvn -B -ntp dependency:go-offline
COPY src ./src
RUN mvn -B -ntp package

FROM ${TRAVEL_DOCKERHUB_PREFIX}library/eclipse-temurin:21-jre-noble

RUN apt-get update \
    && apt-get install -y --no-install-recommends curl fonts-wqy-zenhei \
    && rm -rf /var/lib/apt/lists/* \
    && groupadd --gid 10001 app \
    && useradd --uid 10001 --gid app --home-dir /app --no-create-home --shell /usr/sbin/nologin app \
    && install -d -m 0750 -o app -g app /app/data

WORKDIR /app
COPY --from=build /build/target/travel-api-*.jar ./app.jar

ENV SERVER_ADDRESS=0.0.0.0
USER app:app
EXPOSE 8080

HEALTHCHECK --interval=10s --timeout=4s --start-period=20s --retries=5 \
    CMD curl --fail --silent --show-error --max-time 3 "http://127.0.0.1:${SERVER_PORT:-8080}/api/health" || exit 1

ENTRYPOINT ["java", "-jar", "/app/app.jar"]
