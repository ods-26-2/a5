# Backend do A5 (FastAPI + confluent-kafka).
#
# Usamos Debian slim (glibc) e nao Alpine: o confluent-kafka nao publica wheel
# para musl, e o build compilaria a librdkafka dentro da imagem.
FROM python:3.12-slim-bookworm

ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    PIP_NO_CACHE_DIR=1

WORKDIR /app

COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt

COPY . .

# Banco SQLite no volume nomeado do compose (A5_DATABASE_URL=sqlite:////data/a5.db)
RUN mkdir -p /data
VOLUME ["/data"]

EXPOSE 8000

CMD ["uvicorn", "src.a5.main:app", "--host", "0.0.0.0", "--port", "8000"]
