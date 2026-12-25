# syntax=docker/dockerfile:1.10
FROM node:22-bookworm-slim AS frontend
WORKDIR /build
COPY package*.json ./
RUN npm ci --no-audit --no-fund
COPY ui.jsx CsvPreview.jsx style.css ./
COPY static/index.html static/
RUN npm run build

FROM python:3.11-slim-bookworm AS csv-worker
ARG TORCH_BUILD=cu132
ENV PYTHONUNBUFFERED=1 HF_HOME=/models/huggingface RADAR_MODELS=/models
WORKDIR /app
COPY requirements.txt .
RUN pip install --no-cache-dir --no-deps --index-url https://download.pytorch.org/whl/${TORCH_BUILD} torch==2.15.0 \
    && pip install --no-cache-dir -r requirements.txt && pip check
RUN useradd --create-home --uid 10001 radar && mkdir /models && chown radar:radar /models
COPY bert/ ./bert/
COPY nli/ ./nli/
COPY engine.py csv_worker.py prepare_models.py ./
USER radar
RUN python prepare_models.py 1 2 3 4
ENV HF_HUB_OFFLINE=1
CMD ["python","csv_worker.py"]

FROM python:3.11-slim-bookworm AS web
ENV PYTHONUNBUFFERED=1 PYTHONDONTWRITEBYTECODE=1 RADAR_HOST=0.0.0.0 \
    RADAR_DATA=/data HF_HOME=/models/huggingface RADAR_MODELS=/models
WORKDIR /app
COPY requirements-web.txt .
RUN pip install --no-cache-dir -r requirements-web.txt
RUN useradd --create-home --uid 10001 radar && mkdir /data /models && chown radar:radar /data /models
COPY --from=frontend /build/static ./static
COPY bert/ ./bert/
COPY nli/ ./nli/
COPY remote_inference.py inference_history.py app.py jobs.py engine.py prepare_models.py ./
USER radar
EXPOSE 8765
HEALTHCHECK --interval=30s --timeout=5s --start-period=10s CMD python -c "import urllib.request; urllib.request.urlopen('http://127.0.0.1:8765/api/session',timeout=3)"
CMD ["python","app.py"]
