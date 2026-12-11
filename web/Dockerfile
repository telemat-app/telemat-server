# Telemat (web): stock Element Web with Telemat's branding, until the fork (telemat-app/telemat-web) is built instead.
FROM ghcr.io/element-hq/element-web:latest
USER root
COPY branding /tmp/branding
RUN sh /tmp/branding/rebrand.sh && rm -rf /tmp/branding
USER nginx
