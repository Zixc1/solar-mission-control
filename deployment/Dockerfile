FROM python:3.12-slim

WORKDIR /app

COPY pyproject.toml LICENSE README.md ./
COPY src ./src
COPY migrations ./migrations
COPY scenarios ./scenarios
COPY schemas ./schemas

RUN pip install --no-cache-dir --upgrade pip && \
    pip install --no-cache-dir ".[plotting,async,service]"

ENV SMC_PROFILE=service \
    SMC_RUNTIME_DIR=/var/lib/smc-runtime \
    SMC_HOST=0.0.0.0 \
    SMC_PORT=8080 \
    JSOC_EMAIL="" \
    PYTHONUNBUFFERED=1

EXPOSE 8080

CMD ["python", "-m", "solar_mission_control", "--no-psp", "--no-lyra", "serve", "--with-worker", "--interval", "300", "--science-interval", "1800"]
