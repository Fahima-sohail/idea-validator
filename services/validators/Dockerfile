FROM python:3.12-slim AS build
WORKDIR /app
COPY services/validators/requirements.txt ./requirements.txt
RUN pip install --no-cache-dir --prefix=/install -r requirements.txt
FROM python:3.12-slim
RUN groupadd --gid 1000 app && useradd --uid 1000 --gid 1000 -m app
WORKDIR /app
COPY --from=build /install /usr/local
COPY libs/ ./libs/
COPY services/ ./services/
COPY rubrics/ ./rubrics/
ENV RUBRICS_DIR=/app/rubrics
USER app
EXPOSE 8000
CMD ["uvicorn", "services.validators.app:app", "--host", "0.0.0.0", "--port", "8000"]
