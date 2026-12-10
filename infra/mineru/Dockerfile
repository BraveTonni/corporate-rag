# Self-contained MinerU 4.x image for the corporate RAG stack.
#
# Build (requires NVIDIA GPU for inference, not for build):
#   docker compose -f infra/compose.yaml --profile mineru build mineru
#
# The image is based on the official vLLM image and downloads MinerU models
# during build, so runtime does not fetch model weights from the network.
ARG MINERU_BASE_IMAGE=vllm/vllm-openai:v0.30.0
FROM ${MINERU_BASE_IMAGE}

ARG MINERU_VERSION=4.4.3

ENV PYTHONDONTWRITEBYTECODE=1 \
    PIP_DISABLE_PIP_VERSION_CHECK=1 \
    MINERU_MODEL_SMALL_BACKEND=torch \
    MINERU_MODEL_VLM_ENGINE=vllm \
    MINERU_MODEL_SOURCE=local

# hadolint ignore=DL3008
RUN apt-get update \
    && apt-get install -y --no-install-recommends libgl1 \
    && apt-get clean \
    && rm -rf /var/lib/apt/lists/*

# hadolint ignore=DL3059
RUN python3 -m pip install --no-cache-dir -U "mineru[torch]==${MINERU_VERSION}" \
        --break-system-packages

# Keep model weights in their own layer so code changes do not redownload them.
# hadolint ignore=DL3059
RUN mineru-kit models download \
        --tier standard \
        --small-backend torch \
        --vlm-engine vllm \
        -s huggingface

ENTRYPOINT ["/bin/bash", "-c", "export MINERU_MODEL_SOURCE=local && exec \"$@\"", "--"]
