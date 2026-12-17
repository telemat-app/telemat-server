FROM alpine:latest
RUN apk add --no-cache wireguard-tools-wg-quick iproute2 bash
# Up while running, down when stopped.
CMD ["sh", "-c", "wg-quick up wg0 && trap 'wg-quick down wg0; exit 0' TERM INT && while :; do sleep 3600 & wait $!; done"]
