# Inkling web product: one image with the editor, the full engine and the AI service.
#
#   docker build -f cloud/Dockerfile -t inkling .        (from the repository root)
#   docker run -p 8080:8080 -v inkling-data:/data -e DEMO_MODE=1 -e ANTHROPIC_API_KEY=sk-ant-... inkling
#
# Stages: (1) compile the Harper grammar engine (Rust) into a Python wheel; (2) download and convert the neural
# grammar model (needs torch, which stays out of the final image); (3) the slim runtime.

# ---------------------------------------------------------------- 1. Harper (Rust -> Python wheel)
FROM python:3.12.8-slim-bookworm AS harper
ARG RUST_VERSION=1.97.0
RUN apt-get update && apt-get install -y --no-install-recommends curl ca-certificates build-essential \
    && rm -rf /var/lib/apt/lists/*
ENV RUSTUP_HOME=/opt/rustup CARGO_HOME=/opt/cargo PATH=/opt/cargo/bin:$PATH
RUN curl -sSf https://sh.rustup.rs | sh -s -- -y --profile minimal --default-toolchain ${RUST_VERSION}
RUN pip install --no-cache-dir maturin==1.16.0
COPY desktop/native/harper_py /src/harper_py
WORKDIR /src/harper_py
RUN maturin build --release --locked --interpreter python3.12 --out /wheels

# ---------------------------------------------------------------- 2. the neural grammar model
FROM python:3.12.8-slim-bookworm AS model
COPY cloud/requirements-model.txt /tmp/
RUN pip install --no-cache-dir -r /tmp/requirements-model.txt
COPY desktop/tools/fetch_gec_model.py /build/tools/fetch_gec_model.py
RUN mkdir -p /build/inkling/models && python /build/tools/fetch_gec_model.py \
    && test -f /build/inkling/models/gec-t5-small/model.bin

# ---------------------------------------------------------------- 3. runtime
FROM python:3.12.8-slim-bookworm
# Fonts for corrected PDFs: metric-compatible stand-ins for Times, Arial, Calibri and Cambria.
RUN apt-get update && apt-get install -y --no-install-recommends \
        fonts-liberation fonts-crosextra-carlito fonts-crosextra-caladea fonts-dejavu-core libgomp1 \
    && rm -rf /var/lib/apt/lists/*
ENV PYTHONDONTWRITEBYTECODE=1 PYTHONUNBUFFERED=1 PIP_NO_CACHE_DIR=1 \
    INKLING_DB=/data/licences.db INKLING_WORK=/tmp/inkling PORT=8080
COPY cloud/requirements.txt /tmp/requirements.txt
COPY --from=harper /wheels /tmp/wheels
RUN pip install -r /tmp/requirements.txt /tmp/wheels/*.whl && rm -rf /tmp/wheels /tmp/requirements.txt
RUN useradd --create-home --uid 10001 --user-group inkling && mkdir -p /data /tmp/inkling && chown inkling:inkling /data /tmp/inkling
WORKDIR /app
COPY desktop/inkling /app/desktop/inkling
COPY desktop/tools/tidy_document.py /app/desktop/tools/tidy_document.py
COPY server/inkling_server.py server/admin.py /app/server/
COPY cloud/app.py cloud/entrypoint.sh /app/cloud/
COPY web/assets /app/web/assets
COPY cloud/static /app/cloud/static
COPY --from=model /build/inkling/models/gec-t5-small /app/desktop/inkling/models/gec-t5-small
RUN chmod +x /app/cloud/entrypoint.sh \
    && python -c "import sys; sys.path[:0] = ['/app/desktop']; import inkling_harper, spacy, en_core_web_sm, ctranslate2; from inkling import brain; brain.load(); assert brain.ready() and brain._nlp and brain._harper"
VOLUME /data
EXPOSE 8080
WORKDIR /app/cloud
HEALTHCHECK --interval=30s --timeout=5s --start-period=60s CMD python -c "import os, urllib.request; urllib.request.urlopen('http://127.0.0.1:%s/api/health' % os.environ.get('PORT', '8080'), timeout=4)"
# The entrypoint only makes sure the licence volume belongs to the "inkling" user, then runs the server as that user.
ENTRYPOINT ["/app/cloud/entrypoint.sh"]
