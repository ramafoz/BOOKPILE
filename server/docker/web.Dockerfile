FROM node:22.15.1-alpine3.21 AS builder

WORKDIR /build
COPY frontend/package.json frontend/package-lock.json ./
RUN npm ci
COPY frontend ./
RUN npm run build:server

FROM caddy:2.11.9-alpine AS runtime

RUN apk upgrade --no-cache \
    && addgroup -S -g 10001 bookpile \
    && adduser -S -D -H -u 10001 -G bookpile bookpile \
    && chown -R bookpile:bookpile /config /data
COPY server/docker/Caddyfile /etc/caddy/Caddyfile
COPY --chmod=0555 server/scripts/migrate-caddy-access-log-rolls.sh \
    /usr/local/bin/migrate-caddy-access-log-rolls
COPY --from=builder --chown=bookpile:bookpile /build/dist/server /srv

COPY --chmod=0555 server/docker/start-web.sh /usr/local/bin/start-web
USER bookpile
RUN caddy version
EXPOSE 8080 8443
CMD ["/usr/local/bin/start-web"]
