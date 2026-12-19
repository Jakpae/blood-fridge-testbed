FROM python:3.12-slim-bookworm
WORKDIR /app
COPY collector/requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt
COPY collector collector
CMD ["python", "-m", "collector.main"]
