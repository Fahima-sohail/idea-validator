FROM python:3.12-slim AS build
WORKDIR /app
COPY services/profile/requirements.txt ./requirements.txt
RUN pip install --no-cache-dir --prefix=/install -r requirements.txt

FROM python:3.12-slim
RUN groupadd --gid 1000 app && useradd --uid 1000 --gid 1000 -m app
WORKDIR /app
COPY --from=build /install /usr/local
COPY libs/ ./libs/
COPY services/profile/ ./services/profile/
COPY services/kb/models.py ./services/kb/models.py
ENV PYTHONPATH=/app M2_CACHE_TTL_SECONDS=3600
USER app
EXPOSE 8000
CMD ["sh", "-c", "alembic -c /app/services/profile/alembic.ini upgrade head && uvicorn services.profile.app:app --host 0.0.0.0 --port 8000"]
