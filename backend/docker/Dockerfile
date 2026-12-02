# syntax=docker/dockerfile:1
# Сборка пакета отдельно от рантайма: в финальный образ попадает только venv.

FROM python:3.12-alpine AS build

WORKDIR /src

RUN python -m venv /opt/venv

ENV PATH=/opt/venv/bin:$PATH

COPY pyproject.toml README.md requirements.txt ./
COPY api ./api
COPY domain ./domain
COPY repository ./repository
COPY pkg ./pkg
COPY alembic.ini ./
COPY migrations ./migrations

RUN pip install --no-cache-dir .

# Финальный образ — минимальный Python на Alpine. Процесс не root.
FROM python:3.12-alpine

ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    PATH=/opt/venv/bin:$PATH

WORKDIR /app

COPY --from=build /opt/venv /opt/venv
COPY --from=build /src/alembic.ini /app/alembic.ini
COPY --from=build /src/migrations /app/migrations

RUN adduser -D -u 1000 appuser \
    && mkdir -p /app/data \
    && chown -R appuser:appuser /app

USER appuser

VOLUME ["/app/data"]
EXPOSE 8000

HEALTHCHECK --interval=30s --timeout=3s --start-period=10s --retries=3 \
    CMD python -c "import urllib.request; urllib.request.urlopen('http://127.0.0.1:8000/health')"

CMD ["uvicorn", "api.app:create_app", "--factory", "--host", "0.0.0.0", "--port", "8000"]
