# Calls (MatrixRTC / Element Call)

One LiveKit SFU for both homeservers (sevahul.com, lilinav.com) and one lk-jwt-service per homeserver, run as an
application service that Synapse forwards `/rtc/livekit/*` to (MSC4512), so it needs no federation look-ups.

On the server: `~/matrix-work/rtc`, with `secrets/` holding `livekit.yaml` (from `livekit.example.yaml`), the LiveKit
secret and the two app service registrations (copied to each Synapse as `/data/lk-jwt-registration.yaml`).

- Signalling: `wss://rtc.telemat.app` (telemat tunnel) and `wss://rtc.lilinav.com` (lilinav tunnel) -> `livekit:7880`.
- Media: TCP 7881 and UDP 7882, forwarded on the router to the server.
- Synapse: `experimental_features` msc4502, msc4512, msc4143; `matrix_rtc.transports: [{type: m.livekit, url: …}]`;
  `rc_message` and `rc_delayed_event_mgmt` raised; `max_event_delay_duration` at least 24h.
