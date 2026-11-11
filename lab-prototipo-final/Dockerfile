FROM python:3.12-slim

WORKDIR /app
COPY pyproject.toml README.md /app/
COPY app/ /app/app/
COPY tools/ /app/tools/
RUN pip install --no-cache-dir .
ENV BIND_HOST=0.0.0.0 PYTHONDONTWRITEBYTECODE=1 PYTHONUNBUFFERED=1 DB_PATH=/data/lab.sqlite3 TOKEN_TTL_SECONDS=900
EXPOSE 8080
CMD ["python", "-m", "app.main"]
