FROM debian:bookworm-slim
RUN apt-get update && apt-get install -y --no-install-recommends chrony iproute2 \
    && rm -rf /var/lib/apt/lists/*
COPY start.sh /
CMD ["sh", "/start.sh"]
