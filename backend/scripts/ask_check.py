"""Ask quality check: 10 farmer questions in Tamil and English against the RUNNING backend.

    .venv/bin/python -m backend.scripts.ask_check            # all 20
    .venv/bin/python -m backend.scripts.ask_check --only 3   # one question, both languages
    .venv/bin/python -m backend.scripts.ask_check --lang ta

A question PASSES when the reply is a real answer: not empty, not only a placeholder ("let me check"),
in the asker's language, has a source line, and contains the expected key facts (checked loosely below).
If the bot asks one clarifying question or shows a read-back, the script answers it like a farmer would.
"""
import argparse, json, re, sys, time
import httpx

BASE = "http://127.0.0.1:8000"
TA = re.compile(r"[\u0B80-\u0BFF]")

# (id, english, tamil, expected: list of alternatives groups — each group needs one hit, in either language)
QUESTIONS = [
    (1, "How much medicine should I spray for stem borer in paddy?", "நெல்லில் குருத்துப்பூச்சிக்கு என்ன மருந்து எவ்வளவு அடிக்கணும்?",
     [[r"\d"], ["tank", "டேங்க்", "தொட்டி", "acre", "ஏக்கர்", "litre", "லிட்டர்", "ml", "மிலி", " g ", "கிராம்", "kg", "கிலோ"]]),
    (2, "What is blast disease in paddy?", "நெல் குலை நோய் என்றால் என்ன?",
     [["spot", "lesion", "புள்ளி", "fung", "பூஞ்சை", "eye", "கண்"]]),
    (3, "How much urea for 2 acres of paddy?", "2 ஏக்கர் நெல்லுக்கு எவ்வளவு யூரியா போடணும்?",
     [["urea", "யூரியா"], [r"\d"]]),
    (4, "When should I transplant samba paddy?", "சம்பா நெல் எப்போது நடவு செய்யணும்?",
     [["35", "37", "40", "nursery", "நாற்ற", "aug", "ஆகஸ்ட்", "sep", "செப்"]]),
    (5, "My paddy leaves are turning yellow. What should I do?", "நெல் இலை மஞ்சளா மாறுது, என்ன செய்யணும்?",
     [["photo", "படம்", "புகைப்பட", "போட்டோ"], ["yellow", "மஞ்சள்", "nitrogen", "தழை", "blight", "கருகல்", "hopper", "புகையான்", "officer", "அலுவலர்"]]),
    (6, "How can I control brown planthopper without chemicals?", "புகையான் பூச்சியை மருந்து இல்லாமல் எப்படி கட்டுப்படுத்துவது?",
     [["water", "தண்ணீர்", "தண்ணி", "நீர்", "alley", "பட்டை", "spider", "சிலந்தி", "nitrogen", "தழைச்", "light trap", "விளக்கு", "drain", "வடி", "resistant", "எதிர்ப்பு"]]),
    (7, "What is PMFBY?", "பிரதமர் பயிர் காப்பீட்டுத் திட்டம் என்றால் என்ன?",
     [["insurance", "காப்பீ"], ["premium", "பிரீமியம்", "loss", "இழப்பு", "crop", "பயிர்"]]),
    (8, "How do I make a crop insurance claim?", "பயிர் காப்பீடு இழப்பீடு எப்படி கோருவது?",
     [["72", "14447"], ["bank", "வங்கி", "insurance", "காப்பீ", "photo", "படம்", "app", "ஆப்", "report", "தெரிவி"]]),
    (9, "Which crop is best for the rabi season in Thanjavur?", "தஞ்சாவூரில் ராபி பருவத்துக்கு எந்த பயிர் நல்லது?",
     [["paddy", "நெல்", "blackgram", "உளுந்து", "greengram", "பாசிப்பயறு", "pulse", "பயறு", "thaladi", "தாளடி", "navarai", "நவரை", "samba", "சம்பா"]]),
    (10, "I bought Tricyclazole, how much per tank?", "நான் ட்ரைசைக்ளசோல் வாங்கினேன், ஒரு டேங்குக்கு எவ்வளவு?",
     [[r"\d"], ["tank", "டேங்க்", "தொட்டி", " g", "கிராம்", "ml", "மிலி"]]),
]
PLACEHOLDER = re.compile(r"^(ok[, ]+)?(let me check|i'?ll check|checking|சரி,? (பார்க்கிறேன்|சரிபார்க்கிறேன்))[.… ]*$", re.I)


