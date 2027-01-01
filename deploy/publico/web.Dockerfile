ARG NODE_IMAGE=node:24.24.0-bookworm-slim
ARG CADDY_IMAGE=caddy:2.11.4-alpine
FROM ${NODE_IMAGE} AS builder
WORKDIR /build
RUN chown node:node /build
COPY --chown=node:node frontend/package.json frontend/package-lock.json frontend/index.html frontend/vite.config.mjs ./
USER node
RUN npm ci --include=dev --no-audit --no-fund
COPY --chown=node:node frontend/public/ ./public/
COPY --chown=node:node frontend/src/ ./src/
ENV CI=true GENERATE_SOURCEMAP=false \
    REACT_APP_ENABLE_SERVER_WORKSPACE=false REACT_APP_ENABLE_SERVER_WORKSPACE_V2=false
RUN npm run build

FROM ${CADDY_IMAGE}
COPY --from=builder /build/build/ /srv/
COPY deploy/publico/Caddyfile /etc/caddy/Caddyfile
# Los volúmenes nacen con este dueño.
RUN chown -R 10001:10001 /data /config
USER 10001:10001
