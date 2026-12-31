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

## Voice message transcripts: `app.telemat.transcript`

Where the text of a voice or round video message comes from, in this order:

1. **The message itself**, when it was forwarded: the forwarding app adds what it knew.

   ```json
   { "msgtype": "m.audio", "…": "…", "app.telemat.transcript": { "text": "see you at six" } }
   ```

2. **Unencrypted rooms**: the homeserver transcribes their voice messages as they arrive (the media is on it already).
   `GET /_synapse/client/stt/transcript?event_id=…` returns `{"text": "…"}` to members of the room.
3. **Encrypted rooms**: the first app that transcribes a message shares the text with the room, as an event of type
   `app.telemat.transcript` referring to it, encrypted like any message, so the others don't send its audio again:

   ```json
   { "text": "see you at six", "m.relates_to": { "rel_type": "m.reference", "event_id": "$voice-message" } }
   ```

To transcribe, the app posts the audio, decrypted, to `/_synapse/client/stt/transcribe`; the server's Whisper works on
it unencrypted and doesn't keep it. For an encrypted message the app does that only with the user's leave
(`server_transcription`, below), and without an `X-Event-Id`: the server keeps no text of encrypted messages. With
`X-Event-Id` (unencrypted messages) the server keeps the text.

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

## Call transcripts: `app.telemat.call.transcript`

Each Telemat app transcribes only its own user's voice in a call, and only with `server_transcription` on: Element
Call's page hands the app the user's utterances (`web/branding/call-tap.js`, which listens to the microphone track the
call sends, so muting mutes it too, and shows a badge that pauses it). The app shares the texts in the room as hidden
events, encrypted like any message, about once a minute:

```json
{ "segments": [ { "start": 1797451650000, "end": 1797451654000, "text": "shall we start?" } ] }
```

Once the call is over, the last one to leave (or, if several left together, one of them after a short random wait)
posts everyone's parts in order as one message (several, if it's longer than about 30,000 characters):

```json
{
  "msgtype": "m.text",
  "body": "📝 Call transcript, 16/12/2026 21:00–21:40\n\n[21:00] Seva: shall we start?\n…",
  "app.telemat.call.transcript_of": { "from": 1797451650000, "to": 1797454050000 }
}
```

Its parts are the `app.telemat.call.transcript` events since the previous transcript message (at most 12 hours back).

## Scheduled messages

MSC4140 delayed events (`/_matrix/client/unstable/org.matrix.msc4140/delayed_events`); the homeserver allows up to 365
days.

## Settings: `app.telemat.settings` account data

Settings that should follow you to every device:

```json
{ "server_transcription": false, "send_voice_transcript": false, "photo_groups": "auto" }
```

| Field | |
| --- | --- |
| `server_transcription` | Send audio to the homeserver's speech-to-text, which works on it unencrypted: voice and video messages of encrypted rooms, and the user's own voice in calls. Off by default; the apps ask before turning it on. |
| `send_voice_transcript` | After a voice or video message, offer its text, to change, send as a second message or not send. Off by default; in encrypted rooms it needs `server_transcription`. |
| `photo_groups` | How albums are shown: `auto` (WhatsApp albums of more than 10 collapsed), `gallery` (every item) or `collapsed`. |
| `transcription_languages` | ISO 639-1 codes of the languages the user's voice messages are in, e.g. `["uk", "en"]`: speech is taken to be in the likeliest of them. Empty or missing: any language. |
| `transcription_excluded` | Codes of languages speech is never taken to be in, e.g. `["ru"]`, so Ukrainian isn't written as Russian. |
| `undo_send` | Which text messages wait 5 seconds before they're sent, with "Undo": `bridged` (chats on other messengers, the default), `all` or `off`. |
| `quick_replies` | Texts the user sends often, in their order. |
| `notify_hours` | When chats notify, by tab (see below). Missing: always. |
| `server_assistant` | Translations and summaries by the homeserver's language model, which gets the messages unencrypted. `true`: on; `false`: not offered; missing: the apps ask the first time it's used in an encrypted chat. |
| `assistant_language` | ISO 639-1 code of the language to translate and sum up into. Missing: the app's. |

### `notify_hours`

```json
{ "all": { "days": [1, 2, 3, 4, 5], "from": "09:00", "to": "18:00" }, "!whatsapp:example.org": { "days": [6, 7], "from": "10:00", "to": "02:00" } }
```

The keys are the tabs' space IDs, and `all` for the chats in no space that has hours. Days are 1 for Monday to 7 for
Sunday; times are of the device's clock. An end before the start is on the next day, and belongs to the day it began;
the same time twice is the whole day. A chat in several spaces with hours notifies when any of them allows it. Calls and
invitations always notify. The apps apply the hours; the messages still count as unread.

## Reminders: `app.telemat.reminders` account data

Messages to come back to. Account data isn't encrypted, so it says which message, never what's in it:

```json
{
  "reminders": { "$event": { "room_id": "!room:example.org", "at": 1798700000000, "created": 1798690000000 } },
  "no_answer": { "!room:example.org": 1798690000000 }
}
```

| Field | |
| --- | --- |
| `reminders` | By event ID. `at` is when to remind, in ms; without it the message waits for an answer: the chat is under "Unanswered" until the user replies to it or, in a one-to-one chat with only one such message, writes anything. |
| `no_answer` | By chat: its messages up to this time need no answer. |

A one-to-one chat is also under "Unanswered" when its last message is the other's, is less than 30 days old and is newer
than the chat's `no_answer`.

## One person on several messengers: `app.telemat.people` account data

One-to-one chats with the same person are one row in the chat list. Chats whose topic has the same phone number belong
together by themselves; this has what the user said, which wins:

```json
{
  "people": [{ "rooms": ["!telegram:example.org", "!whatsapp:example.org"] }],
  "separate": [["!signal:example.org", "!whatsapp:example.org"]]
}
```

`people` are chats put together by hand. `separate` are pairs that aren't the same person, whatever their numbers say.

## Messages a messenger didn't take

The bridges answer such a message with an `m.notice` of their bot (`bridgebot` of the room's `m.bridge` state):
`⚠️ Your message was not bridged: <reason>`, or `may not have been` when it isn't known. The apps show it on the message
itself, with a way to send it again, and hide the notice. Only the bridge's bot is believed.
