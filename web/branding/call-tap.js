// Telemat call transcription: runs inside Element Call's page (web: injected into widgets/element-call/index.html by
// rebrand.sh; Android: added as a document-start script of the call's WebView). It listens to the user's own
// microphone track, the one the call sends, so muting in the call mutes it here too; cuts it into utterances and hands
// each one, as 16 kHz WAV, to the app, which sends it to the homeserver's speech-to-text and shares the text in the
// room (telemat-server docs/FORMAT.md, app.telemat.call.transcript).
//
// Off until the app turns it on (the user's "Transcribe on Telemat's server" setting): Android sets
// window.__telematCallTap = { enabled: true } before this runs; the web app posts {telemat: "call-transcription",
// enabled} to this frame. A badge in the call says it's on, and pauses it when tapped.
(function () {
    if (window.__telematCallTapLoaded) return;
    window.__telematCallTapLoaded = true;

    var RATE = 16000;
    // An utterance ends after this much silence, and is cut at this length.
    var SILENCE_MS = 1200;
    var MAX_MS = 30000;
    var MIN_SPEECH_MS = 400;
    // Audio kept from before the voice starts, so its first syllable isn't lost.
    var PREROLL_MS = 300;

    var enabled = !!(window.__telematCallTap && window.__telematCallTap.enabled);
    var paused = false;
    var current = null; // { track, ctx, stop }
    var badge = null;

    function deliver(wav, start, end) {
        if (window.TelematCallTap && window.TelematCallTap.onSegment) {
            // Android: a JavaScript interface takes strings.
            window.TelematCallTap.onSegment(toBase64(wav), start, end);
        } else if (window.parent !== window) {
            window.parent.postMessage({ telemat: "call-audio", wav: wav, start: start, end: end }, location.origin, [wav]);
        }
    }

    function toBase64(buffer) {
        var bytes = new Uint8Array(buffer);
        var s = "";
        for (var i = 0; i < bytes.length; i += 0x8000) s += String.fromCharCode.apply(null, bytes.subarray(i, i + 0x8000));
        return btoa(s);
    }

    function wavOf(samples) {
        var buffer = new ArrayBuffer(44 + samples.length * 2);
        var v = new DataView(buffer);
        function str(o, s) { for (var i = 0; i < s.length; i++) v.setUint8(o + i, s.charCodeAt(i)); }
        str(0, "RIFF"); v.setUint32(4, 36 + samples.length * 2, true); str(8, "WAVE");
        str(12, "fmt "); v.setUint32(16, 16, true); v.setUint16(20, 1, true); v.setUint16(22, 1, true);
        v.setUint32(24, RATE, true); v.setUint32(28, RATE * 2, true); v.setUint16(32, 2, true); v.setUint16(34, 16, true);
        str(36, "data"); v.setUint32(40, samples.length * 2, true);
        for (var i = 0; i < samples.length; i++) {
            var x = Math.max(-1, Math.min(1, samples[i]));
            v.setInt16(44 + i * 2, x < 0 ? x * 0x8000 : x * 0x7fff, true);
        }
        return buffer;
    }

    function listen(track) {
        if (current && current.track === track) return;
        if (current) current.stop();
        var ctx = new (window.AudioContext || window.webkitAudioContext)();
        var source = ctx.createMediaStreamSource(new MediaStream([track]));
        var node = ctx.createScriptProcessor(4096, 1, 1);
        var ratio = ctx.sampleRate / RATE;
        var chunkMs = (4096 / ctx.sampleRate) * 1000;
        // The noise floor follows the quietest recent chunks; speech is well above it.
        var floor = 0.003;
        var preroll = [];
        var speech = null; // { chunks, start, voicedMs, silentMs }

        node.onaudioprocess = function (e) {
            var input = e.inputBuffer.getChannelData(0);
            var n = Math.floor(input.length / ratio);
            var chunk = new Float32Array(n);
            var energy = 0;
            for (var i = 0; i < n; i++) {
                var x = input[Math.floor(i * ratio)];
                chunk[i] = x;
                energy += x * x;
            }
            var rms = Math.sqrt(energy / Math.max(n, 1));
            floor = rms < floor ? rms : floor * 0.999 + rms * 0.001;
            var voiced = !paused && enabled && track.enabled && track.readyState === "live" && rms > Math.max(floor * 3, 0.01);
            var now = Date.now();

            if (!speech) {
                preroll.push(chunk);
                while (preroll.length * chunkMs > PREROLL_MS) preroll.shift();
                if (voiced) {
                    speech = { chunks: preroll.slice(), start: now - preroll.length * chunkMs, voicedMs: 0, silentMs: 0 };
                    preroll = [];
                }
                return;
            }
            speech.chunks.push(chunk);
            if (voiced) {
                speech.voicedMs += chunkMs;
                speech.silentMs = 0;
            } else {
                speech.silentMs += chunkMs;
            }
            var length = speech.chunks.length * chunkMs;
            if (speech.silentMs >= SILENCE_MS || length >= MAX_MS || paused || !enabled) {
                var done = speech;
                speech = null;
                if (done.voicedMs < MIN_SPEECH_MS || paused || !enabled) return;
                var total = 0;
                done.chunks.forEach(function (c) { total += c.length; });
                var samples = new Float32Array(total);
                var offset = 0;
                done.chunks.forEach(function (c) { samples.set(c, offset); offset += c.length; });
                deliver(wavOf(samples), Math.round(done.start), now);
            }
        };
        source.connect(node);
        // A ScriptProcessor only runs when connected; its output is silence.
        node.connect(ctx.destination);
        if (ctx.state === "suspended") {
            var resume = function () { ctx.resume(); };
            document.addEventListener("click", resume, { once: true });
            document.addEventListener("touchend", resume, { once: true });
        }
        track.addEventListener("ended", function () { if (current && current.track === track) current.stop(); });
        current = {
            track: track,
            ctx: ctx,
            stop: function () {
                node.disconnect();
                source.disconnect();
                ctx.close();
                current = null;
                showBadge();
            },
        };
        showBadge();
    }

    function showBadge() {
        if (!document.body) return;
        if (!badge) {
            badge = document.createElement("button");
            badge.type = "button";
            badge.setAttribute("style",
                "position:fixed;left:50%;transform:translateX(-50%);top:max(8px,env(safe-area-inset-top));z-index:2147483647;" +
                "padding:6px 12px;border:none;border-radius:999px;font:600 12px/1.3 system-ui,sans-serif;" +
                "background:rgba(0,0,0,.72);color:#fff;cursor:pointer");
            badge.addEventListener("click", function () {
                paused = !paused;
                showBadge();
            });
            document.body.appendChild(badge);
        }
        var on = enabled && current;
        badge.style.display = on ? "block" : "none";
        badge.textContent = paused
            ? "⏸ Transcription paused · tap to resume"
            : "● Transcribing your voice on Telemat's server · tap to pause";
        badge.title = "Your voice goes to Telemat's server, unencrypted there, to be turned into text for the chat.";
    }

    var devices = navigator.mediaDevices;
    if (devices && devices.getUserMedia) {
        var getUserMedia = devices.getUserMedia.bind(devices);
        devices.getUserMedia = function (constraints) {
            return getUserMedia(constraints).then(function (stream) {
                var audio = stream.getAudioTracks()[0];
                if (audio) {
                    try { listen(audio); } catch (e) { console.warn("Telemat call transcription:", e); }
                }
                return stream;
            });
        };
    }

    window.addEventListener("message", function (e) {
        if (e.origin !== location.origin || !e.data || e.data.telemat !== "call-transcription") return;
        enabled = !!e.data.enabled;
        showBadge();
    });
    document.addEventListener("DOMContentLoaded", showBadge);
})();
