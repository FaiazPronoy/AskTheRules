FROM node:22-slim AS web
WORKDIR /web
COPY web/package.json web/package-lock.json ./
RUN npm ci
COPY web/ ./
RUN npm run build

FROM python:3.12-slim
ENV PYTHONUNBUFFERED=1 PYTHONUTF8=1 ATR_DATA_DIR=/data HF_HOME=/data/hf
WORKDIR /app
COPY pyproject.toml README.md ./
COPY asktherules/ asktherules/
RUN pip install --no-cache-dir ".[local-models,redis]"
COPY corpus/ corpus/
COPY bench/ bench/
COPY evidence/ evidence/
COPY --from=web /web/dist web/dist
RUN useradd --create-home asktherules && mkdir -p /data && chown asktherules /data
USER asktherules
EXPOSE 8766
CMD ["asktherules", "serve", "--host", "0.0.0.0", "--port", "8766"]
