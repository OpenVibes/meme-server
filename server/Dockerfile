FROM python:3.13-slim
ENV PYTHONDONTWRITEBYTECODE=1 PYTHONUNBUFFERED=1 PIP_DISABLE_PIP_VERSION_CHECK=1 PIP_NO_CACHE_DIR=1 \
    MEMESERVER_DATA=/data MEMESERVER_STORE=/store
RUN apt-get update && apt-get install -y --no-install-recommends ffmpeg && rm -rf /var/lib/apt/lists/* \
 && useradd --uid 1000 --create-home meme && mkdir -p /data /store && chown meme /data /store
WORKDIR /src
# What it depends on, in a layer of its own: changing the code doesn't download it all again.
COPY pyproject.toml ./
RUN python -c "import tomllib;p=tomllib.load(open('pyproject.toml','rb'))['project'];print('\n'.join(p['dependencies']+p['optional-dependencies']['test']))" > /tmp/needs.txt \
 && pip install -r /tmp/needs.txt && rm /tmp/needs.txt
COPY LICENSE ./
COPY meme_server ./meme_server
COPY site ./meme_server/web/landing
COPY tests ./tests
RUN pip install --no-deps -e .
USER meme
EXPOSE 8740
HEALTHCHECK --interval=30s --timeout=5s --start-period=20s \
  CMD python -c "import os,urllib.request;urllib.request.urlopen('http://127.0.0.1:%s/api/v1/health' % os.environ.get('MEMESERVER_PORT','8740'))"
CMD ["meme-server", "serve"]
