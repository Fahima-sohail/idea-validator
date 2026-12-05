FROM python:3.12-slim AS build
WORKDIR /app
COPY services/tools/requirements.txt ./requirements.txt
RUN pip install --no-cache-dir --prefix=/install -r requirements.txt
FROM python:3.12-slim
RUN groupadd --gid 1000 app && useradd --uid 1000 --gid 1000 -m app
WORKDIR /app
COPY --from=build /install /usr/local
COPY libs/ ./libs/
COPY services/ ./services/
COPY config/tools.yaml ./config/tools.yaml
RUN mkdir -p /app/cache && chown app:app /app/cache
ENV TOOL_CONFIG_PATH=/app/config/tools.yaml TOOL_CACHE_DIR=/app/cache
USER app
EXPOSE 8000
CMD ["uvicorn", "services.tools.app:app", "--host", "0.0.0.0", "--port", "8000"]
