FROM python:3.12-slim AS build
WORKDIR /app
COPY services/scouts/requirements.txt ./requirements.txt
RUN pip install --no-cache-dir --prefix=/install -r requirements.txt
FROM python:3.12-slim
RUN groupadd --gid 1000 app && useradd --uid 1000 --gid 1000 -m app
WORKDIR /app
COPY --from=build /install /usr/local
COPY config/scouts.yaml ./config/scouts.yaml
COPY services/scouts/ ./services/scouts/
COPY scouts/ ./scouts/
ENV SCOUTS_CONFIG_PATH=/app/config/scouts.yaml SCOUTS_RAW_DIR=/app/data/raw M5_BASE_URL=http://tools:8000
USER app
EXPOSE 8000
CMD ["uvicorn", "services.scouts.app:app", "--host", "0.0.0.0", "--port", "8000"]
