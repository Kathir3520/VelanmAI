"""Voice check through the REAL app path: headless Chrome plays a WAV file as its microphone, the Ask screen records it
(MediaRecorder → webm/opus), the backend converts + recognises it, and we read what appears in the input box.

    .venv/bin/python -m backend.scripts.voice_ui_check tests/voice/farm ta
    .venv/bin/python -m backend.scripts.voice_ui_check tests/voice/farm_en en

Needs both servers running (frontend 5173, backend 8000) and Google Chrome installed. Writes tests/voice/results/ui_<lang>.json.
"""
import asyncio, json, subprocess, sys, tempfile, time
from pathlib import Path
import httpx, soundfile as sf, websockets

CHROME = "/Applications/Google Chrome.app/Contents/MacOS/Google Chrome"
BASE = "http://localhost:5173"
ROOT = Path(__file__).resolve().parents[2]


async def one(wav: Path, lang: str, port=9334):
    prof = tempfile.mkdtemp(prefix="voiceprof")
    p = subprocess.Popen([CHROME, "--headless=new", f"--remote-debugging-port={port}", f"--user-data-dir={prof}", "--no-first-run",
                          "--use-fake-ui-for-media-stream", "--use-fake-device-for-media-stream",
                          f"--use-file-for-fake-audio-capture={wav}%noloop", "--autoplay-policy=no-user-gesture-required", "--disable-features=AudioServiceSandbox", "about:blank"],
                         stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    try:
        for _ in range(50):
            try:
                tabs = httpx.get(f"http://127.0.0.1:{port}/json").json(); break
            except Exception:
                time.sleep(0.2)
        ws_url = next(t["webSocketDebuggerUrl"] for t in tabs if t["type"] == "page")
        async with websockets.connect(ws_url, max_size=50_000_000) as ws:
            n = 0

            async def cmd(method, **params):
                nonlocal n; n += 1; i = n
                await ws.send(json.dumps({"id": i, "method": method, "params": params}))
                while True:
                    m = json.loads(await ws.recv())
                    if m.get("id") == i:
                        return m.get("result", {})

            async def js(expr):
                r = await cmd("Runtime.evaluate", expression=expr, returnByValue=True, awaitPromise=True)
                return (r.get("result") or {}).get("value")

            await cmd("Emulation.setDeviceMetricsOverride", width=390, height=844, deviceScaleFactor=1, mobile=True)
            await cmd("Page.navigate", url=BASE + "/language"); await asyncio.sleep(1.5)
            st = json.dumps({"state": {"language": lang, "muted": True, "webSpeech": False}, "version": 0})
            await js(f"localStorage.setItem('farm-app', {json.dumps(st)})")
            await cmd("Page.navigate", url=BASE + "/ask"); await asyncio.sleep(3)
            rect = await js("(() => { const b = [...document.querySelectorAll('button[aria-pressed]')].pop(); const r = b.getBoundingClientRect(); return [r.x + r.width/2, r.y + r.height/2] })()")

            async def tap():
                for t in ("mousePressed", "mouseReleased"):
                    await cmd("Input.dispatchMouseEvent", type=t, x=rect[0], y=rect[1], button="left", clickCount=1)
                    await asyncio.sleep(0.08)
            dur = sf.info(str(wav)).duration
            await tap()                     # tap = start listening
            await asyncio.sleep(0.6)
            status = await js("document.querySelector('[role=status]')?.textContent || ''")
            await asyncio.sleep(dur + 0.4)  # the "microphone" plays the file
            await tap()                     # tap again = stop and send
            t0 = time.time()
            text = ""
            while time.time() - t0 < 40:
                await asyncio.sleep(0.3)
                text = await js("document.querySelector('textarea')?.value || ''")
                err = await js("document.querySelector('[role=alert]')?.textContent || ''")
                if text or err:
                    break
            return {"text": text, "error": err, "listening_label": status, "wait_s": round(time.time() - t0, 1), "audio_s": round(dur, 1)}
    finally:
        p.terminate()


def main():
    folder, lang = Path(sys.argv[1]), sys.argv[2]
    sys.path.insert(0, str(ROOT))
    from backend.scripts.compare_asr import wer, cer
    labels = dict(line.split("\t", 1) for line in (folder / "labels.tsv").read_text(encoding="utf-8").splitlines())
    rows = []
    for f, ref in labels.items():
        r = asyncio.run(one((folder / f).resolve(), lang))
        we, wn = wer(ref, r["text"]); ce, cn = cer(ref, r["text"])
        rows.append({"clip": f, "ref": ref, **r, "we": we, "wn": wn, "ce": ce, "cn": cn})
        print(f"{f}  {r['audio_s']}s → text in box after {r['wait_s']}s  WER {we}/{wn}  heard: {r['text'] or r['error']}", flush=True)
    W = 100 * sum(r["we"] for r in rows) / sum(r["wn"] for r in rows)
    C = 100 * sum(r["ce"] for r in rows) / sum(r["cn"] for r in rows)
    print(f"\n{lang}: {len(rows)} clips through the browser UI — WER {W:.1f}%  CER {C:.1f}%  "
          f"exact {sum(r['we'] == 0 for r in rows)}/{len(rows)}  listening label shown: {rows[0]['listening_label']!r}")
    out = ROOT / "tests" / "voice" / "results"; out.mkdir(parents=True, exist_ok=True)
    (out / f"ui_{lang}.json").write_text(json.dumps({"wer": W, "cer": C, "rows": rows}, ensure_ascii=False, indent=1))


if __name__ == "__main__":
    main()
