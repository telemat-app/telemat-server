# Telemat format

What the bridges put in events and what the apps store, so every Telemat app (web, Android, later iOS) reads the same
data instead of guessing from message text. Each app keeps reading the older text for history bridged before a field
existed; new events carry the fields.

Everything Telemat adds is under the `app.telemat.` namespace. Other Matrix clients ignore it and show the plain `body`,
which stays readable on its own.

## Which messenger a chat is from

Every bridged chat (all five bridges) has the standard `m.bridge` state event. Its `content.protocol` names the
messenger:

```json
{ "id": "whatsapp", "displayname": "WhatsApp", "avatar_url": "mxc://maunium.net/…" }
```

Apps show `displayname` without a leading "Facebook " (so "Messenger"), and `avatar_url` as the messenger's logo.
A chat without `m.bridge` is a Matrix chat.

## Grouping chats: spaces

Each bridge keeps a personal space ("Your Telegram bridged chats") with the chats it bridges for you. The apps list
your top-level spaces as the way to switch between messengers: the space bar on the web, tabs on Android. Next to them
are two built-in entries:

- **All**: every chat.
- **Matrix**: every chat outside any space, which leaves the chats that aren't bridged.

Spaces you make yourself appear the same way.

## Archived chats

Archived chats have the `m.lowpriority` tag; the Telegram and WhatsApp bridges keep it in step with the messenger's
archive both ways. Apps keep them out of the chat list, behind an "Archived chats" row.

## Calls: `app.telemat.call`

On the notice (or text) message a bridge sends for a call made on the messenger:

```json
"app.telemat.call": { "video": false, "state": "ended", "duration": 125 }
```

| Field | |
| --- | --- |
| `video` | Whether it was a video call. |
| `state` | `ringing` (still ringing; the bridge edits the message once it ends), `ended`, `missed` or `declined`. |
| `duration` | Seconds, when the call connected and the messenger says how long it lasted. |

Sent by Telegram (call log entries) and WhatsApp (the "Incoming call" message, edited when the call ends).

## Media that couldn't be bridged: `app.telemat.not_bridged`

On the notice a bridge sends instead of a photo, video or file it couldn't bring over:

```json
"app.telemat.not_bridged": { "media": "image", "pending": false, "caption": "See you there!" }
```

| Field | |
| --- | --- |
| `media` | `image`, `video`, `sticker`, `voice`, `audio`, `file` or `media`. |
| `pending` | The bridge will ask the phone for it again; the message is edited into the media if that works. |
| `caption` | What was written with the media, if anything. |

Sent by WhatsApp.

## Round videos: `org.interferolog.circle`

`true` on a video message that is a round video (Telegram's video messages; MSC4546). Telegram bridges it both ways.

## Albums

Telegram albums arrive as one MSC4274 gallery message (`msgtype: dm.filament.gallery`). Photos sent one after another
on WhatsApp stay separate messages, which apps group by time: up to 100 items, at most 60 seconds apart.

## Voice message transcripts

The homeserver transcribes voice and round video messages: `GET /_synapse/client/stt/transcript?event_id=…` returns
`{"text": "…"}`; for encrypted media the app posts the decrypted file to `/_synapse/client/stt/transcribe` with an
`X-Event-Id` header. The text is kept for every device.

## Voice messages sent with text: `app.telemat.transcript_of`

With "Send voice messages with text" on, the app sends the voice message, then a text message with its transcript:

```json
{
  "msgtype": "m.text",
  "body": "Auto-transcription: see you at six",
  "app.telemat.transcript_of": { "text": "see you at six", "event_id": "$voice-message" }
}
```

`event_id`, the voice message's, is optional: the app sends the text right after the voice message, often before the
voice message's ID is known.

The body keeps the "Auto-transcription:" prefix, so the other side (a Telegram or WhatsApp user) knows it was
transcribed automatically. Telemat apps show the `text` folded under an "Auto-transcription" label.

## Scheduled messages

MSC4140 delayed events (`/_matrix/client/unstable/org.matrix.msc4140/delayed_events`); the homeserver allows up to 365
days.

## Settings: `app.telemat.settings` account data

Settings that should follow you to every device:

```json
{ "send_voice_transcript": false, "photo_groups": "auto" }
```

| Field | |
| --- | --- |
| `send_voice_transcript` | Send voice messages with their transcript as a second message. Off by default. |
| `photo_groups` | How albums are shown: `auto` (WhatsApp albums of more than 10 collapsed), `gallery` (every item) or `collapsed`. |
