FROM python:3.13-slim

COPY --from=ghcr.io/astral-sh/uv:0.12.5 /uv /uvx /bin/

ENV DEBIAN_FRONTEND=noninteractive \
    PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    UV_COMPILE_BYTECODE=1 \
    UV_LINK_MODE=copy \
    PATH="/app/.venv/bin:$PATH"

# Pull fixed Debian packages present in the base image (Trivy gates on HIGH).
RUN apt-get update \
    && apt-get upgrade -y \
    && apt-get clean \
    && rm -rf /var/lib/apt/lists/*

# Keep the system Python packages clean too; the app itself runs from .venv.
RUN python -m pip install --no-cache-dir --upgrade \
        "pip>=26.2.2" \
        "msgpack>=1.2.3" \
        "urllib3>=2.8.0"

# pip's bundled SBOM still references setuptools 70.3.0, which Trivy treats as
# an installed vulnerable package. Patch the stale metadata, not the policy.
COPY scripts/patch_pip_sbom.py /tmp/patch_pip_sbom.py
RUN python /tmp/patch_pip_sbom.py && rm /tmp/patch_pip_sbom.py

WORKDIR /app

COPY pyproject.toml uv.lock README.md ./
RUN --mount=type=cache,target=/root/.cache/uv \
    uv sync --frozen --no-dev --no-install-project

RUN groupadd --gid 10001 app \
    && useradd --uid 10001 --gid app --create-home app

COPY --chown=app:app app ./app
RUN mkdir -p /app/knowledge/external /app/knowledge/processed \
    && chown -R app:app /app/knowledge
RUN chown app:app /app

USER 10001:10001

EXPOSE 8000

HEALTHCHECK --interval=30s --timeout=5s --start-period=10s --retries=3 \
    CMD ["python", "-c", "import urllib.request; urllib.request.urlopen('http://127.0.0.1:8000/health').read()"]

CMD ["uvicorn", "app.main:app", "--host", "0.0.0.0", "--port", "8000"]
