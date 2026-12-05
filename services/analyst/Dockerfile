FROM python:3.12-slim AS build
WORKDIR /app
COPY services/analyst/requirements.txt ./requirements.txt
RUN pip install --no-cache-dir --prefix=/install -r requirements.txt

FROM python:3.12-slim
RUN groupadd --gid 1000 app && useradd --uid 1000 --gid 1000 -m app
WORKDIR /app
COPY --from=build /install /usr/local
COPY libs/ ./libs/
COPY config/analyst.yaml ./config/analyst.yaml
COPY services/kb/models.py ./services/kb/models.py
COPY services/analyst/ ./services/analyst/
ENV PYTHONPATH=/app
USER app
EXPOSE 8000
CMD ["uvicorn", "services.analyst.app:app", "--host", "0.0.0.0", "--port", "8000"]
