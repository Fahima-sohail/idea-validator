FROM python:3.12-slim AS build
WORKDIR /app
COPY services/verdict/requirements.txt ./requirements.txt
RUN pip install --no-cache-dir --prefix=/install -r requirements.txt
FROM python:3.12-slim
RUN groupadd --gid 1000 app && useradd --uid 1000 --gid 1000 -m app
WORKDIR /app
COPY --from=build /install /usr/local
COPY libs/ ./libs/
COPY services/ ./services/
COPY config/verdict.yaml ./config/verdict.yaml
ENV VERDICT_CONFIG_PATH=/app/config/verdict.yaml
USER app
EXPOSE 8000
CMD ["uvicorn", "services.verdict.app:app", "--host", "0.0.0.0", "--port", "8000"]
