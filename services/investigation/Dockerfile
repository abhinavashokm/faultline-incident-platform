# Build context: repository root.
FROM python:3.12-slim AS builder

ENV PIP_NO_CACHE_DIR=1

RUN python -m venv /opt/venv
COPY libs/faultline-auth /build/libs/faultline-auth
COPY services/investigation /build/service
RUN /opt/venv/bin/pip install /build/libs/faultline-auth /build/service

FROM python:3.12-slim

ENV PATH="/opt/venv/bin:$PATH" \
    PYTHONUNBUFFERED=1 \
    PYTHONDONTWRITEBYTECODE=1

COPY --from=builder /opt/venv /opt/venv
WORKDIR /app
COPY services/investigation/scripts /app/scripts
COPY services/investigation/seed_data /app/seed_data
RUN addgroup --system appgroup && adduser --system --ingroup appgroup appuser && chown -R appuser:appgroup /app

USER appuser
EXPOSE 8005
CMD ["uvicorn", "app.main:app", "--host", "0.0.0.0", "--port", "8005"]
