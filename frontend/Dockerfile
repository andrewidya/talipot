# syntax=docker/dockerfile:1

FROM node:24-bookworm-slim AS builder

WORKDIR /app
COPY package.json package-lock.json ./
RUN npm ci

COPY . .
ARG VITE_API_BASE_URL
ARG VITE_API_TRUSTED_ORIGINS
RUN node scripts/configure-nginx.mjs && npm run build

FROM nginx:1.29-alpine AS runtime

RUN addgroup -S -g 10001 talipot \
    && adduser -S -D -H -u 10001 -G talipot talipot \
    && mkdir -p /var/cache/nginx /var/log/nginx /tmp/nginx \
    && chown -R talipot:talipot /var/cache/nginx /var/log/nginx /tmp/nginx \
    && chown -R talipot:talipot /usr/share/nginx/html

COPY --from=builder /app/nginx.conf /etc/nginx/nginx.conf
COPY --from=builder --chown=talipot:talipot /app/dist /usr/share/nginx/html

USER 10001:10001
EXPOSE 8080
HEALTHCHECK --interval=30s --timeout=5s --start-period=10s --retries=3 \
    CMD wget -q -O /dev/null http://127.0.0.1:8080/healthz || exit 1

ENTRYPOINT ["nginx", "-g", "daemon off;"]
