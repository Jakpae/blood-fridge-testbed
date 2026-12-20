FROM python:3.12-slim

WORKDIR /app
COPY requirements.txt /app/dashboard/requirements.txt
RUN pip install --no-cache-dir -r /app/dashboard/requirements.txt

COPY __init__.py __main__.py config.py exporter.py notifier.py /app/dashboard/

EXPOSE 9108
CMD ["python", "-m", "dashboard", "serve"]
