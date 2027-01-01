ARG NODE_IMAGE=node:24.24.0-bookworm-slim
ARG NGINX_IMAGE=nginx:1.28.0-alpine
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

FROM ${NGINX_IMAGE}
COPY --from=builder /build/build/ /usr/share/nginx/html/
COPY deploy/pilot/nginx.conf /etc/nginx/nginx.conf
COPY deploy/pilot/nginx-proxy.conf /etc/nginx/pilot-proxy.conf
ENV HOME=/tmp
ARG ARCHITECT_PILOT_REVISION=unverified
LABEL org.opencontainers.image.revision=${ARCHITECT_PILOT_REVISION}
USER 10001:10001
EXPOSE 8080
# Bypass the default entrypoint (which can try to write /etc/nginx).
ENTRYPOINT ["nginx"]
CMD ["-g", "daemon off;"]
