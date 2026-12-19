FROM python:3.12-slim-bookworm
RUN apt-get update && apt-get install -y --no-install-recommends mosquitto openssl \
    && ln -s "$(find /usr/lib -name mosquitto_dynamic_security.so -print -quit)" /opt/dynsec.so \
    && rm -rf /var/lib/apt/lists/*
COPY broker /broker
COPY collector/topology.py /collector/
COPY certs/make_certs.sh /certs/
CMD ["sh", "/broker/start.sh"]
