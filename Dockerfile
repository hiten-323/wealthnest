FROM python:3.12-slim

RUN apt-get update \
    && apt-get install -y --no-install-recommends postgresql-client \
    && rm -rf /var/lib/apt/lists/*

WORKDIR /app
COPY pyproject.toml README.md ./
COPY src ./src
COPY data ./data
RUN pip install --no-cache-dir .
RUN mkdir -p /app/data /app/artifacts /app/data/backups
EXPOSE 43123
CMD ["setu", "serve", "--host", "0.0.0.0", "--port", "43123", "--schedule"]
