FROM ubuntu:24.04@sha256:b70dd3c4c01054b2d52f59986b17a9b070612a0a8eee1bc8a8dde885bd120e18
WORKDIR /opt/pdfreaper
RUN apt-get update && DEBIAN_FRONTEND=noninteractive apt-get install -y --no-install-recommends \
    ca-certificates python3 python3-venv tesseract-ocr=5.3.4-1build5 tesseract-ocr-eng=1:4.1.0-2 tesseract-ocr-spa=1:4.1.0-2 ghostscript fonts-dejavu-core \
    && rm -rf /var/lib/apt/lists/*
COPY pyproject.toml uv.lock install.sh ./
COPY src src
ARG INSTALL_OPTIONS=""
RUN --mount=type=secret,id=system_ca --mount=type=cache,target=/root/.cache \
    if [ -f /run/secrets/system_ca ]; then export PIP_CERT=/run/secrets/system_ca SSL_CERT_FILE=/run/secrets/system_ca; fi; \
    PDFREAPER_SKIP_APT=1 ./install.sh ${INSTALL_OPTIONS} && chmod -R a+rX src .venv
ENV PATH="/opt/pdfreaper/.venv/bin:$PATH" PYTHONDONTWRITEBYTECODE=1 HOME=/tmp
COPY examples examples
COPY tests tests
RUN chmod -R a+rX examples tests
WORKDIR /data
USER 1000:1000
ENTRYPOINT ["pdfreaper"]
