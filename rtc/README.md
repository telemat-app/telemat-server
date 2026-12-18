# Calls (MatrixRTC / Element Call)

One LiveKit SFU and one lk-jwt-service per homeserver (sevahul.com, lilinav.com), the lk-jwt-service run as an
application service that Synapse forwards `/rtc/livekit/*` to (MSC4512), so it needs no federation look-ups.

On the server: `~/matrix-work/rtc`, with `secrets/` holding `livekit.yaml` (from `livekit.example.yaml`), the LiveKit
secret and the two app service registrations (copied to each Synapse as `/data/lk-jwt-registration.yaml`).

- Separate SFUs: in a call between the two servers each client publishes to its own server's SFU and subscribes on
  the other's, with the same identity and LiveKit room name; on one shared SFU those two connections throw each other
  out (DUPLICATE_IDENTITY) and the call ends right after joining.
- Signalling: `wss://rtc.telemat.app` (telemat tunnel) -> `livekit:7880`, `wss://rtc.lilinav.com` (lilinav tunnel) ->
  `livekit-lilinav:7880`.
- Media for lilinav.com's SFU: TCP 7881, UDP 7882 (the relay has a single 443). Media for sevahul.com's: TCP and UDP 443, which networks that block other ports still let through (on 7881/7882 a call from such a
  network failed with "Failed to connect to Livekit server"). The server is behind the provider's NAT (CGNAT), so
  media comes from a Hetzner relay (CAX11, `root@2.29.46.96`) through WireGuard: there `/etc/wireguard/wg0.conf`
  (`wg-quick@wg0`, 10.99.0.1) DNATs TCP 443 to 10.99.0.2:7443, UDP 443 to 10.99.0.2:7444, and 7881/7882 as they are, and masquerades them into
  the tunnel; here `wg-relay` (host network, `secrets/wg/wg0.conf` and `pc.key`) is 10.99.0.2, where LiveKit's
  published ports (sevahul: 7443 -> 443/tcp, 7444 -> 443/udp; lilinav: 7881, 7882) take them. LiveKit announces the relay's IP (`node_ip`).
- Synapse: `experimental_features` msc4502, msc4512, msc4143; `matrix_rtc.transports: [{type: m.livekit, url: …}, {type:
  livekit, url: …}]` (the second, same URL, for Element Call before 0.30, which Element X for Android bundles: without
  it Android calls fail with MISSING_MATRIX_RTC_TRANSPORT);
  `rc_message` and `rc_delayed_event_mgmt` raised; `max_event_delay_duration` at least 24h.
