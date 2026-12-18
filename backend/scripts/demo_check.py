"""Runs the Round 2 demo script against the RUNNING backend and prints PASS/FAIL per step.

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


def step1_existing_farmer():
    """Empty My Farm → add paddy as an existing farmer (tillering stage) → missed + today; plus the new-farmer plan check."""
    c.post("/demo/reset").raise_for_status()
    ok(c.get("/profile").json()["crops"] == [], "My Farm not empty after reset")
    hits = c.get("/farm/crop-search", params={"q": "nel"}).json()["items"]
    ok(hits and hits[0]["crop_id"] == "paddy", "search 'nel' did not suggest paddy")
    c.post("/profile", json={"language": "ta", "district": "Thanjavur", "village": "Orathanadu"}).raise_for_status()
    fid = c.post("/farm/crops", json={"crop_id": "paddy", "acres": 2, "planted": True, "stage_id": "tillering"}).json()["id"]
    sch = c.get(f"/farm/crops/{fid}/schedule").json()
    ok(sch["day"] == 35 and any(x["current"] for x in sch["stages"]), "wrong day/stage for existing farmer")
    ok(sch["missed"] and sch["today_tasks"], "no missed or no today tasks")
    ok(all(m.get("catch") for m in sch["missed"]), "missed task without catch-up advice")
    # new farmer path (plan before sowing): suitability + shopping list without pesticides
    nid = c.post("/farm/crops", json={"crop_id": "paddy", "acres": 1, "planted": False}).json()["id"]
    suit = c.get(f"/farm/crops/{nid}/suitability").json()
    items = c.get(f"/farm/crops/{nid}/shopping").json().get("items") or []
    ok(suit.get("colour") and items, "no suitability / shopping list for new farmer")
    ok(not any((i.get("type") or i.get("kind")) in ("insecticide", "fungicide", "pesticide") for i in items), "pesticide in shopping list")
    c.delete(f"/farm/crops/{nid}").raise_for_status()
    return fid, f"day {sch['day']} {sch['stage_ta']}, {len(sch['today_tasks'])} today, {len(sch['missed'])} missed; new-farmer card {suit['colour']}, {len(items)} items"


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


LEAF_CHAT = {}


def step7_leaf_spots():
    """Ask about leaf spots (typed Tamil) → answer with source → a follow-up is saved in the background."""
    cid = c.post("/ask/chats", json={"lang": "ta"}).json()["id"]
    evs = ask_turn(f"/ask/chats/{cid}/messages", {"text": "நெல் இலையில் பழுப்பு புள்ளிகள் இருக்கு, என்ன செய்யணும்?"})
    for _ in range(3):
        qs = [d for e, d in evs if e == "question"]
        if not qs:
            break
        o = qs[0]["options"]
        evs = ask_turn(f"/ask/chats/{cid}/messages", {"text": str(o[0]["value"] if o and isinstance(o[0], dict) else (o[0] if o else "45"))})
    ok([1 for e, d in evs if e == "sources" and d["sources"]], "leaf-spot answer has no source")
    LEAF_CHAT["id"] = cid
    for _ in range(30):  # classifier runs after the answer (~2 s)
        time.sleep(1)
        mine = [f for f in c.get("/demo/followups").json()["followups"] if f["chat_id"] == cid]
        if mine:
            break
    ok(mine, "no follow-up saved for the leaf-spot question")
    return f"answer: {text_of(evs)[:50]}…"


def step8_followup():
    """Skip 2 days → follow-up card due → reply 'worse' → same chat gets the original problem + photo request."""
    ok(not [f for f in c.get("/followups/due").json()["followups"] if f["chat_id"] == LEAF_CHAT["id"]], "card shown too early")
    for _ in range(2):
        c.post("/demo/skip-day", json={"days": 1}).raise_for_status()
    due = [f for f in c.get("/followups/due").json()["followups"] if f["chat_id"] == LEAF_CHAT["id"]]
    ok(due, "no follow-up card after 2 skipped days")
    r = c.post(f"/followups/{due[0]['id']}/reply", json={"outcome": "worse", "lang": "ta"}).json()
    ok(r["status"] == "answered", "follow-up not marked answered")
    msgs = c.get(f"/ask/chats/{LEAF_CHAT['id']}").json()["messages"]
    ok(any(m["extra"].get("notice") for m in msgs) and msgs[-1]["extra"].get("photo_request"), "reply did not reach the same chat")
    return f"card: {due[0]['problem_ta']} ({due[0]['crop_ta']}) → worse → photo + officer"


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
    steps = [("1 Empty farm + add paddy", lambda: step1_existing_farmer()), ("2 Rain alert + Listen", lambda: step2_rain(fid)),
             ("3 Voice dose question", step3_voice_dose), ("4 Leaf photo", step4_photo), ("5 Disaster claim", step5_claim),
             ("6 Mandi", step6_mandi), ("7 Ask about leaf spots", step7_leaf_spots), ("8 Follow-up after 2 days", step8_followup)]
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
