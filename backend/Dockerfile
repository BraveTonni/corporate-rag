FROM python:3.13-slim

COPY --from=ghcr.io/astral-sh/uv:0.12.5 /uv /uvx /bin/

ENV DEBIAN_FRONTEND=noninteractive \
    PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    UV_COMPILE_BYTECODE=1 \
    UV_LINK_MODE=copy \
    PATH="/app/.venv/bin:$PATH"

# Pull fixed Debian packages present in the base image (Trivy gates on HIGH).
# Remove Debian's old python3-setuptools: the app uses the .venv toolchain.
RUN apt-get update \
    && apt-get upgrade -y \
    && apt-get purge -y python3-setuptools \
    && apt-get clean \
    && rm -rf /var/lib/apt/lists/*

# Keep the system Python packages clean too; the app itself runs from .venv.
RUN python -m pip install --no-cache-dir --upgrade \
        "pip>=26.2.2" \
        "setuptools>=78.1.1" \
        "msgpack>=1.2.3" \
        "urllib3>=2.8.0" \
    && rm -rf \
        /usr/local/lib/python3.13/site-packages/setuptools \
        /usr/local/lib/python3.13/site-packages/setuptools-*.dist-info \
        /usr/local/lib/python3.13/site-packages/pkg_resources \
        /usr/lib/python3/dist-packages/setuptools \
        /usr/lib/python3/dist-packages/setuptools-*.dist-info \
        /usr/lib/python3/dist-packages/pkg_resources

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
