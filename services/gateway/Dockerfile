FROM python:3.12-slim AS build
WORKDIR /app
COPY services/gateway/requirements.txt ./requirements.txt
RUN pip install --no-cache-dir --prefix=/install -r requirements.txt
FROM python:3.12-slim
RUN groupadd --gid 1000 app && useradd --uid 1000 --gid 1000 -m app && mkdir -p /app/data && chown -R app:app /app/data
WORKDIR /app
COPY --from=build /install /usr/local
COPY libs/ ./libs/
COPY services/ ./services/
USER app
EXPOSE 8000
CMD ["uvicorn", "services.gateway.app:app", "--host", "0.0.0.0", "--port", "8000"]
