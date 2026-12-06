FROM python:3.12-slim AS build
WORKDIR /app
COPY services/kb/requirements.txt ./requirements.txt
RUN pip install --no-cache-dir --prefix=/install -r requirements.txt

FROM python:3.12-slim
RUN groupadd --gid 1000 app && useradd --uid 1000 --gid 1000 -m app
WORKDIR /app
RUN mkdir -p /app/data/vector_store && chown -R app:app /app/data
COPY --from=build /install /usr/local
COPY libs/ ./libs/
COPY services/kb/ ./services/kb/
COPY jobs/ ./jobs/
ENV PYTHONPATH=/app
USER app
EXPOSE 8000
CMD ["uvicorn", "services.kb.app:app", "--host", "0.0.0.0", "--port", "8000"]