def sse(resp):
    ev = None
    for line in resp.iter_lines():
        if line.startswith("event: "):
            ev = line[7:]
        elif line.startswith("data: ") and ev:
            yield ev, json.loads(line[6:])


def turn(c, path, body):
    t0 = time.time(); first = None; evs = []
    with c.stream("POST", path, json=body) as r:
        r.raise_for_status()
        for e, d in sse(r):
            if e == "token" and first is None and d.get("text", "").strip():
                first = time.time() - t0
            evs.append((e, d))
    return evs, first, time.time() - t0


def text_of(evs):
    return "".join(d.get("text", "") for e, d in evs if e == "token").strip()


def ask(c, q, lang):
    cid = c.post("/ask/chats", json={"lang": lang}).json()["id"]
    evs, first, total = turn(c, f"/ask/chats/{cid}/messages", {"text": q})
    log = [f"Q: {q}"]
    firsts, totals = [first], [total]
    for _ in range(3):  # answer at most a few follow-ups like a farmer would
        qs = [d for e, d in evs if e == "question"]
        rb = [d for e, d in evs if e == "readback"]
        if rb:
            log.append(f"  readback: {rb[0]['summary']}")
            evs, f, t = turn(c, f"/ask/readback/{rb[0]['message_id']}/confirm", {"ok": True})
        elif qs:
            o = qs[0].get("options") or []
            ans = (o[0]["value"] if o and isinstance(o[0], dict) else (o[0] if o else ("paddy" if lang == "en" else "நெல்")))
            log.append(f"  bot asked: {text_of(evs)}  → farmer: {ans}")
            evs, f, t = turn(c, f"/ask/chats/{cid}/messages", {"text": str(ans)})
        else:
            break
        firsts.append(f); totals.append(t)
    answer = text_of(evs)
    sources = next((d["sources"] for e, d in evs if e == "sources"), [])
    errors = [d for e, d in evs if e == "error"]
    return cid, answer, sources, errors, log, firsts, totals


def judge(answer, sources, errors, lang, expect):
    why = []
    if errors:
        why.append(f"stream error {errors[0]}")
    if not answer:
        why.append("empty reply")
    elif PLACEHOLDER.match(answer) or len(answer) < 25:
        why.append("placeholder / too short")
    ta_share = len(TA.findall(answer)) / max(1, len(re.findall(r"\w", answer)))
    if lang == "ta" and ta_share < 0.4:
        why.append("not in Tamil")
    if lang == "en" and ta_share > 0.2:
        why.append("not in English")
    if not sources:
        why.append("no source")
    low = " " + answer.lower() + " "
    for group in expect:
        if not any(re.search(g, low) if g.startswith("\\") or g == r"\d" else g.lower() in low for g in group):
            why.append(f"missing one of {group[:4]}")
    return why


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--only", type=int)
    ap.add_argument("--lang", choices=["ta", "en"])
    a = ap.parse_args()
    c = httpx.Client(base_url=BASE, timeout=240)
    rows = []
    for qid, en, ta, expect in QUESTIONS:
        if a.only and qid != a.only:
            continue
        for lang, q in (("en", en), ("ta", ta)):
            if a.lang and lang != a.lang:
                continue
            cid, ans, src, err, log, firsts, totals = ask(c, q, lang)
            why = judge(ans, src, err, lang, expect)
            ok = not why
            rows.append((qid, lang, ok, sum(totals), firsts[0]))
            print(f"\n[{'PASS' if ok else 'FAIL'}] Q{qid} {lang}  first words {firsts[0] and round(firsts[0], 1)} s, total {round(sum(totals), 1)} s  (chat {cid})")
            print("\n".join(log))
            print(f"A: {ans}")
            print(f"   source: {', '.join((s.get('title') or s.get('url') or '')[:60] for s in src[:2]) or '-'}")
            if why:
                print(f"   why fail: {'; '.join(why)}")
    passed = sum(r[2] for r in rows)
    print(f"\n{passed}/{len(rows)} passed")
    sys.exit(0 if passed == len(rows) else 1)


if __name__ == "__main__":
    main()
