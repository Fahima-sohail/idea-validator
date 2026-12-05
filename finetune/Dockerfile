FROM python:3.12-slim AS build
WORKDIR /app
COPY finetune/requirements.txt ./requirements.txt
RUN pip install --no-cache-dir --prefix=/install -r requirements.txt

FROM python:3.12-slim
RUN useradd --create-home app
WORKDIR /app
COPY --from=build /install /usr/local
COPY libs/ ./libs/
COPY services/profile/ ./services/profile/
RUN mkdir -p /app/services/kb
COPY services/kb/models.py ./services/kb/models.py
ENV PYTHONPATH=/app
USER app
