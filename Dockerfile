FROM python:3.12-slim
# zonas horarias para la hora de los avisos (TZ en el .env)
RUN apt-get update && apt-get install -y --no-install-recommends tzdata && rm -rf /var/lib/apt/lists/*
WORKDIR /app
COPY vigia ./vigia
CMD ["python", "-u", "-m", "vigia.main"]
