FROM debian:trixie-slim
RUN apt-get update \
    && apt-get install -y --no-install-recommends g++ make libcurl4-openssl-dev ca-certificates \
    && rm -rf /var/lib/apt/lists/*
WORKDIR /src
COPY Makefile ./
COPY src ./src
RUN make

#El robot corre sin privilegios y escribe su log en /var/log/robot (tmpfs privado, modo 0700).
RUN groupadd --gid 10002 robot \
    && useradd --uid 10002 --gid 10002 --no-create-home --shell /usr/sbin/nologin robot \
    && chown -R 10002:10002 /src

USER 10002:10002
CMD ["/src/robot"]
