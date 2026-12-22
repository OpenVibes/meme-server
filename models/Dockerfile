# The open models behind Meme Server. CUDA build by default; for CPU only:
#   --build-arg TORCH_INDEX=https://download.pytorch.org/whl/cpu
FROM python:3.12-slim
ARG TORCH_INDEX=https://download.pytorch.org/whl/cu128
ENV PYTHONDONTWRITEBYTECODE=1 PYTHONUNBUFFERED=1 PIP_DISABLE_PIP_VERSION_CHECK=1 PIP_NO_CACHE_DIR=1 \
    MEMESERVER_MODELS_DIR=/models HF_HOME=/models/hf HF_MODULES_CACHE=/tmp/hf-modules PYTORCH_CUDA_ALLOC_CONF=expandable_segments:True
RUN apt-get update && apt-get install -y --no-install-recommends ffmpeg libgl1 libglib2.0-0 && rm -rf /var/lib/apt/lists/*
RUN pip install torch torchvision --index-url "$TORCH_INDEX"
RUN pip install "fastapi>=0.116" "uvicorn>=0.32" "httpx>=0.28,<1" "pillow>=11" "numpy>=2" "diffusers>=0.36,<0.40" "transformers>=4.57,<5" \
      accelerate bitsandbytes safetensors sentencepiece "protobuf>=5" spandrel timm kornia einops rapidocr onnxruntime "pytest>=8"
RUN useradd --uid 1000 --create-home meme && mkdir -p /models && chown meme /models
WORKDIR /src
COPY meme_models ./meme_models
COPY tests ./tests
USER meme
EXPOSE 8745
HEALTHCHECK --interval=30s --timeout=5s --start-period=60s \
  CMD python -c "import os,urllib.request;urllib.request.urlopen('http://127.0.0.1:%s/health' % os.environ.get('MEMESERVER_MODELS_PORT','8745'))"
CMD ["sh", "-c", "exec uvicorn meme_models.main:app --host ${MEMESERVER_MODELS_HOST:-127.0.0.1} --port ${MEMESERVER_MODELS_PORT:-8745} --no-access-log"]
