# All builds and runtime dependencies live in images, not host virtualenvs.
FROM python:3.12.16-slim-bookworm AS core
ENV PYTHONDONTWRITEBYTECODE=1 PYTHONUNBUFFERED=1 PIP_DISABLE_PIP_VERSION_CHECK=1
WORKDIR /studio

FROM scratch AS source
WORKDIR /studio
COPY *.py ./
COPY templates ./templates
COPY tests ./tests
COPY docs ./docs
COPY mkdocs.yml ./

FROM core AS tools
COPY requirements-docs.txt requirements-api.txt ./
RUN python -m pip install --no-cache-dir -r requirements-docs.txt -r requirements-api.txt
COPY --from=source /studio ./

FROM node:24.21.0-bookworm-slim AS web-build
ENV DEBIAN_FRONTEND=noninteractive PUPPETEER_SKIP_DOWNLOAD=1 HYPERFRAMES_NO_TELEMETRY=1
RUN apt-get update && apt-get install -y --no-install-recommends git python3 make g++ ca-certificates \
    && rm -rf /var/lib/apt/lists/*
RUN npm install --prefix /opt/bun --no-audit --no-fund bun@1.4.4
ENV PATH=/opt/bun/node_modules/.bin:$PATH
WORKDIR /studio
COPY package.json package-lock.json ./
RUN npm ci --no-audit --no-fund
COPY third_party/lemo-opuscar ./third_party/lemo-opuscar
RUN cd third_party/lemo-opuscar && npm ci --no-audit --no-fund
COPY third_party/hyperframes ./third_party/hyperframes
RUN cd third_party/hyperframes && bun install --frozen-lockfile && bun run build

FROM core AS renderer
ENV DEBIAN_FRONTEND=noninteractive STUDIO_TOOLS_PYTHON=/usr/local/bin/python \
    HYPERFRAMES_BROWSER_PATH=/usr/bin/chromium PLAYWRIGHT_CHROME=/usr/bin/chromium
RUN apt-get update && apt-get install -y --no-install-recommends \
        chromium ffmpeg fonts-dejavu-core procps util-linux libsndfile1 \
    && rm -rf /var/lib/apt/lists/*
COPY requirements-verify.txt ./
RUN python -m pip install --no-cache-dir -r requirements-verify.txt
COPY --from=web-build /usr/local/bin/node /usr/local/bin/node
COPY --from=web-build /studio/node_modules ./node_modules
COPY --from=web-build /studio/third_party ./third_party
COPY --from=source /studio ./

FROM pytorch/pytorch:2.8.0-cuda12.8-cudnn9-runtime AS speech
ENV PYTHONDONTWRITEBYTECODE=1 PYTHONUNBUFFERED=1 PIP_DISABLE_PIP_VERSION_CHECK=1 STUDIO_VENVS=/opt/studio-venvs
COPY third_party/qwen3-tts /build/qwen3-tts
RUN python -m pip install --no-cache-dir \
        transformers==4.57.3 accelerate==1.12.0 librosa soundfile sox onnxruntime einops \
    && (python -c 'import torchaudio' || python -m pip install --no-cache-dir \
        --index-url https://download.pytorch.org/whl/cu128 torchaudio==2.8.0+cu128) \
    && python -m pip install --no-cache-dir --no-deps /build/qwen3-tts \
    && mkdir -p /opt/studio-venvs/qwen3/bin \
    && ln -s "$(command -v python)" /opt/studio-venvs/qwen3/bin/python
WORKDIR /studio
COPY *.py ./
COPY templates ./templates

# Optional backends remain isolated because upstream dependencies conflict.
FROM python:3.11-slim-bookworm AS voice-base
ENV PYTHONDONTWRITEBYTECODE=1 PYTHONUNBUFFERED=1 PIP_DISABLE_PIP_VERSION_CHECK=1 STUDIO_VENVS=/opt/studio-venvs
RUN apt-get update && apt-get install -y --no-install-recommends git espeak-ng libsndfile1 ffmpeg \
    && rm -rf /var/lib/apt/lists/*
WORKDIR /studio
COPY *.py ./
COPY templates ./templates

FROM voice-base AS kokoro
COPY third_party/kokoro /build/kokoro
RUN python -m pip install --no-cache-dir --index-url https://download.pytorch.org/whl/cpu torch==2.8.0+cpu \
    && python -m pip install --no-cache-dir /build/kokoro soundfile \
       https://github.com/explosion/spacy-models/releases/download/en_core_web_sm-3.8.0/en_core_web_sm-3.8.0-py3-none-any.whl \
    && mkdir -p /opt/studio-venvs/kokoro/bin \
    && ln -s "$(command -v python)" /opt/studio-venvs/kokoro/bin/python

FROM voice-base AS chatterbox
COPY third_party/chatterbox /build/chatterbox
RUN python -m pip install --no-cache-dir --index-url https://download.pytorch.org/whl/cu126 torch==2.6.0+cu126 torchaudio==2.6.0+cu126 \
    && python -m pip install --no-cache-dir /build/chatterbox soundfile \
    && mkdir -p /opt/studio-venvs/chatterbox/bin \
    && ln -s "$(command -v python)" /opt/studio-venvs/chatterbox/bin/python
