"""Runs the 6-step demo script against the RUNNING backend and prints PASS/FAIL per step.

    .venv/bin/python -m backend.scripts.demo_check            # once
    .venv/bin/python -m backend.scripts.demo_check --times 2  # the Phase 9 check

WARNING: starts with POST /demo/reset (clears farm, chats, claims). Real models are used (Gemma, IndicConformer, MMS-TTS).
"""
import argparse, io, json, sys, time
import httpx
from PIL import Image, ImageDraw

BASE = "http://127.0.0.1:8000"
c = httpx.Client(base_url=BASE, timeout=180)


def ok(cond, msg):
    if not cond:
        raise AssertionError(msg)


def sse(resp):
    ev = None
    for line in resp.iter_lines():
        if line.startswith("event: "):
            ev = line[7:]
        elif line.startswith("data: ") and ev:
            yield ev, json.loads(line[6:])


TURNS = []


def ask_turn(path, body):
    evs = []
    t = time.time()
    with c.stream("POST", path, json=body) as r:
        ok(r.status_code == 200, f"{path} -> {r.status_code}")
        evs = list(sse(r))
    TURNS.append(round(time.time() - t, 1))
    ok(not [e for e in evs if e[0] == "error"], f"stream error: {[e for e in evs if e[0] == 'error']}")
    return evs


def text_of(evs):
    return "".join(d.get("text", "") for e, d in evs if e == "token")


def step1_new_farmer():
    c.post("/demo/reset").raise_for_status()
    c.post("/profile", json={"language": "ta", "district": "Thanjavur", "village": "Orathanadu"}).raise_for_status()
    opts = c.get("/farm/options").json()
    paddy = next(x for x in opts["crops"] if x["crop_id"] == "paddy")
    variety = paddy["varieties"][0]["variety"] if isinstance(paddy["varieties"][0], dict) else paddy["varieties"][0]
    fid = c.post("/farm/crops", json={"crop_id": "paddy", "variety": variety, "acres": 2, "water_source": "canal"}).json()["id"]
    suit = c.get(f"/farm/crops/{fid}/suitability").json()
    shop = c.get(f"/farm/crops/{fid}/shopping").json()
    c.post(f"/farm/crops/{fid}/start").raise_for_status()
    sch = c.get(f"/farm/crops/{fid}/schedule").json()
    level = suit.get("colour")
    items = shop.get("items") or shop.get("rows") or []
    ok(level, "no suitability level")
    ok(items, "empty shopping list")
    ok(not any((i.get("type") or i.get("kind")) in ("insecticide", "fungicide", "pesticide") for i in items), "pesticide in shopping list")
    ok(sch.get("tasks"), "no schedule tasks")
    return fid, f"suitability={level}, {len(items)} shopping items, {len(sch['tasks'])} tasks"


def step2_rain(fid):
    c.post("/demo/simulate-rain", json={"on": True}).raise_for_status()
    c.post("/demo/skip-to-day", json={"day": 21, "farm_crop_id": fid}).raise_for_status()
    for _ in range(30):   # Tamil audio is made in the background right after the alert
        red = [a for a in c.get("/alerts").json()["alerts"] if a["level"] == "red"]
        if red and red[0]["audio_ta"]:
            break
        time.sleep(1)
    ok(red, "no red alert after rain + day 21")
    ok(red[0]["audio_ta"], "red alert has no Tamil audio")
    a = c.get(red[0]["audio_ta"][0].replace("/api", "", 1))
    ok(a.status_code == 200 and len(a.content) > 1000, "alert audio not playable")
    return f"red: {red[0]['text']['ta'][:50]}…"


def step3_voice_dose():
    q = "இலை சுருட்டுப் புழுவுக்கு என்ன மருந்து எவ்வளவு அடிக்கணும்"
    tts = c.post("/speech/tts", json={"text": q, "lang": "ta"}).json()
    url = (tts.get("urls") or [tts.get("url")])[0]
    wav = c.get(url.replace("/api", "", 1)).content
    t0 = time.time()
    tr = c.post("/speech/transcribe", files={"audio": ("q.wav", wav, "audio/wav")}, data={"lang_hint": "ta"}).json()
    heard = tr["text"]
    t_stt = round(time.time() - t0, 1)
    TURNS.clear()
    cid = c.post("/ask/chats", json={"lang": "ta"}).json()["id"]
    evs = ask_turn(f"/ask/chats/{cid}/messages", {"text": heard, "spoke": True})
    asked = []
    for _ in range(5):
        qs = [d for e, d in evs if e == "question"]
        rb = [d for e, d in evs if e == "readback"]
        if rb:
            evs = ask_turn(f"/ask/readback/{rb[0]['message_id']}/confirm", {"ok": True})
            break
        ok(qs, f"no question/readback; said: {text_of(evs)[:120]}")
        asked.append(qs[0]["slot"])
        o = qs[0]["options"]
        ans = {"acres": "2", "tank": "16"}.get(qs[0]["slot"]) or (o[0]["value"] if o and isinstance(o[0], dict) else o[0] if o else "ஆம்")
        evs = ask_turn(f"/ask/chats/{cid}/messages", {"text": str(ans), "spoke": True})
    cards = [d for e, d in evs if e == "dose"]
    ok(rb, "no read-back before dose")
    ok(cards and cards[0]["cards"], "no dose card")
    ok([1 for e, d in evs if e == "sources" and d["sources"]], "no source")
    ok([1 for e, d in evs if e == "audio"], "no voice answer")
    card = cards[0]["cards"][0]
    ok(card.get("waiting_days") is not None, "no waiting period")
    return f"heard '{heard}', asked {asked}, card {card.get('chemical')} wait {card.get('waiting_days')} d (speech→text {t_stt}s, turns {TURNS} s)"


