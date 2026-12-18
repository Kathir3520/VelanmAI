"""Compare Tamil speech engines on real recorded Tamil (Google FLEURS ta_in test clips in tests/voice/fleurs/).

    .venv/bin/python -m backend.scripts.compare_asr conformer      # one engine per run (keeps memory low)
    .venv/bin/python -m backend.scripts.compare_asr whisper_ta
    .venv/bin/python -m backend.scripts.compare_asr mlx_whisper
    .venv/bin/python -m backend.scripts.compare_asr --report        # writes tests/voice/MODEL_COMPARE.md

Each clip goes through the same clean-up as the app (16 kHz mono, loudnorm, silero-vad), then the engine.
WER = word error rate, CER = character error rate (lower is better), after removing punctuation.
"""
import json, re, sys, time, unicodedata
from pathlib import Path
import soundfile as sf

ROOT = Path(__file__).resolve().parents[2]
CLIPS = ROOT / "tests" / "voice" / "fleurs"
FARM = ROOT / "tests" / "voice" / "farm"
OUT = ROOT / "tests" / "voice" / "results"


def norm(t: str) -> str:
    t = unicodedata.normalize("NFC", t or "").lower()
    t = re.sub(r"[^\w\s\u0B80-\u0BFF]", " ", t)
    return re.sub(r"\s+", " ", t).strip()


def edits(a, b):
    prev = list(range(len(b) + 1))
    for i, x in enumerate(a, 1):
        cur = [i]
        for j, y in enumerate(b, 1):
            cur.append(min(prev[j] + 1, cur[j - 1] + 1, prev[j - 1] + (x != y)))
        prev = cur
    return prev[-1]


def wer(ref, hyp):
    r, h = norm(ref).split(), norm(hyp).split()
    return edits(r, h), len(r)


def cer(ref, hyp):
    r, h = norm(ref).replace(" ", ""), norm(hyp).replace(" ", "")
    return edits(list(r), list(h)), len(r)


def refs():
    out = {}
    for line in (CLIPS / "test.tsv").read_text(encoding="utf-8").splitlines():
        p = line.split("\t")
        if len(p) > 3:
            out[p[1]] = p[3] or p[2]
    farm = FARM / "labels.tsv"
    if farm.exists():
        for line in farm.read_text(encoding="utf-8").splitlines():
            f, t = line.split("\t", 1)
            out["farm/" + f] = t
    return out


def run_engine(engine):
    from backend.app.ai import audio, stt
    R = refs()
    files = [(f, f.name) for f in sorted(CLIPS.glob("*.wav")) if f.name in R]
    files += [(f, "farm/" + f.name) for f in sorted(FARM.glob("*.wav")) if "farm/" + f.name in R]
    wav0, _ = audio.prepare(files[0][0].read_bytes())
    t = time.time(); stt.run(engine, wav0, "ta"); load_s = time.time() - t  # load + first run (not counted)
    rows = []
    for f, key in files:
        dur = sf.info(str(f)).duration
        wav, info = audio.prepare(f.read_bytes())
        t = time.time()
        hyp = stt.run(engine, wav, "ta")
        secs = time.time() - t
        we, wn = wer(R[key], hyp); ce, cn = cer(R[key], hyp)
        rows.append({"clip": key, "dur": round(dur, 2), "speech_s": info["speech_s"], "secs": round(secs, 2), "we": we, "wn": wn, "ce": ce, "cn": cn,
                     "ref": R[key], "hyp": hyp})
        print(f"{key[:28]:28} {dur:5.1f}s → {secs:5.2f}s  WER {we}/{wn}  {hyp[:70]}", flush=True)
    OUT.mkdir(parents=True, exist_ok=True)
    (OUT / f"{engine}.json").write_text(json.dumps({"engine": engine, "load_s": round(load_s, 1), "rows": rows}, ensure_ascii=False, indent=1))
    summary(engine, rows)


def agg(rows):
    if not rows:
        return None
    return {"n": len(rows), "wer": 100 * sum(r["we"] for r in rows) / sum(r["wn"] for r in rows),
            "cer": 100 * sum(r["ce"] for r in rows) / sum(r["cn"] for r in rows),
            "per10": 10 * sum(r["secs"] for r in rows) / sum(r["dur"] for r in rows), "max": max(r["secs"] for r in rows),
            "med10": sorted(10 * r["secs"] / r["dur"] for r in rows)[len(rows) // 2],
            "avg_dur": sum(r["dur"] for r in rows) / len(rows)}


def summary(engine, rows):
    for name, rs in (("FLEURS", [r for r in rows if not r["clip"].startswith("farm/")]), ("farm", [r for r in rows if r["clip"].startswith("farm/")])):
        a = agg(rs)
        if a:
            print(f"{engine} {name}: n={a['n']} WER {a['wer']:.1f}%  CER {a['cer']:.1f}%  {a['per10']:.2f} s per 10 s of audio on average, median {a['med10']:.2f} s (slowest clip {a['max']:.1f} s)")


if __name__ == "__main__":
    if sys.argv[1:] == ["--report"]:
        from backend.scripts.compare_report import write
        write()
    else:
        run_engine(sys.argv[1])
