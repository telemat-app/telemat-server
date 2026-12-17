# Calls (MatrixRTC / Element Call)

One LiveKit SFU for both homeservers (sevahul.com, lilinav.com) and one lk-jwt-service per homeserver, run as an
application service that Synapse forwards `/rtc/livekit/*` to (MSC4512), so it needs no federation look-ups.

On the server: `~/matrix-work/rtc`, with `secrets/` holding `livekit.yaml` (from `livekit.example.yaml`), the LiveKit
secret and the two app service registrations (copied to each Synapse as `/data/lk-jwt-registration.yaml`).

- Signalling: `wss://rtc.telemat.app` (telemat tunnel) and `wss://rtc.lilinav.com` (lilinav tunnel) -> `livekit:7880`.
- Media: TCP 7881 and UDP 7882. The server is behind the provider's NAT (CGNAT), so they come from a Hetzner relay
  (CAX11, `root@2.29.46.96`) through WireGuard: there `/etc/wireguard/wg0.conf` (`wg-quick@wg0`, 10.99.0.1) DNATs both
  ports to 10.99.0.2 and masquerades them into the tunnel; here `wg-relay` (host network, `secrets/wg/wg0.conf` and
  `pc.key`) is 10.99.0.2, where LiveKit's published ports take them. LiveKit announces the relay's IP (`node_ip`).
- Synapse: `experimental_features` msc4502, msc4512, msc4143; `matrix_rtc.transports: [{type: m.livekit, url: …}]`;
  `rc_message` and `rc_delayed_event_mgmt` raised; `max_event_delay_duration` at least 24h.
