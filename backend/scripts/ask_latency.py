"""Ask speed check against the RUNNING backend: time to first answer words and to first voice clip, per question type.

    .venv/bin/python -m backend.scripts.ask_latency

"First words" = first `token` event after the farmer sends (status steps like "understanding…" don't count).
Target: first words <= 3 s, voice right after the first sentence.
"""
import io, json, sys, time
import httpx
from PIL import Image, ImageDraw

c = httpx.Client(base_url="http://127.0.0.1:8000", timeout=180)


def turn(path, body):
    t0 = time.time(); first_tok = first_audio = first_sent_end = content = None; text = ""; evs = []
    acks = ("சரி, பார்க்கிறேன்.", "சரி, புகைப்படத்தைப் பார்க்கிறேன்.")
    with c.stream("POST", path, json=body) as r:
        ev = None
        for line in r.iter_lines():
            if line.startswith("event: "):
                ev = line[7:]
            elif line.startswith("data: "):
                d = json.loads(line[6:]); evs.append((ev, d))
                if ev == "token":
                    if first_tok is None:
                        first_tok = time.time() - t0
                    text += d["text"]
                    rest = text.strip()
                    for a in acks:
                        rest = rest.replace(a, "", 1).strip()
                    if content is None and rest and not any(x.startswith(text.strip()) for x in acks):
                        content = time.time() - t0
                    if first_sent_end is None and any(p in text for p in ".?!"):
                        first_sent_end = time.time() - t0
                elif ev == "audio" and first_audio is None:
                    first_audio = time.time() - t0
    return {"content": content, "first_words": first_tok, "first_sentence": first_sent_end, "first_voice": first_audio, "total": time.time() - t0, "text": text.strip(), "evs": evs}


def leaf():
    im = Image.new("RGB", (900, 700), (40, 120, 40)); d = ImageDraw.Draw(im)
    for x in range(0, 900, 30):
        d.line([(x, 0), (x + 120, 700)], fill=(70, 160, 60), width=9)
        d.ellipse([x + 5, (x * 7) % 650, x + 22, (x * 7) % 650 + 30], fill=(170, 140, 60))
    b = io.BytesIO(); im.save(b, "JPEG", quality=92); return b.getvalue()


def chat():
    return c.post("/ask/chats", json={"lang": "ta"}).json()["id"]


def run():
    rows = []

    def rec(name, r):
        rows.append((name, r))
        f = lambda v: f"{v:5.1f}s" if v is not None else "   — "
        print(f"{name:26} first words {f(r['first_words'])} | real content {f(r['content'])} | 1st sentence {f(r['first_sentence'])} | first voice {f(r['first_voice'])} | total {f(r['total'])} | {r['text'][:60]}")

    # 1 dose: question -> answers -> read-back -> answer
    cid = chat()
    r = turn(f"/ask/chats/{cid}/messages", {"text": "இலை சுருட்டுப் புழுவுக்கு என்ன மருந்து எவ்வளவு அடிக்கணும்", "spoke": True}); rec("dose: first question", r)
    for _ in range(4):
        q = [d for e, d in r["evs"] if e == "question"]; rb = [d for e, d in r["evs"] if e == "readback"]
        if rb:
            rec("dose: read-back", r)
            r = turn(f"/ask/readback/{rb[0]['message_id']}/confirm", {"ok": True}); rec("dose: ANSWER after confirm", r); break
        r = turn(f"/ask/chats/{cid}/messages", {"text": {"acres": "2 ஏக்கர்", "tank_l": "16 லிட்டர்"}.get(q[0]["slot"], q[0]["options"][0]["value"]), "spoke": True})
        rec(f"dose: answer to '{q[0]['slot']}'", r)
    # 2 disease from words
    cid = chat()
    rec("disease (words)", turn(f"/ask/chats/{cid}/messages", {"text": "நெல் இலையில் பழுப்பு புள்ளிகள் வருது, 40 நாள் பயிர், என்ன நோய்?", "spoke": True}))
    # 3 photo
    up = c.post("/photos", files={"file": ("leaf.jpg", leaf(), "image/jpeg")}, data={"purpose": "ask"}).json()
    cid = chat()
    r = turn(f"/ask/chats/{cid}/messages", {"text": "இந்த இலைக்கு என்ன நோய்?", "image_id": up["id"], "spoke": True}); rec("photo: first reply", r)
    q = [d for e, d in r["evs"] if e == "question"]
    if q:
        rec("photo: answer after age", turn(f"/ask/chats/{cid}/messages", {"text": "45 நாள்", "spoke": True}))
    # 4 spray time, 5 price, 6 general
    rec("when to spray", turn(f"/ask/chats/{chat()}/messages", {"text": "ஒரத்தநாட்டில் இன்னைக்கு மருந்து தெளிக்கலாமா?", "spoke": True}))
    rec("price", turn(f"/ask/chats/{chat()}/messages", {"text": "நெல் விலை என்ன?", "spoke": True}))
    rec("general", turn(f"/ask/chats/{chat()}/messages", {"text": "நெல் வயலில் தண்ணீர் எப்போது வடிக்க வேண்டும்?", "spoke": True}))
    worst = max(r["first_words"] or 99 for _, r in rows)
    print(f"\nslowest first words: {worst:.1f}s (target 3 s)")
    return rows


if __name__ == "__main__":
    run()
