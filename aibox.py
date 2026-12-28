#!/usr/bin/env python3
"""AI Box: press the button and talk. DeepSeek Harness teaches from your own lectures, one small step at a time.

  venv/bin/python aibox.py             run the box (it starts by itself when switched on)
  venv/bin/python aibox.py key         save your FreeLLMAPI key and connect DeepSeek Harness
  venv/bin/python aibox.py check       show what is ready and what is missing
  venv/bin/python aibox.py sound       record three seconds and play them back
  venv/bin/python aibox.py button      wait for one press of the button
  venv/bin/python aibox.py chat        the same conversation, by typing

Press the button while it speaks: it stops and listens. Hold it for five seconds: the box switches itself off.
"""
import fcntl
import getpass
import io
import json
import os
import queue
import random
import re
import signal
import subprocess
import sys
import threading
import time
import urllib.error
import urllib.request
import uuid
import wave
from pathlib import Path

HERE = Path(__file__).resolve().parent
API = "http://127.0.0.1:3001/v1"                       # FreeLLMAPI on this box
KEYFILE = Path.home() / ".dsh" / ".env"                # DeepSeek Harness keeps the key here
RATE = 16000
TURN = "\n\n(बोलकर बातचीत: AGENTS.md के नियम। एक बार में एक ही हिस्सा, ज़्यादा से ज़्यादा पाँच छोटे वाक्य, फिर रुको।)"
WAITING = ("हम्म, एक सेकंड।", "रुको, देखता हूँ।", "हाँ, एक मिनट।")
LONGEST = 9                                            # sentences in one turn; the rest waits for your "haan"


def settings():
    lines = (HERE / "settings.txt").read_text(encoding="utf-8").splitlines()
    return dict(line.split("=", 1) for line in lines if "=" in line)


def saved_key():
    text = KEYFILE.read_text(encoding="utf-8") if KEYFILE.exists() else ""
    m = re.search(r"^FREELLMAPI_API_KEY=[\"']?([^\"'\n]+)", text, re.M)
    return m[1] if m else ""


# ---------- microphone and speaker ----------
def cards(tool):
    """[(card, device, description)] from 'arecord -l' or 'aplay -l'."""
    out = subprocess.run([tool, "-l"], capture_output=True, text=True, env={**os.environ, "LC_ALL": "C"}).stdout
    return [(m[1], m[2], m[0]) for m in re.finditer(r"^card \d+: (\S+) .*?device (\d+): .*$", out, re.M)]


def microphone():
    if settings()["MIC"] != "auto":
        return settings()["MIC"]
    found = sorted(cards("arecord"), key=lambda c: "usb" not in c[2].lower())
    if not found:
        raise RuntimeError("No microphone found. Plug in the USB mic (arecord -l must show it).")
    return f"plughw:CARD={found[0][0]},DEV={found[0][1]}"


def speaker():
    """The TV on the HDMI port next to the power port, else the other HDMI port, else the headphone socket."""
    if settings()["SPEAKER"] != "auto":
        return settings()["SPEAKER"]
    names = [c[0] for c in cards("aplay")]
    connected = {p.parent.name[-1] for p in Path("/sys/class/drm").glob("card*-HDMI-A-*/status")
                 if p.read_text().strip() == "connected"}
    for n in ("1", "2"):
        if n in connected and f"vc4hdmi{int(n) - 1}" in names:
            return f"sysdefault:CARD=vc4hdmi{int(n) - 1}"
    names = [n for n in names if not n.startswith("vc4hdmi")] or names
    if not names:
        raise RuntimeError("No speaker found. Connect the TV to the HDMI port next to the power port.")
    return f"sysdefault:CARD={names[0]}"


def listen(longest=15, patience=8, stop=None):
    """Records one sentence: starts when you speak, ends when you are silent. None if nobody spoke."""
    import numpy as np
    import sherpa_onnx as so
    c = so.VadModelConfig()
    c.silero_vad.model, c.sample_rate = str(HERE / "voice" / "silero_vad.onnx"), RATE
    c.silero_vad.min_silence_duration, c.silero_vad.max_speech_duration = 0.9, longest
    vad = so.VoiceActivityDetector(c, buffer_size_in_seconds=60)
    mic = subprocess.Popen(["arecord", "-q", "-D", microphone(), "-t", "raw", "-f", "S16_LE", "-c", "1", "-r", str(RATE)],
                           stdout=subprocess.PIPE)
    try:
        for n in range(int((patience + longest) * RATE / 512)):
            raw = mic.stdout.read(1024)
            if len(raw) < 1024:
                raise RuntimeError("The microphone stopped. Try: venv/bin/python aibox.py sound")
            if stop and stop.is_set():
                return None
            vad.accept_waveform(np.frombuffer(raw, np.int16).astype(np.float32) / 32768)
            if not vad.empty():
                return (np.array(vad.front.samples) * 32767).astype(np.int16).tobytes()
            if n * 512 > patience * RATE and not vad.is_speech_detected():
                return None
        vad.flush()
        return None if vad.empty() else (np.array(vad.front.samples) * 32767).astype(np.int16).tobytes()
    finally:
        mic.kill()
        mic.wait()


