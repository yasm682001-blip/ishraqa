FROM python:3.12-slim

ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1

WORKDIR /app

COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt

COPY . .

EXPOSE 8000

CMD ["sh", "-c", "python -m app.init_prod && gunicorn app.main:app --workers 1 --worker-class uvicorn_worker.UvicornWorker --bind 0.0.0.0:${PORT:-8000}"]
