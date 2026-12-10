"""MAYANK's voice is always in one of five states, and says which: listening, thinking, speaking, stopped, or off.
Checked against the page and the app: each state is read from something actually happening (a recognizer running,
a spoken question in flight, a reply playing, an ending just now), never from a timer pretending; the dock names it,
the talk button wears it (its own icon and ring), and it is announced once per change for anyone not watching; the
"stopped" moment says the microphone is off only once it really is closed; and Escape ends what the microphone chip
says it ends."""
import re
from pathlib import Path

DASH = Path(__file__).resolve().parents[1] / "src" / "pcim" / "dashboard"
HTML = (DASH / "mayank.html").read_text()
APP = (DASH / "mayank-app.js").read_text()


def fn(name):
    """The source of one top-level function of the app, up to the next top-level declaration."""
    start = APP.index(f"function {name}(")
    m = re.compile(r"^(?:async function|function|const|let|//) ", re.M).search(APP, APP.index("\n", start) + 1)
    return APP[start:m.start()]


def test_each_state_is_read_from_something_happening():
    vs = fn("voiceState")
    assert 'if (TALK.on) return TALK.phase === "thinking" || TALK.phase === "speaking" ? TALK.phase : "listening";' in vs
    assert 'if (listening) return "listening";' in vs                 # one spoken search: its recognizer is running
    assert 'if (VS.asked > 0) return "thinking";' in vs               # a spoken question is with ALTER
    assert 'if (S.speaking) return "speaking";' in vs                 # an utterance between its start and its end
    assert 'return now - VS.stoppedAt < STOPPED_MS ? "stopped" : "off";' in vs
    ask = APP[APP.index("async function askMayank("):APP.index("// ---", APP.index("async function askMayank("))]
    assert "S.inflight++; if (spoken) VS.asked++;" in ask and "finally { S.inflight--; if (spoken) VS.asked--; }" in ask


def test_the_dock_names_the_state_and_the_button_wears_it():
    d = fn("dock")
    for line in ('off: ["Talk to MAYANK", "Click, or press K"]', 'thinking: ["Thinking", "Asking through ALTER"]',
                 '["Listening", "Say “stop talking” to end"]', '["Listening", "Say a search or a question"]',
                 '["Speaking", "Talk over me to interrupt"]', '["Speaking", "Esc to stop it"]'):
        assert line in d, line
    assert '$("#cmd").dataset.voice = st;' in d
    assert '"End the conversation (K)" : "Talk to MAYANK (K)"' in d
    for icon in ("mic", "dots", "spk", "micoff"):                    # one icon per state; off and listening share the mic
        assert f'<svg class="ic {icon}"' in HTML, icon
    for state in ("listening", "thinking", "speaking", "stopped"):         # a look of its own (listening and speaking share the fill)
        assert re.search(rf'#cmd\[data-voice="{state}"\] #talkbtn\s*[{{,]', HTML), state
        assert f'#cmd[data-voice="{state}"] #talkbtn::before' in HTML, state       # and a ring of its own
    assert "animation: voiceturn" in HTML and "@keyframes voiceturn" in HTML      # thinking turns
    assert "var(--out, 0)" in HTML                                    # speaking follows MAYANK's own voice
    reduced = HTML[HTML.index("@media (prefers-reduced-motion: reduce)"):]
    assert '#cmd[data-voice="thinking"] #talkbtn::before { border: 1.5px dashed' in reduced[:reduced.index("\n}")]


def test_speaking_follows_a_real_signal_and_the_frame_catches_every_change():
    tick = fn("embodyTick")
    assert "const out = S.speaking ? (NV.src ? NV.level : S.wordBeat) : 0;" in tick   # measured loudness, or word beats
    assert "if (VOICE_OK && voiceState(now) !== VS.state) dock();" in tick
    assert "R.pulseWave(0, 0.8); S.wordBeat = 1;" in APP            # a word boundary the engine reported


def test_it_is_announced_once_per_change():
    assert '<div id="voicestate" class="sr" role="status" aria-live="polite"></div>' in HTML
    d = fn("dock")
    assert 'if (said !== VS.said) { VS.said = said; if (said && live) live.textContent = said; }' in d


def test_stopped_says_the_microphone_is_off_only_once_it_is():
    d = fn("dock")
    assert "micOff = !MIC.stream && !MIC.opening" in d
    assert 'stopped: ["Stopped", VS.why || (micOff ? "Microphone off" : "Closing the microphone…")]' in d
    assert 'micOff ? " The microphone is off." : ""' in d
    end = fn("endTalk")                                              # the microphone closes before the dock renders
    assert end.index("voiceStopped(why); syncMic();") > end.index("TALK.on = false;") and "setPhase(" not in end
    assert "voiceStopped(); syncMic(); };" in APP                    # one spoken search ending, too


def test_escape_ends_what_the_microphone_chip_says_it_ends():
    assert '$("#micwhy").textContent = TALK.on ? " · K or Esc to end" : "";' in APP
    esc = APP[APP.index('  else if (e.key === "Escape") { if (TALK.on) endTalk();'):]
    esc = esc[:esc.index("\n")]
    assert esc.index("if (TALK.on) endTalk(); else if (listening) listening.abort();") < esc.index("stopSpeech();")
    assert 'if (ev.error !== "aborted") toast(`Voice: ${ev.error}`);' in APP        # the person's own Escape is not an error