class Voice:
    """Hindi voice, made inside the box. Speaks the first sentence while the next one is being made."""

    def __init__(self):
        import sherpa_onnx as so
        folder = HERE / "voice" / "vits-piper-hi_IN-rohan-medium"
        c = so.OfflineTtsConfig()
        c.model.vits.model, c.model.vits.tokens = str(next(folder.glob("*.onnx"))), str(folder / "tokens.txt")
        c.model.vits.data_dir, c.model.num_threads = str(folder / "espeak-ng-data"), 3
        self.tts = so.OfflineTts(c)

    def make(self, text):
        import numpy as np
        a = self.tts.generate(text, sid=0, speed=1.0)
        return (np.clip(a.samples, -1, 1) * 32000).astype(np.int16).tobytes()

    def say(self, text, stop=None):
        """Returns False if the button stopped it. self.heard is then the sentence it was cut in."""
        parts, self.heard, rate = sentences(text), "", self.tts.sample_rate
        quiet, ready, cut = b"\0\0" * (rate // 10), queue.Queue(), threading.Event()
        ready.put(("", quiet * 7))  # a TV swallows the first half second

        def make_all():
            for p in parts:
                if cut.is_set():  # nobody will hear the rest
                    return
                ready.put((p, self.make(p)))
            ready.put(("".join(parts[-1:]), None))

        threading.Thread(target=make_all, daemon=True).start()
        tv = subprocess.Popen(["aplay", "-q", "-D", speaker(), "-t", "raw", "-f", "S16_LE", "-c", "1", "-r", str(rate)],
                              stdin=subprocess.PIPE)
        fcntl.fcntl(tv.stdin, fcntl.F_SETPIPE_SZ, 8192)  # never far ahead of the TV, so the button cuts at once
        try:
            while True:
                try:
                    self.heard, sound = ready.get(timeout=0.08)
                except queue.Empty:
                    sound = quiet
                if sound is None:
                    break
                for i in range(0, len(sound), len(quiet)):
                    if stop and stop.is_set():
                        return False
                    tv.stdin.write(sound[i:i + len(quiet)])
                    tv.stdin.flush()
            tv.stdin.close()
            while tv.poll() is None:  # the last words are still on their way to the TV
                if stop and stop.is_set():
                    return False
                time.sleep(0.05)
            return tv.returncode == 0
        except BrokenPipeError:
            raise RuntimeError("The speaker does not answer. Try: venv/bin/python aibox.py sound") from None
        finally:
            cut.set()
            tv.kill()
            tv.wait()


def sentences(text):
    return [s.strip() for s in re.split(r"(?<=[।?!])\s*|(?<=\.)\s+|\n+", plain(text)) if s.strip()]


def beep():
    import numpy as np
    t = np.arange(int(0.15 * RATE)) / RATE
    tone = (9000 * np.sin(2 * np.pi * 880 * t) * np.hanning(len(t))).astype(np.int16).tobytes()
    play(b"\0\0" * (RATE // 2) + tone)


def play(sound, rate=RATE):
    subprocess.run(["aplay", "-q", "-D", speaker(), "-t", "raw", "-f", "S16_LE", "-c", "1", "-r", str(rate)],
                   input=sound, check=True, timeout=15)


def plain(text):
    """Takes away marks that sound odd when spoken."""
    text = re.sub(r"[*_`#>|]+", " ", text)
    return re.sub(r"[ \t]+", " ", re.sub(r"(?m)^\s*(?:[-•]|\d+[.)])\s+", "", text)).strip()


# ---------- voice input ----------
def to_text(sound):
    """Your question, as text. Only what you say after pressing the button is sent."""
    wav, mark = io.BytesIO(), uuid.uuid4().hex
    with wave.open(wav, "wb") as w:
        w.setnchannels(1), w.setsampwidth(2), w.setframerate(RATE), w.writeframes(sound)
    fields = {"model": "auto", "language": "hi", "response_format": "json"}
    body = "".join(f'--{mark}\r\nContent-Disposition: form-data; name="{k}"\r\n\r\n{v}\r\n' for k, v in fields.items())
    body += f'--{mark}\r\nContent-Disposition: form-data; name="file"; filename="question.wav"\r\nContent-Type: audio/wav\r\n\r\n'
    req = urllib.request.Request(API + "/audio/transcriptions", body.encode() + wav.getvalue() + f"\r\n--{mark}--\r\n".encode(),
                                 {"Authorization": f"Bearer {saved_key()}", "Content-Type": f"multipart/form-data; boundary={mark}"})
    try:
        with urllib.request.urlopen(req, timeout=40) as r:
            return json.load(r).get("text", "").strip()
    except urllib.error.HTTPError as e:
        raise RuntimeError(f"Voice input failed ({e.code}). Add a free key with speech to text, for example Groq.") from None


# ---------- DeepSeek Harness ----------
class Teacher:
    """DeepSeek Harness, working inside the course folder. It may read the files, never change them."""

    def __init__(self):
        self.session, self.last, self.lecture, self.unheard = None, 0, "", ""

    def ask(self, question, stop=None, waiting=None):
        """One turn of the conversation. waiting() is called when the answer takes longer than a teacher would think."""
        if self.unheard:
            question, self.unheard = f"(तुम्हारी पिछली बात मैंने सिर्फ़ यहाँ तक सुनी: \"{self.unheard}\")\n{question}", ""
        cmd = ["dsh", "headless", "--json", "--permission-mode", "read-only", "--approval-policy", "never"]
        if self.session and time.time() - self.last < 900:  # so "samajh nahi aaya" goes on from the last answer
            cmd += ["--session-id", self.session]
        p = subprocess.Popen(cmd + ["-"], cwd=settings()["COURSE"], stdin=subprocess.PIPE, stdout=subprocess.PIPE,
                             stderr=subprocess.PIPE, text=True, encoding="utf-8")
        out = []
        reader = threading.Thread(target=lambda: out.extend(p.communicate(question + TURN)), daemon=True)
        reader.start()
        end, say_at = time.time() + 240, [time.time() + (6 if "--session-id" in cmd else 2.5), time.time() + 25]
        while reader.is_alive():
            reader.join(0.1)
            if waiting and say_at and time.time() > say_at[0]:
                say_at.pop(0)
                waiting()
            if time.time() > end or (stop and stop.is_set()):
                p.terminate()  # it closes the conversation properly, so the next question goes on from here
                reader.join(6)
                if reader.is_alive():
                    p.kill()
                    self.session = None
                elif m := re.search(r'"sessionId":\s*"([^"]+)"', out[0]):
                    self.session, self.last = m[1], time.time()
                return None
        events = [json.loads(x) for x in out[0].splitlines() if x.startswith("{")]
        final = next((e for e in reversed(events) if e.get("type") == "final"), {})
        if p.returncode or not final.get("text"):
            self.session = None
            raise RuntimeError("DeepSeek Harness gave no answer. " + (out[1].strip()[-300:] or str(final)[:300]))
        self.session, self.last = final.get("sessionId"), time.time()
        opened = re.findall(r"([^/\"\\]+)/([^/\"\\]+)\.md", "\n".join(json.dumps(e, ensure_ascii=False) for e in events if "tool" in e.get("type", "")))
        if opened:
            self.lecture = "  ›  ".join(opened[-1])
        parts = sentences(final["text"])
        if len(parts) > LONGEST + 2:  # never a speech: stop here, go on when you say "haan"
            parts = parts[:LONGEST - 1]
            self.unheard = parts[-1]
            parts.append("इतना समझ आया? आगे बढ़ूँ?")
        return " ".join(parts)


# ---------- picture on the TV ----------
def show(answer="", question="", lecture=""):
    """Writes the talk on the TV. Without a screen nothing happens, the box only speaks."""
    try:
        from PIL import Image, ImageDraw, ImageFont
        info = Path("/sys/class/graphics/fb0")
        w, h = map(int, (info / "virtual_size").read_text().split(","))
        bits, line = int((info / "bits_per_pixel").read_text()), int((info / "stride").read_text())
        im = Image.new("RGB", (w, h), "#0b1420")
        d = ImageDraw.Draw(im)
        file = subprocess.run(["fc-match", "-f", "%{file}", "sans:lang=hi"], capture_output=True, text=True).stdout

        def write(text, y, size, colour):
            font, row, rows = ImageFont.truetype(file, size), "", []
            for word in text.split():
                if row and d.textlength(row + " " + word, font) > w * 0.84:
                    rows, row = rows + [row], word
                else:
                    row = (row + " " + word).strip()
            for r in rows + [row]:
                d.text((w * 0.08, y), r, colour, font)
                y += size * 1.55
            return y

        y = write(lecture, h * 0.08, h // 30, "#ffd34d") + h * 0.02
        y = write(question, y, h // 26, "#8fb4d8") + h * 0.03
        write(answer, y, h // (15 if len(answer) < 260 else 20), "#ffffff")
        if bits == 16:
            import numpy as np
            a = np.asarray(im).astype(np.uint16)
            px = ((a[..., 0] >> 3) << 11 | (a[..., 1] >> 2) << 5 | a[..., 2] >> 3).tobytes()
        else:
            px = im.convert("RGBA").tobytes("raw", "BGRA")
        n = w * bits // 8
        with open("/dev/fb0", "wb") as f:
            f.write(b"".join(px[i * n:(i + 1) * n].ljust(line, b"\0") for i in range(h)))
    except Exception:
        pass


# ---------- commands ----------
def talk(voice, teacher, pressed, off):
    """One conversation: goes on without the button for as long as the teacher asks and you answer."""
    first = True
    while not off.is_set():
        beep()
        show("बोलो, मैं सुन रहा हूँ।")
        sound = listen(patience=8 if first else 12, stop=off)
        pressed.clear()
        question = to_text(sound) if sound and not off.is_set() else ""
        if off.is_set():
            return None
        if not question:
            show("बटन दबाओ और पूछो।")
            return voice.say("कुछ सुनाई नहीं दिया। बटन दबाकर फिर बोलो।", pressed) if first else None
        print("\nYou:", question)
        show("...", question)
        start = time.time()
        answer = teacher.ask(question, pressed, lambda: voice.say(random.choice(WAITING), pressed))
        if answer:
            print(f"Teacher ({time.time() - start:.0f} s, {teacher.lecture}):", answer)
            show(answer, question, teacher.lecture)
            if voice.say(answer, pressed) is False and pressed.is_set():
                teacher.unheard = voice.heard  # the teacher learns how far you listened
        if pressed.is_set():  # you pressed while it was thinking or speaking: it stops and listens
            pressed.clear()
        elif not answer or not answer.rstrip().endswith("?"):
            return None
        first = False


def run():
    from gpiozero import Button
    alone()
    pressed, off, goodbye = threading.Event(), threading.Event(), []

    def switch_off():
        """Runs beside everything else, so it works while the box waits, listens, thinks or speaks."""
        off.set()
        pressed.set()
        show("बंद हो रहा हूँ।")
        for _ in range(10):  # the speaker is free as soon as the last sentence is cut
            try:
                play(goodbye[0], voice.tts.sample_rate)
                break
            except Exception:
                time.sleep(0.5)
        if subprocess.run(["sudo", "-n", "/usr/bin/systemctl", "poweroff"]).returncode:
            print("Problem: the box may not switch itself off. Run install.sh again.")
            show("बंद नहीं हुआ। install.sh फिर से चलाओ।")
            off.clear()

    button = Button(int(settings()["BUTTON"]), bounce_time=0.05, hold_time=5)
    button.when_pressed, button.when_held = pressed.set, switch_off
    voice, teacher = Voice(), Teacher()
    goodbye.append(b"\0\0" * (voice.tts.sample_rate // 2) + voice.make("बंद हो रहा हूँ।"))
    show("बटन दबाओ और पूछो।")
    voice.say("मैं तैयार हूँ। बटन दबाओ और पूछो।", off)
    print("Ready. Press the button and ask.")
    while True:
        pressed.wait()
        pressed.clear()
        try:
            talk(voice, teacher, pressed, off)
        except Exception as e:  # the box must never stop because of one bad question
            print("Problem:", e)
            try:
                voice.say("अभी जवाब नहीं आ पाया। इंटरनेट देखो और फिर पूछो।", pressed)
            except Exception as e:
                print("Problem:", e)


def alone(test=False):
    """Only one program can hold the button and the mic. For a test the running box steps aside, then it comes back by itself."""
    if test:
        pid = int(subprocess.run(["systemctl", "show", "-p", "MainPID", "--value", "aibox"], capture_output=True, text=True).stdout or 0)
        if pid:
            print("The box steps aside for this test.", flush=True)
            os.kill(pid, signal.SIGTERM)
            time.sleep(1)
    fcntl.flock(os.open(HERE, os.O_RDONLY), fcntl.LOCK_EX)


def key():
    k = re.sub(r"\s", "", getpass.getpass("Paste your FreeLLMAPI key (it stays hidden) and press Enter: "))
    if not re.fullmatch(r"[A-Za-z0-9._-]{12,}", k):
        sys.exit("That does not look like a key. Nothing was saved.")
    try:
        urllib.request.urlopen(urllib.request.Request(API + "/models", headers={"Authorization": f"Bearer {k}"}), timeout=15).close()
    except urllib.error.HTTPError:
        sys.exit("FreeLLMAPI does not know this key. Copy it again from the top of the Keys page.")
    subprocess.run(["npx", "-y", "freellmapi", "setup-dsh", "--url", API.removesuffix("/v1")], check=True,
                   env={**os.environ, "FREELLMAPI_API_KEY": k})
    print("Saved." if saved_key() == k else "The key was not saved. Run this again.")


def check():
    s, good = settings(), True

    def line(ok, name, fix):
        nonlocal good
        good = good and bool(ok)
        print(("OK       " if ok else "MISSING  ") + name + ("" if ok else f"   -> {fix}"))

    def works(f):
        try:
            return f()
        except Exception as e:
            print("   ", e)

    course = Path(s["COURSE"])
    lectures = [p for p in course.rglob("*.md") if p.parent != course]
    line(lectures, f"{len(lectures)} lectures in {course}", "copy the course folder here")
    line((course / "AGENTS.md").exists(), "DeepSeek Harness knows how to teach (AGENTS.md)", "give it prompt 3")
    line(works(microphone), "microphone", "plug in the USB mic")
    line(works(speaker), "speaker", "connect the TV")
    line(saved_key(), "FreeLLMAPI key", "venv/bin/python aibox.py key")
    words = works(lambda: to_text(resample(Voice(), "लेक्चर दो में क्या पढ़ाया गया है?")))
    line(words, f"voice output and voice input (heard: {words})", "add a free key with speech to text, for example Groq")
    answer = works(lambda: Teacher().ask("सिर्फ़ 'ठीक है' बोलो, कोई फ़ाइल मत खोलो।"))
    line(answer, f"DeepSeek Harness (said: {answer})", "add free keys on the Keys page, then run: aibox.py key")
    print("\nEverything is ready." if good else "\nFix the lines marked MISSING and run this again.")


def resample(voice, text):
    import numpy as np
    a = np.frombuffer(voice.make(text), np.int16)
    return np.interp(np.arange(0, len(a), voice.tts.sample_rate / RATE), np.arange(len(a)), a).astype(np.int16).tobytes()


def sound():
    print("Microphone:", microphone(), "\nSpeaker:   ", speaker(), "\nSpeak now for three seconds...", flush=True)
    r = subprocess.run(["arecord", "-q", "-D", microphone(), "-t", "raw", "-f", "S16_LE", "-c", "1", "-r", str(RATE), "-d", "3"],
                       capture_output=True, check=True).stdout
    import numpy as np
    loud = np.abs(np.frombuffer(r, np.int16)).max() / 327.68
    print(f"Loudest sound: {loud:.0f} %" + ("  -> too quiet, is this the right microphone?" if loud < 3 else ""))
    play(b"\0\0" * (RATE // 2) + r)


def chat():
    teacher = Teacher()
    while question := input("\nYou: ").strip():
        print("Teacher:", teacher.ask(question), f"\n[{teacher.lecture}]")


def wait_button():
    from gpiozero import Button
    print("Press the button (20 seconds)...", flush=True)
    print("The button works." if Button(int(settings()["BUTTON"])).wait_for_press(20) else "No press seen. Power off, then check pin 11 and pin 9.")


if __name__ == "__main__":
    a = sys.argv[1:]
    todo = {"key": key, "check": check, "sound": sound, "button": wait_button, "chat": chat}
    os.chdir(HERE)  # the button library needs a folder it may write to
    if not a:
        run()
    elif a[0] in todo:
        if a[0] in ("check", "sound", "button"):
            alone(test=True)
        todo[a[0]]()
    else:
        print(__doc__)
