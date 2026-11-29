web: python -m app.init_prod && gunicorn app.main:app --workers 1 --worker-class uvicorn_worker.UvicornWorker --bind 0.0.0.0:$PORT
