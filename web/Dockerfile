# Telemat (web): the fork (telemat-app/telemat-web, branch telemat) built into ./webapp, served by Element Web's image,
# with Telemat's branding. Build the webapp first: `VERSION=... corepack pnpm --dir apps/web build` in the fork.
FROM ghcr.io/element-hq/element-web:latest
USER root
RUN rm -rf /app/* /app/.[!.]*
COPY webapp /app
COPY branding /tmp/branding
RUN sh /tmp/branding/rebrand.sh && rm -rf /tmp/branding
USER nginx
