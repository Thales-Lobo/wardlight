# syntax=docker/dockerfile:1
# Wardlight backend + built web UI. Docker is for development, CI and self-hosting; players use the
# desktop app (docs/DEPLOYMENT.md). Base images are pinned by tag and digest (multi-arch index), updated
# in the dependency pass at the end of each milestone (docs/DEPENDENCIES.md).

ARG NODE_IMAGE=node:26.13.1-trixie-slim@sha256:abe7e5a82b61a8ef67b315b85497c9e65173387ccf2f4a029248184b8e020be5
ARG PYTHON_IMAGE=python:3.14.10-slim-trixie@sha256:f57c4c23b985d95deea5bc5249e2f9c8a512b4cc9d5d3fd31900cbd2f5f0a604
ARG UV_IMAGE=ghcr.io/astral-sh/uv:0.13.10@sha256:a3ea1357342c1a4bf9a0c53a3deb1b55379aefa037338d8113d5771efa01774f

FROM ${UV_IMAGE} AS uv

# ---------------------------------------------------------------- web build
FROM ${NODE_IMAGE} AS web
# pnpm itself is installed with npm ci from a lockfile, so it is pinned by hash like everything else.
COPY packaging/pnpm/package.json packaging/pnpm/package-lock.json /opt/pnpm/
RUN npm ci --prefix /opt/pnpm --no-fund --no-audit
ENV PATH=/opt/pnpm/node_modules/.bin:$PATH
ENV PNPM_HOME=/pnpm
WORKDIR /web
COPY web/package.json web/pnpm-lock.yaml web/pnpm-workspace.yaml ./
RUN --mount=type=cache,id=pnpm-store,target=/pnpm/store pnpm install --frozen-lockfile
COPY web/ ./
RUN pnpm run build

# ---------------------------------------------------------------- python environment
FROM ${PYTHON_IMAGE} AS build
COPY --from=uv /uv /bin/uv
ENV UV_COMPILE_BYTECODE=1 \
    UV_LINK_MODE=copy \
    UV_PYTHON_DOWNLOADS=never \
    UV_PROJECT_ENVIRONMENT=/app/.venv
WORKDIR /app
COPY pyproject.toml uv.lock README.md LICENSE NOTICE ./
RUN --mount=type=cache,target=/root/.cache/uv uv sync --frozen --no-dev --no-install-project
COPY src ./src
RUN --mount=type=cache,target=/root/.cache/uv uv sync --frozen --no-dev --no-editable

# ---------------------------------------------------------------- runtime
FROM ${PYTHON_IMAGE} AS runtime
ARG VERSION=0.0.0-dev
LABEL org.opencontainers.image.title="Wardlight" \
      org.opencontainers.image.description="Self-hosted AI coach for League of Legends: game plans, live options and post-game reviews." \
      org.opencontainers.image.source="https://github.com/Thales-Lobo/wardlight" \
      org.opencontainers.image.licenses="Apache-2.0" \
      org.opencontainers.image.version="${VERSION}"
RUN groupadd --system --gid 10001 wardlight \
 && useradd --system --uid 10001 --gid wardlight --home-dir /app --no-create-home wardlight \
 && mkdir -p /data /lol \
 && chown wardlight:wardlight /data
WORKDIR /app
COPY --from=build /app/.venv /app/.venv
COPY --from=web /web/dist /app/web/dist
COPY certs/riotgames.pem /app/certs/riotgames.pem
ENV PATH=/app/.venv/bin:$PATH \
    PYTHONUNBUFFERED=1 \
    PYTHONDONTWRITEBYTECODE=1 \
    WARDLIGHT_RUNTIME=docker \
    WARDLIGHT_DATA_DIR=/data \
    WARDLIGHT_HOST=0.0.0.0 \
    WARDLIGHT_PORT=8765 \
    WARDLIGHT_WEB_DIST=/app/web/dist \
    WARDLIGHT_RIOT_CA_PATH=/app/certs/riotgames.pem
USER wardlight
VOLUME ["/data"]
EXPOSE 8765
HEALTHCHECK --interval=30s --timeout=5s --start-period=30s --start-interval=2s --retries=3 \
  CMD ["wardlight", "healthcheck"]
ENTRYPOINT ["wardlight"]
CMD ["serve"]
