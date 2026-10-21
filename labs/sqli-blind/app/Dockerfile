# App Flask vulnerable, compartida por las dos etapas del laboratorio.
# El filtro se activa con FILTER_ENABLED (lo fija cada docker-compose.yml).
FROM python:3.12-slim

WORKDIR /app
COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt
COPY app.py .

EXPOSE 5000
CMD ["python", "app.py"]
