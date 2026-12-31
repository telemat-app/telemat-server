// Telemat's part of a call: runs inside Element Call's page (web: injected into widgets/element-call/index.html by
// rebrand.sh; Android: added as a document-start script of the call's WebView), so calls look and work the same in both.
// A small bar at the top of the call shows whether it's recorded and transcribed, and its menu has the rest: reading
// along, a summary afterwards, a screenshot, inviting people, and how all that is set up.
//
// - Transcription: listens to the user's own microphone track, the one the call sends, so muting in the call mutes it
//   here too; cuts it into utterances and hands each one, as 16 kHz WAV, to the app, which sends it to the homeserver's
//   speech-to-text and shares the text in the room (telemat-server docs/FORMAT.md, app.telemat.call.transcript). Off
//   until the user turns it on ("Transcribe on Telemat's server").
// - Recording: made here, on this device, of what the call shows and plays, so the call stays end-to-end encrypted.
//   Handed to the app piece by piece, which tells the chat about it and sends or saves it.
// - Android's WebView can't capture the screen: the app does, and this makes its pictures the call's screen share.
//
// The page and the app talk in messages, {telemat: "call-…"}: the app says how things are with "call-state" (every
// second and on changes); the page posts to its parent window (web) or to window.TelematCallTap (Android, binary as base64).
(function () {
    if (window.__telematCallTapLoaded) return;
    window.__telematCallTapLoaded = true;

    var android = window.TelematCallTap;

    var RATE = 16000;
    // An utterance ends after this much silence, and is cut at this length.
    var SILENCE_MS = 1200;
    var MAX_MS = 30000;
    var MIN_SPEECH_MS = 400;
    // Audio kept from before the voice starts, so its first syllable isn't lost.
    var PREROLL_MS = 300;

    var FPS = 15;
    var VIDEO_BITS = 600000;
    var AUDIO_BITS = 64000;
    // How often the recording is handed to the app: what's lost if the call's page dies.
    var SLICE_MS = 2000;

    // What the app last said; see docs/FORMAT.md for the settings among it.
    var state = {
        transcription: false, languages: [], languageNames: [], summary: null, summaryAsk: true, lines: [], pending: 0,
        failed: false, recording: null, recorders: [], maxUpload: 0, canInvite: false,
    };
    var paused = false;
    var current = null; // { track, ctx, stop }
    var speaking = false;

    // ---- Talking to the app

    function toBase64(buffer) {
        var bytes = new Uint8Array(buffer);
        var s = "";
        for (var i = 0; i < bytes.length; i += 0x8000) s += String.fromCharCode.apply(null, bytes.subarray(i, i + 0x8000));
        return btoa(s);
    }

    function post(message, buffer) {
        if (android) {
            if (!android.onMessage) return;
            android.onMessage(JSON.stringify(message), buffer ? toBase64(buffer) : "");
        } else if (window.parent !== window) {
            if (buffer) message.data = buffer;
            window.parent.postMessage(message, location.origin, buffer ? [buffer] : []);
        }
    }

    function change(key, value) {
        post({ telemat: "call-set", key: key, value: value });
    }

    window.addEventListener("message", function (e) {
        if (e.data instanceof ArrayBuffer) {
            // Android: a picture of the screen.
            if (android) drawScreen(e.data);
            return;
        }
        if (e.origin !== location.origin || !e.data) return;
        if (e.data.telemat === "call-state") {
            for (var key in e.data) if (key in state) state[key] = e.data[key];
            render();
        } else if (e.data.telemat === "call-screen") {
            onScreen(e.data.state);
        } else if (e.data.telemat === "call-note") {
            note(e.data.text);
        }
    });

    // ---- The user's own voice, in utterances

    function deliver(wav, start, end) {
        if (android) {
            android.onSegment(toBase64(wav), start, end);
        } else if (window.parent !== window) {
            window.parent.postMessage({ telemat: "call-audio", wav: wav, start: start, end: end }, location.origin, [wav]);
        }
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
            var on = state.transcription && !paused;
            var voiced = on && track.enabled && track.readyState === "live" && rms > Math.max(floor * 3, 0.01);
            var now = Date.now();

            if (!speech) {
                preroll.push(chunk);
                while (preroll.length * chunkMs > PREROLL_MS) preroll.shift();
                if (voiced) {
                    speech = { chunks: preroll.slice(), start: now - preroll.length * chunkMs, voicedMs: 0, silentMs: 0 };
                    preroll = [];
                    setSpeaking(true);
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
            if (speech.silentMs >= SILENCE_MS || length >= MAX_MS || !on) {
                var done = speech;
                speech = null;
                setSpeaking(false);
                if (done.voicedMs < MIN_SPEECH_MS || !on) return;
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
            stop: function () {
                node.disconnect();
                source.disconnect();
                ctx.close();
                current = null;
                setSpeaking(false);
                render();
            },
        };
        render();
    }

    function setSpeaking(value) {
        if (speaking === value) return;
        speaking = value;
        render();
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

    // ---- What the call shows, drawn again: for recordings and screenshots

    function tiles() {
        var seen = {};
        return Array.prototype.map.call(document.querySelectorAll('[data-testid="videoTile"]'), function (tile) {
            var rect = tile.getBoundingClientRect();
            var name = tile.querySelector('[data-testid="name_tag"]');
            var video = tile.querySelector("video");
            var track = video && video.srcObject && video.srcObject.getVideoTracks()[0];
            var live = track && video.videoWidth > 0 && tile.getAttribute("data-video-enabled") !== "false";
            return {
                rect: rect, name: name ? name.textContent : "", video: live ? video : null,
                fit: tile.getAttribute("data-video-fit") || "cover", id: live ? track.id : null,
            };
        }).filter(function (t) {
            // Those scrolled out of sight have no place in the picture; a tile fading into another place is there twice.
            if (t.rect.width < 20 || t.rect.height < 20) return false;
            if (t.rect.bottom <= 0 || t.rect.right <= 0 || t.rect.top >= innerHeight || t.rect.left >= innerWidth) return false;
            if (t.id && seen[t.id]) return false;
            if (t.id) seen[t.id] = true;
            return true;
        });
    }

    function drawCall(canvas) {
        var g = canvas.getContext("2d");
        g.fillStyle = "#101317";
        g.fillRect(0, 0, canvas.width, canvas.height);
        var all = tiles();
        if (!all.length) return;
        var left = Math.min.apply(null, all.map(function (t) { return t.rect.left; }));
        var top = Math.min.apply(null, all.map(function (t) { return t.rect.top; }));
        var right = Math.max.apply(null, all.map(function (t) { return t.rect.right; }));
        var bottom = Math.max.apply(null, all.map(function (t) { return t.rect.bottom; }));
        var scale = Math.min(canvas.width / (right - left), canvas.height / (bottom - top));
        var dx = (canvas.width - (right - left) * scale) / 2;
        var dy = (canvas.height - (bottom - top) * scale) / 2;
        all.forEach(function (t) {
            var x = dx + (t.rect.left - left) * scale, y = dy + (t.rect.top - top) * scale;
            var w = t.rect.width * scale, h = t.rect.height * scale;
            g.save();
            g.beginPath();
            g.rect(x, y, w, h);
            g.clip();
            g.fillStyle = "#1f242b";
            g.fillRect(x, y, w, h);
            if (t.video) {
                var vw = t.video.videoWidth, vh = t.video.videoHeight;
                var k = t.fit === "contain" ? Math.min(w / vw, h / vh) : Math.max(w / vw, h / vh);
                g.drawImage(t.video, x + (w - vw * k) / 2, y + (h - vh * k) / 2, vw * k, vh * k);
            } else {
                var r = Math.min(w, h) * 0.2;
                g.fillStyle = "#3b4350";
                g.beginPath();
                g.arc(x + w / 2, y + h / 2, r, 0, 2 * Math.PI);
                g.fill();
                g.fillStyle = "#fff";
                g.textAlign = "center";
                g.textBaseline = "middle";
                g.font = "600 " + Math.round(r) + "px system-ui, sans-serif";
                g.fillText((Array.from(t.name.trim())[0] || "?").toUpperCase(), x + w / 2, y + h / 2);
            }
            if (t.name) {
                g.font = "500 " + Math.round(canvas.height / 40) + "px system-ui, sans-serif";
                g.textAlign = "left";
                g.textBaseline = "alphabetic";
                g.shadowColor = "#000";
                g.shadowBlur = 6;
                g.fillStyle = "#fff";
                g.fillText(t.name, x + canvas.height / 50, y + h - canvas.height / 50);
            }
            g.restore();
        });
    }

    function callCanvas(long) {
        var canvas = document.createElement("canvas");
        var short = Math.round((long * 9) / 16);
        canvas.width = innerWidth >= innerHeight ? long : short;
        canvas.height = innerWidth >= innerHeight ? short : long;
        return canvas;
    }

    // ---- Recording

    var recorder = null; // while recording: { startedAt, stop }

    function mimeOf(picture) {
        var types = picture
            ? ["video/mp4;codecs=avc1.42E01F,mp4a.40.2", "video/webm;codecs=vp8,opus", "video/webm", "video/mp4"]
            : ["audio/mp4;codecs=mp4a.40.2", "audio/webm;codecs=opus", "audio/webm", "audio/mp4"];
        return types.filter(function (t) { return MediaRecorder.isTypeSupported(t); })[0];
    }

    // Timers of a page in the background are slowed down, those of a worker aren't.
    function every(ms, tick) {
        try {
            var url = URL.createObjectURL(new Blob(["setInterval(function(){postMessage(0)}," + ms + ")"], { type: "text/javascript" }));
            var worker = new Worker(url);
            worker.onmessage = tick;
            return function () { worker.terminate(); URL.revokeObjectURL(url); };
        } catch (e) {
            var timer = setInterval(tick, ms);
            return function () { clearInterval(timer); };
        }
    }

    function startRecording() {
        if (recorder || !state.recording) return;
        var picture = state.recording.picture !== false;
        var mime = window.MediaRecorder && mimeOf(picture);
        if (!mime) return note("This device can't record calls");

        var ctx = new (window.AudioContext || window.webkitAudioContext)();
        ctx.resume();
        var mix = ctx.createMediaStreamDestination();
        var connected = new Map();
        // The others' sound is in the page's players; people come and go, and the microphone can be changed.
        function connectSound() {
            var tracks = new Set();
            document.querySelectorAll("audio, video").forEach(function (el) {
                if (!el.srcObject || !el.srcObject.getAudioTracks) return;
                el.srcObject.getAudioTracks().forEach(function (t) { tracks.add(t); });
            });
            if (current) tracks.add(current.track);
            connected.forEach(function (node, track) {
                if (tracks.has(track) && track.readyState === "live") return;
                node.disconnect();
                connected.delete(track);
            });
            tracks.forEach(function (track) {
                if (connected.has(track) || track.readyState !== "live") return;
                var node = ctx.createMediaStreamSource(new MediaStream([track]));
                node.connect(mix);
                connected.set(track, node);
            });
        }
        connectSound();

        var out = new MediaStream(mix.stream.getAudioTracks());
        var canvas = null, videoStream = null, videoTrack = null;
        if (picture) {
            canvas = callCanvas(1280);
            drawCall(canvas);
            videoStream = canvas.captureStream(0);
            videoTrack = videoStream.getVideoTracks()[0];
            out.addTrack(videoTrack);
        }
        var ticks = 0;
        var stopTicking = every(picture ? 1000 / FPS : 1000, function () {
            if (canvas) {
                drawCall(canvas);
                (videoTrack.requestFrame ? videoTrack : videoStream).requestFrame();
            }
            if (ticks++ % (picture ? FPS : 1) === 0) connectSound();
        });

        var startedAt = Date.now();
        var part = 0;
        var sending = Promise.resolve();
        var media = null;
        var finished = false;

        // A new file each time the last one reaches what the homeserver takes.
        function startPart() {
            var number = part++;
            var size = 0;
            var partStart = Date.now();
            var full = false;
            var mine = new MediaRecorder(out, { mimeType: mime, videoBitsPerSecond: VIDEO_BITS, audioBitsPerSecond: AUDIO_BITS });
            media = mine;
            mine.ondataavailable = function (e) {
                if (!e.data.size) return;
                size += e.data.size;
                sending = sending.then(function () { return e.data.arrayBuffer(); }).then(function (data) {
                    post({ telemat: "call-recording", event: "data", part: number }, data);
                });
                if (!full && !finished && state.recording.to === "chat" && state.maxUpload && size > state.maxUpload * 0.9) {
                    full = true;
                    mine.stop();
                    startPart();
                }
            };
            mine.onstop = function () {
                var duration = Date.now() - partStart;
                sending = sending.then(function () {
                    post({ telemat: "call-recording", event: "part", part: number, duration: duration });
                    if (finished) post({ telemat: "call-recording", event: "stop" });
                });
            };
            mine.start(SLICE_MS);
        }

        post({
            telemat: "call-recording", event: "start", mime: mime.split(";")[0], picture: picture, to: state.recording.to,
            width: canvas ? canvas.width : 0, height: canvas ? canvas.height : 0,
        });
        try {
            startPart();
        } catch (e) {
            stopTicking();
            ctx.close();
            post({ telemat: "call-recording", event: "cancel" });
            console.warn("Telemat call recording:", e);
            return note("Couldn't start recording");
        }
        recorder = {
            startedAt: startedAt,
            stop: function () {
                if (finished) return;
                finished = true;
                recorder = null;
                media.stop();
                stopTicking();
                setTimeout(function () { ctx.close(); }, 1000);
                note(state.recording.to === "chat" ? "Recording stopped. It's on its way to the chat." : "Recording stopped. Saving it on this device.");
                render();
            },
        };
        note("Recording. Everyone in the chat is told.");
        render();
    }

    // Leaving takes the page away: the end of the recording is handed over before.
    document.addEventListener("click", function (e) {
        var leave = e.target && e.target.closest && e.target.closest('[data-testid="incall_leave"]');
        if (leave && recorder) recorder.stop();
    }, true);
    window.addEventListener("pagehide", function () { if (recorder) recorder.stop(); });

    // ---- Android's screen share

    var screenShare = null; // { canvas, g, track, resolve, reject }

    if (android && android.onMessage && devices && !devices.getDisplayMedia) {
        // Element Call offers sharing the screen where this exists.
        devices.getDisplayMedia = function () {
            if (screenShare) return Promise.reject(new DOMException("Already sharing", "InvalidStateError"));
            return new Promise(function (resolve, reject) {
                screenShare = { resolve: resolve, reject: reject };
                post({ telemat: "call-screen", event: "start" });
            });
        };
    }

    function drawScreen(jpeg) {
        var share = screenShare;
        if (!share) return;
        createImageBitmap(new Blob([jpeg], { type: "image/jpeg" })).then(function (image) {
            if (screenShare !== share) return;
            if (!share.canvas) {
                share.canvas = document.createElement("canvas");
                share.g = share.canvas.getContext("2d");
            }
            if (share.canvas.width !== image.width || share.canvas.height !== image.height) {
                share.canvas.width = image.width;
                share.canvas.height = image.height;
            }
            share.g.drawImage(image, 0, 0);
            image.close();
            if (share.track) return;
            var stream = share.canvas.captureStream(FPS);
            share.track = stream.getVideoTracks()[0];
            var stop = share.track.stop.bind(share.track);
            share.track.stop = function () {
                stop();
                if (screenShare !== share) return;
                screenShare = null;
                post({ telemat: "call-screen", event: "stop" });
            };
            share.resolve(stream);
        });
    }

    /** The app said no (the user did), or the sharing ended outside the call. */
    function onScreen(what) {
        var share = screenShare;
        if (!share || what !== "ended") return;
        screenShare = null;
        if (share.track) {
            share.track.stop();
            share.track.dispatchEvent(new Event("ended"));
        } else {
            share.reject(new DOMException("Permission denied", "NotAllowedError"));
        }
    }

    // ---- The bar and its menu

    var STYLE =
        ":host{all:initial}*{box-sizing:border-box;font-family:Inter,system-ui,sans-serif}" +
        ".wrap{position:fixed;left:0;right:0;z-index:2147483000;display:flex;flex-direction:column;align-items:center;gap:8px;pointer-events:none;padding:0 8px}" +
        ".bar,.panel,.note,.shot{pointer-events:auto;background:rgba(23,26,31,.92);color:#fff;box-shadow:0 2px 12px rgba(0,0,0,.35)}" +
        ".bar{display:flex;align-items:center;border-radius:999px;padding:4px;gap:2px;max-width:100%}" +
        "button{border:none;background:none;color:inherit;font-size:14px;line-height:20px;cursor:pointer;text-align:start;-webkit-tap-highlight-color:transparent}" +
        "button:focus-visible{outline:2px solid #7fb3ff;outline-offset:-2px}" +
        ".bar button{display:flex;align-items:center;gap:8px;height:36px;padding:0 12px;border-radius:999px;font-weight:600;font-size:13px;white-space:nowrap;min-width:0}" +
        "@media(hover:hover){.bar button:hover,.row:hover,.link:hover{background:rgba(255,255,255,.1)}}" +
        ".bar .rec.on{background:#d51928}.bar .dots{padding:0 10px}" +
        ".dot{width:10px;height:10px;border-radius:50%;background:#ff5a5f;flex:none}.on .dot{background:#fff;border-radius:2px}" +
        ".blink{animation:b 1.6s infinite}@keyframes b{50%{opacity:.3}}" +
        ".wave{display:flex;align-items:center;gap:2px;height:14px;flex:none}.wave i{width:3px;height:4px;border-radius:2px;background:#7fd6a4}" +
        ".wave.live i{animation:w .8s infinite ease-in-out}.wave.live i:nth-child(2){animation-delay:.15s}.wave.live i:nth-child(3){animation-delay:.3s}@keyframes w{50%{height:14px}}" +
        ".wave.off i{background:#8d97a5}.wave.bad i{background:#ffb454}" +
        "@media(prefers-reduced-motion:reduce){.blink,.wave.live i{animation:none}.wave.live i{height:12px}}" +
        ".panel{width:min(360px,100%);border-radius:16px;padding:8px;overflow:auto;overscroll-behavior:contain}" +
        ".row{display:flex;width:100%;align-items:center;gap:12px;padding:10px 12px;border-radius:10px;min-height:44px}" +
        ".row span{flex:1;min-width:0}.row b,.head b{display:block;font-weight:600;font-size:14px;line-height:20px}" +
        "small,p{display:block;margin:0;color:#b3bcc8;font-size:12px;line-height:17px;font-weight:400}" +
        "p{padding:4px 12px 8px;font-size:13px;line-height:19px}p b{color:#fff}" +
        ".sw{flex:none;width:36px;height:22px;border-radius:11px;background:#5b6572;position:relative}" +
        ".sw:after{content:'';position:absolute;left:3px;top:3px;width:16px;height:16px;border-radius:50%;background:#fff;transition:left .15s}" +
        "[aria-checked=true] .sw{background:#2f8f5b}[aria-checked=true] .sw:after{left:17px}" +
        ".more{color:#8d97a5;flex:none;font-size:18px}" +
        ".head{display:flex;align-items:center;gap:4px;padding:2px 4px 6px}.head button{width:36px;height:36px;border-radius:50%;text-align:center;font-size:20px}" +
        ".choice{display:flex;gap:8px;padding:4px 12px 12px}.choice button{flex:1;padding:8px;border-radius:10px;border:1px solid #4a5360;text-align:center;font-size:13px}" +
        ".choice button[aria-pressed=true],.chips button[aria-pressed=true]{background:#fff;color:#171a1f;border-color:#fff;font-weight:600}" +
        ".chips{display:flex;flex-wrap:wrap;gap:6px;padding:4px 12px 12px}.chips button{padding:6px 12px;border-radius:999px;border:1px solid #4a5360;font-size:13px}" +
        ".label{padding:6px 12px 2px;font-size:12px;color:#b3bcc8;font-weight:600}" +
        ".go{display:block;width:calc(100% - 24px);margin:4px 12px 8px;padding:10px;border-radius:999px;text-align:center;font-weight:600;background:#fff;color:#171a1f}" +
        ".go.red{background:#d51928;color:#fff}" +
        ".lines{padding:0 12px 8px;font-size:14px;line-height:20px}.lines div{margin-bottom:8px;overflow-wrap:anywhere}.lines b{font-size:12px;color:#9fc4ff;display:block}" +
        ".note{border-radius:10px;padding:8px 14px;font-size:13px;line-height:18px;max-width:360px}" +
        ".shot{border-radius:14px;padding:8px;width:min(300px,100%)}.shot img{display:block;width:100%;border-radius:8px}.shot div{display:flex;gap:4px;margin-top:6px}" +
        ".link{flex:1 1 auto;white-space:nowrap;padding:8px;border-radius:8px;text-align:center;font-weight:600;font-size:13px}" +
        ".tiny .bar{padding:2px}.tiny .bar button{height:24px;padding:0 8px;font-size:11px}";

    var host = null, root = null;
    var page = null; // which page of the menu is open
    var shown = "";
    var noteText = "", noteTimer = 0;
    var shot = null; // { url, data }

    function esc(s) {
        return String(s).replace(/[&<>"]/g, function (c) { return { "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;" }[c]; });
    }

    function note(text) {
        noteText = text;
        clearTimeout(noteTimer);
        noteTimer = setTimeout(function () { noteText = ""; render(); }, 5000);
        render();
    }

    function clock(ms) {
        var s = Math.max(0, Math.floor(ms / 1000));
        var h = Math.floor(s / 3600), m = Math.floor(s / 60) % 60;
        return (h ? h + ":" + String(m).padStart(2, "0") : m) + ":" + String(s % 60).padStart(2, "0");
    }

    /** What the transcription is doing: [short, long, look of the wave]. */
    function transcription() {
        var count = state.lines.length;
        var soFar = count ? " · " + count + (count === 1 ? " line" : " lines") + " so far" : "";
        if (!state.transcription) return ["", "What you say is written down and shared in the chat", "off"];
        if (paused) return ["Paused", "Paused: what you say isn't sent" + soFar, "off"];
        if (!current || !current.track.enabled) return ["Muted", "Goes on when your microphone is on" + soFar, "off"];
        if (state.failed) return ["Not working", "Your last words couldn't be written down" + soFar, "bad"];
        if (speaking) return ["Listening", "Listening to you" + soFar, "live"];
        if (state.pending) return ["Writing…", "Writing down what you said" + soFar, "live"];
        return ["Transcribing", "On: writes down what you say" + soFar, ""];
    }

    function row(act, title, sub, on) {
        var sw = on === undefined ? '<i class="more">›</i>' : on === null ? "" : '<i class="sw"></i>';
        return '<button class="row" data-act="' + act + '"' + (typeof on === "boolean" ? ' role="switch" aria-checked="' + on + '"' : "") +
            "><span><b>" + esc(title) + "</b>" + (sub ? "<small>" + esc(sub) + "</small>" : "") + "</span>" + sw + "</button>";
    }

    function head(title) {
        return '<div class="head"><button data-act="menu" aria-label="Back">‹</button><b>' + esc(title) + "</b></div>";
    }

    function choice(key, options, value) {
        return '<div class="choice" role="group">' + options.map(function (o) {
            return '<button data-act="' + key + ":" + o[0] + '" aria-pressed="' + (value === o[0]) + '">' + esc(o[1]) + "</button>";
        }).join("") + "</div>";
    }

    function recordingChoices() {
        var r = state.recording;
        return '<div class="label">What to record</div>' +
            choice("picture", [["yes", "Picture and sound"], ["no", "Sound only"]], r.picture === false ? "no" : "yes") +
            '<div class="label">When it ends</div>' +
            choice("to", [["chat", "Send to this chat"], ["device", "Save on this device"]], r.to);
    }

    function languageList() {
        return state.languages.map(function (code) {
            var found = state.languageNames.filter(function (l) { return l[0] === code; })[0];
            return found ? found[1] : code;
        }).join(", ") || "Any";
    }

    var PAGES = {
        menu: function () {
            return row("transcription", "Transcription", transcription()[1], state.transcription && !paused) +
                (state.lines.length ? row("read", "Read along", state.lines[state.lines.length - 1].text.slice(0, 60)) : "") +
                (state.summary === null ? "" : row("summary", "Summary after the call", "In the chat, with the transcript", state.summary && state.transcription)) +
                row("shot", "Take a screenshot", "", null) +
                (state.canInvite ? row("invite", "Invite people", "", null) : "") +
                (state.recording ? row("recording", "Recording", (state.recording.picture === false ? "Sound only" : "Picture and sound") +
                    (state.recording.to === "chat" ? ", sent to this chat" : ", saved on this device")) : "") +
                row("languages", "Languages you speak", languageList());
        },
        read: function () {
            return head("What's been said") + '<div class="lines">' + state.lines.map(function (l) {
                return "<div><b>" + esc(l.name) + "</b>" + esc(l.text) + "</div>";
            }).join("") + "</div><p>People are written down once they turn on transcription themselves.</p>";
        },
        recording: function () {
            return head("Recording") + recordingChoices() +
                "<p>It's made on this device; the call stays end-to-end encrypted. Everyone in the chat is told when you record.</p>";
        },
        record: function () {
            return head("Record this call") + recordingChoices() +
                "<p>Everyone in the chat is told. Next time, recording starts with one tap.</p>" +
                '<button class="go red" data-act="start">Start recording</button>';
        },
        languages: function () {
            return head("Languages you speak") + "<p>You're written down in the likeliest of these. None picked: any language.</p>" +
                '<div class="chips">' + state.languageNames.map(function (l) {
                    return '<button data-act="language:' + l[0] + '" aria-pressed="' + (state.languages.indexOf(l[0]) >= 0) + '">' + esc(l[1]) + "</button>";
                }).join("") + "</div>";
        },
        askTranscription: function () {
            return head("Transcribe on the server?") +
                "<p>What you say goes to Telemat's server to be turned into text. There it's <b>not end-to-end encrypted</b>. The server doesn't keep it.</p>" +
                "<p>The text goes into the chat encrypted; after the call, the whole conversation is posted there. This also covers voice and video messages in encrypted chats.</p>" +
                '<button class="go" data-act="allowTranscription">Turn on</button>';
        },
        askSummary: function () {
            return head("Sum up on the server?") +
                "<p>After the call, its transcript goes to Telemat's server, where a language model sums it up. There it's <b>not end-to-end encrypted</b>. The server doesn't keep it, and no other company gets it.</p>" +
                "<p>" + (state.transcription ? "" : "This turns on transcription too: what you say goes to the server to be turned into text. ") +
                "It also lets you translate messages and catch up on chats.</p>" +
                '<button class="go" data-act="allowSummary">Turn on</button>';
        },
    };

    var ACTIONS = {
        dots: function () { page = page ? null : "menu"; },
        menu: function () { page = "menu"; },
        rec: function () {
            if (recorder) recorder.stop();
            else if (state.recording && state.recording.known) startRecording();
            else page = page === "record" ? null : "record";
        },
        start: function () {
            state.recording.known = true;
            change("call_recording", { picture: state.recording.picture !== false, to: state.recording.to });
            page = null;
            startRecording();
        },
        picture: function (v) { setRecording({ picture: v === "yes" }); },
        to: function (v) { setRecording({ to: v }); },
        status: function () { page = page ? null : state.lines.length ? "read" : "menu"; },
        transcription: function () {
            if (!state.transcription) page = "askTranscription";
            // Off for this call only: the setting stays.
            else paused = !paused;
        },
        allowTranscription: function () {
            state.transcription = true;
            paused = false;
            change("server_transcription", true);
            page = "menu";
        },
        summary: function () {
            var on = !(state.summary && state.transcription);
            if (on && (state.summaryAsk || !state.transcription)) page = "askSummary";
            else {
                state.summary = on;
                change("call_summary", on);
            }
        },
        allowSummary: function () {
            if (!state.transcription) change("server_transcription", true);
            state.transcription = true;
            state.summary = true;
            state.summaryAsk = false;
            paused = false;
            change("server_assistant", true);
            change("call_summary", true);
            page = "menu";
        },
        language: function (code) {
            var i = state.languages.indexOf(code);
            state.languages = i < 0 ? state.languages.concat(code) : state.languages.filter(function (c) { return c !== code; });
            change("transcription_languages", state.languages);
        },
        invite: function () {
            page = null;
            post({ telemat: "call-invite" });
        },
        shot: function () {
            page = null;
            var canvas = callCanvas(1920);
            drawCall(canvas);
            canvas.toBlob(function (blob) {
                if (!blob) return note("Couldn't take the screenshot");
                blob.arrayBuffer().then(function (data) {
                    closeShot();
                    shot = { url: URL.createObjectURL(blob), data: data, width: canvas.width, height: canvas.height };
                    render();
                });
            }, "image/jpeg", 0.92);
        },
        shotChat: function () { sendShot("chat"); },
        shotDevice: function () { sendShot("device"); },
        shotClose: closeShot,
    };
    ["read", "recording", "languages"].forEach(function (p) { ACTIONS[p] = function () { page = p; }; });

    function setRecording(values) {
        // While it records, they're for the next time.
        state.recording = Object.assign({}, state.recording, values);
        // Until the first recording starts, they're only being picked.
        if (state.recording.known) change("call_recording", { picture: state.recording.picture !== false, to: state.recording.to });
        else picked = values && Object.assign(picked || {}, values);
    }
    var picked = null;

    function sendShot(to) {
        post({ telemat: "call-screenshot", to: to, width: shot.width, height: shot.height }, shot.data);
        closeShot();
        note(to === "chat" ? "The screenshot is in the chat" : "Screenshot saved");
    }

    function closeShot() {
        if (shot) URL.revokeObjectURL(shot.url);
        shot = null;
    }

    var pressed = false;

    // Element Call's own buttons with the one for the screen don't fit on a narrow phone. Its class names end with a
    // hash that changes with its version.
    var FOOTER_STYLE = "@media (max-width: 430px) {" +
        "[class*='_footer_'] { padding-left: 8px !important; padding-right: 8px !important; }" +
        "[class*='_footer_'] > [class*='_buttons_'] { gap: 8px !important; }" +
        // Element Call leaves out sharing the screen on the narrowest phones; with these gaps it fits.
        "[class*='_shareScreen_'] { display: flex !important; }" +
        "}";

    function mount() {
        var footerStyle = document.createElement("style");
        footerStyle.textContent = FOOTER_STYLE;
        document.head.appendChild(footerStyle);
        host = document.createElement("telemat-call-bar");
        root = host.attachShadow({ mode: "open" });
        root.innerHTML = "<style>" + STYLE + '</style><div class="wrap"></div>';
        // Element Call shows and hides its controls on touches, and has keys of its own.
        ["click", "pointerdown", "pointerup", "touchstart", "touchend", "keydown", "keyup"].forEach(function (type) {
            host.addEventListener(type, function (e) { e.stopPropagation(); });
        });
        root.addEventListener("click", function (e) {
            var button = e.target.closest("[data-act]");
            if (!button) return;
            var act = button.getAttribute("data-act").split(":");
            pressed = false;
            ACTIONS[act[0]](act[1]);
            render();
        });
        // Before Element Call, which shrinks the call on Escape; Android's Back button arrives as Escape too.
        var closing = false;
        window.addEventListener("keydown", function (e) {
            if (e.key !== "Escape" || !page) return;
            closing = true;
            e.stopImmediatePropagation();
            page = null;
            render();
        }, true);
        window.addEventListener("keyup", function (e) {
            if (e.key !== "Escape" || !closing) return;
            closing = false;
            e.stopImmediatePropagation();
        }, true);
        // Redrawn under the finger, a button wouldn't get its click.
        host.addEventListener("pointerdown", function () { pressed = true; });
        ["pointerup", "pointercancel"].forEach(function (type) {
            window.addEventListener(type, function () { setTimeout(function () { pressed = false; }, 50); }, true);
        });
        document.addEventListener("pointerdown", function (e) {
            if (!page || e.composedPath().indexOf(host) >= 0) return;
            page = null;
            render();
        }, true);
        document.body.appendChild(host);
    }

    function render() {
        if (!document.body) return;
        // Not in the lobby, nor after leaving.
        var inCall = !!document.querySelector('[data-testid="incall_leave"], [data-testid="videoTile"]') && !!current;
        var tiny = innerWidth < 300 || innerHeight < 300;
        if (picked && state.recording && !state.recording.known) state.recording = Object.assign({}, state.recording, picked);
        var html = "";
        if (inCall || recorder) {
            var t = transcription();
            var others = state.recorders.length ? state.recorders.join(", ") + (state.recorders.length > 1 ? " are recording" : " is recording") : "";
            html = '<div class="bar">';
            if (tiny) {
                html += recorder ? '<button class="rec on" data-act="rec" aria-label="Stop recording"><i class="dot"></i>' + clock(Date.now() - recorder.startedAt) + "</button>" : "";
                html += others ? '<button data-act="dots" aria-label="' + esc(others) + '"><i class="dot blink"></i></button>' : "";
                html += state.transcription ? '<button data-act="dots" aria-label="' + esc(t[1]) + '"><i class="wave ' + t[2] + '"><i></i><i></i><i></i></i></button>' : "";
                if (html === '<div class="bar">') html = "";
                else html += "</div>";
            } else {
                if (recorder) html += '<button class="rec on" data-act="rec" aria-label="Stop recording" title="Stop recording"><i class="dot"></i>' + clock(Date.now() - recorder.startedAt) + "</button>";
                else if (others) html += '<button data-act="dots"><i class="dot blink"></i>' + esc(others) + "</button>";
                else if (state.recording) html += '<button class="rec" data-act="rec" title="Record this call"><i class="dot"></i>Record</button>';
                if (state.transcription) html += '<button data-act="status" title="' + esc(t[1]) + '"><i class="wave ' + t[2] + '"><i></i><i></i><i></i></i>' + t[0] + "</button>";
                html += '<button class="dots" data-act="dots" aria-label="Recording, transcription and more" aria-expanded="' + !!page + '">•••</button></div>';
                if (page) html += '<div class="panel" role="dialog" aria-label="Call tools">' + PAGES[page]() + "</div>";
                else if (shot) html += '<div class="shot"><img alt="Screenshot" src="' + shot.url + '"><div><button class="link" data-act="shotChat">Send to chat</button><button class="link" data-act="shotDevice">Save</button><button class="link" data-act="shotClose">Delete</button></div></div>';
                else if (noteText) html += '<div class="note" role="status">' + esc(noteText) + "</div>";
            }
        }
        if (!html && !host) return;
        if (!host) mount();
        if (!host.isConnected) document.body.appendChild(host);
        var wrap = root.querySelector(".wrap");
        // Under Element Call's own bar on phones, if it has one.
        var header = document.querySelector("header");
        var under = header ? header.getBoundingClientRect() : null;
        var top = Math.round((under && under.height > 0 && under.bottom > 0 && under.top < 60 ? under.bottom : 0) + (tiny ? 4 : 12));
        wrap.style.top = "max(" + top + "px, env(safe-area-inset-top))";
        wrap.className = tiny ? "wrap tiny" : "wrap";
        if (html !== shown && !pressed) {
            shown = html;
            var panel = root.querySelector(".panel");
            var scrolled = panel && panel.getAttribute("data-page") === page ? panel.scrollTop : null;
            var atEnd = panel && panel.scrollHeight - panel.scrollTop - panel.clientHeight < 30;
            var focused = root.activeElement && root.activeElement.getAttribute("data-act");
            wrap.innerHTML = html;
            panel = root.querySelector(".panel");
            if (panel) {
                panel.setAttribute("data-page", page);
                panel.style.maxHeight = "calc(100vh - " + (top + 60) + "px)";
                // The newest words, unless the user scrolled up to older ones.
                panel.scrollTop = page === "read" && (scrolled === null || atEnd) ? panel.scrollHeight : scrolled || 0;
            }
            if (focused) {
                var again = root.querySelector('[data-act="' + focused + '"]');
                if (again) again.focus({ preventScroll: true });
            }
        }
    }

    // The time of the recording, and Element Call's page changing around the bar.
    setInterval(render, 1000);
    window.addEventListener("resize", render);
})();
