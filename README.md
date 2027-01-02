# Telemat server

Telemat is a Matrix client with the bridges made smooth and easy to use: your Telegram, WhatsApp, Instagram, Messenger
and Signal chats come into your Matrix account, and Telemat shows them the way their own apps do. This repo has the
server side of the setup that runs it: Synapse modules, the services next to Synapse, and the build scripts of the apps.
Secrets are never stored here: everything reads them at runtime (`.env` files, the homeserver's own config).

| Path | What |
| --- | --- |
| `synapse-modules/stt_proxy.py` | Speech-to-text for voice and video messages, with a transcript cache and automatic transcription; rageshake and WhatsApp-bridge endpoints reached through the homeserver's address |
| `synapse-modules/batch_send.py` | Batch sending for the bridges (Beeper's API, which Synapse lacks): older messages from the phone put before a chat's history, never twice and without notifications. Checked by `tests/batch_send_test.py` |
| `synapse-modules/archive_quiet.py` | Push rules: archived chats stay quiet, reactions to your own messages notify |
| `synapse-modules/tab_login.py` | Where the sign-in is MAS: signs in new tabs of the web app, and removes devices of the account from inside the apps |
| `synapse-modules/invites.py` | Invite links to the homeserver, made by its admins from the apps; needs `tab_login.py` next to it |
| `synapse-modules/typing_repeat.py` | "typing" passed on again while someone keeps typing, as on Telegram, so a missed "stopped" can't leave it on |
| `synapse-modules/chat_search.py` | Search in a chat by category (photos and videos, files, links, music, voice messages), words and date, for the apps |
| `synapse-modules/own_media.py` | Deletes files you uploaded yourself, which Matrix has no request for: those of a scheduled message that's deleted before it's sent |
| `synapse-modules/keep_deleted.py` | Keeps a copy of messages deleted in a chat for the people in it who want that, which only they can read and erase |
| `synapse-modules/assistant.py` | Translations of messages and summaries of unread ones, from the language model in `assistant/` (llama.cpp on a GPU), for the apps |
| `stt/` | faster-whisper service the module talks to (GPU) |
| `rageshake/` | Bug report server for the apps |
| `whatsapp/`, `bridges/` | Compose files of the bridges (WhatsApp; Instagram, Messenger, Signal), and scripts fixing chat settings and spaces |
| `web/` | Telemat for the web (Element Web fork), its config and compose file |
| `docs/FORMAT.md` | The Telemat format: what the bridges add to events and the settings the apps share, which every app reads |
| `android-build/` | Builds and publishes the Android app (signing material stays outside the repo) |
| `rust-sdk/` | Builds the patched matrix-rust-sdk the Android app uses |

Synapse runs v1.167.0 with these `homeserver.yaml` settings the apps rely on:

```yaml
experimental_features:
  msc3664_enabled: true        # push rules on related events: reactions to your messages notify
max_event_delay_duration: 365d # scheduled messages (MSC4140 delayed events)
rc_delayed_event_mgmt: { per_second: 10, burst_count: 100 } # a scheduled album is one event per photo
```

The forks:

- [telemat-android](https://github.com/telemat-app/telemat-android) (Element X Android), branch `seva`
- [telemat-web](https://github.com/telemat-app/telemat-web) (Element Web), branch `telemat`
- [mautrix-telegram](https://github.com/telemat-app/mautrix-telegram), branch `seva-deploy`
- [mautrix-whatsapp](https://github.com/telemat-app/mautrix-whatsapp), branch `seva`
- [mautrix-go](https://github.com/telemat-app/mautrix-go), branch `seva-tags-fix`
- [matrix-rust-sdk](https://github.com/telemat-app/matrix-rust-sdk), branch `telemat`