def leaf_jpeg():
    im = Image.new("RGB", (900, 700), (40, 120, 40))
    d = ImageDraw.Draw(im)
    for x in range(0, 900, 30):
        d.line([(x, 0), (x + 120, 700)], fill=(70, 160, 60), width=9)
        d.ellipse([x + 5, (x * 7) % 650, x + 22, (x * 7) % 650 + 30], fill=(170, 140, 60))
    b = io.BytesIO(); im.save(b, "JPEG", quality=92)
    return b.getvalue()


def step4_photo():
    up = c.post("/photos", files={"file": ("leaf.jpg", leaf_jpeg(), "image/jpeg")}, data={"purpose": "ask"}).json()
    ok(up["quality"]["ok"], f"photo rejected: {up.get('retake_text')}")
    cid = c.post("/ask/chats", json={"lang": "ta"}).json()["id"]
    evs = ask_turn(f"/ask/chats/{cid}/messages", {"text": "இந்த இலைக்கு என்ன நோய்?", "image_id": up["id"]})
    for _ in range(3):
        qs = [d for e, d in evs if e == "question"]
        if not qs:
            break
        o = qs[0]["options"]
        ans = {"age": "45"}.get(qs[0]["slot"]) or (o[0]["value"] if o and isinstance(o[0], dict) else "45")
        evs = ask_turn(f"/ask/chats/{cid}/messages", {"text": ans})
    m = [d for e, d in evs if e == "matches"]
    said = text_of(evs)
    final = m[0]["final"] if m else None
    ok(final or ("1551" in said or "அதிகாரி" in said or "அலுவலர்" in said), f"not final and no officer/1551 path: {said[:120]}")
    return f"final={final or 'not sure → officer/1551'} ({len(m[0]['photos']) if m else 0} reference photos; said: {said[:70]}…)"


def step5_claim():
    cid = c.post("/claims", json={"lang": "ta"}).json()["id"]
    v = c.post(f"/claims/{cid}/answer", json={"text": "நேத்து பெய்த கனமழையில என் ரெண்டு ஏக்கர் நெல் சாய்ஞ்சு போச்சு. ஊர் ஒரத்தநாடு."}).json()
    for ans in ["முருகன்", "123/4B", "ஆம்", "இல்லை", "ஆம்", "இல்லை"]:
        if v["status"] != "collecting":
            break
        v = c.post(f"/claims/{cid}/answer", json={"text": ans}).json()
    ok(v["status"] == "photos", f"claim still {v['status']}")
    for slot in ("field", "closeup", "corner", "other"):
        r = c.post(f"/claims/{cid}/photos", files={"file": ("p.jpg", leaf_jpeg(), "image/jpeg")}, data={"slot": slot}).json()
        ok(r["quality"]["ok"], f"{slot} photo rejected")
    rep = c.post(f"/claims/{cid}/report").json()
    ok(rep["acres"] == 2 and rep["crop"] == "paddy" and len(rep["photos"]) == 4, "report fields wrong")
    t = c.get(f"/claims/{cid}/tasks").json()
    ok(t["tasks"] and t["deadline"], "no to-do / deadline")
    return f"path={t['claim']['path']}, {len(t['tasks'])} tasks"


def step6_mandi():
    d = c.get("/mandi").json()
    ok(d["sample"], "mandi not labelled sample")
    ok(d["crops"] and d["crops"][0]["mine"] and d["crops"][0]["commodity"] == "Paddy", "my crop not pinned first")
    m = d["crops"][0]["markets"][0]
    return f"Paddy pinned, ₹{m['modal_per_kg']}/kg, best {d['crops'][0]['best_market']}"


def run_once(n):
    print(f"\n=== Demo run {n} ===")
    fails = 0
    fid = None
    steps = [("1 My Farm new farmer", lambda: step1_new_farmer()), ("2 Rain + Day 21 alert", lambda: step2_rain(fid)),
             ("3 Voice dose question", step3_voice_dose), ("4 Leaf photo", step4_photo), ("5 Disaster claim", step5_claim),
             ("6 Mandi", step6_mandi)]
    for name, fn in steps:
        t = time.time()
        try:
            out = fn()
            if isinstance(out, tuple):
                fid, out = out
            print(f"PASS {name:24} {time.time()-t:5.1f}s  {out}")
        except Exception as e:
            fails += 1
            print(f"FAIL {name:24} {time.time()-t:5.1f}s  {type(e).__name__}: {e}")
    return fails


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("--times", type=int, default=1)
    a = ap.parse_args()
    total = sum(run_once(i + 1) for i in range(a.times))
    print(f"\n{'ALL PASSED' if not total else f'{total} step(s) failed'}")
    sys.exit(1 if total else 0)
