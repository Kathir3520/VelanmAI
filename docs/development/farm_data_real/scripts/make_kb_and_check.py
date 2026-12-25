import csv, json, os, collections
D="/home/claude/farm_data/data"; K=D+"/knowledge"
rd=lambda n: list(csv.DictReader(open(f"{D}/{n}",encoding="utf-8")))
crops,stages,cal,pests,pu,sch,glo=[rd(x) for x in ["crops.csv","crop_stages.csv","crop_calendar.csv","pests.csv","pesticide_use.csv","schemes.csv","glossary.csv"]]
# ---- knowledge pages, one per pest
bypest=collections.defaultdict(list)
for r in pu: bypest[r["pest_id"]].append(r)
for p in pests:
    L=[f"# {p['name_en']} ({p['name_ta']}) - paddy","",f"Source: {p['source_url']}  (verified: no)","",
       "## How to recognise it",p["symptoms_en"],"",p["symptoms_ta"],"",
       "## When to act (threshold)",p["etl"] or "Not stated - ask an Agri officer before spraying.",""]
    if p["favourable_weather"]: L+=["## Weather that favours it",p["favourable_weather"],""]
    L+=["## First steps without chemicals",p["cultural_control"]]
    if p["bio_control"]: L+=["",f"Biological: {p['bio_control']}"]
    L+=["","## Registered products (dose per hectare - the app's dose engine does the per-acre and per-tank maths)"]
    for r in bypest[p["pest_id"]]:
        dose=r["dose_form_per_ha"] if r["dose_form_per_ha"]==r["dose_form_max_per_ha"] else f"{r['dose_form_per_ha']}-{r['dose_form_max_per_ha']}"
        wait=f", wait {r['waiting_days']} days before harvest" if r["waiting_days"] not in ("","0") else ""
        L.append(f"- {r['chemical']} {r['formulation']} ({r['type']}): {dose} {r['unit']}/ha{wait}. {r['notes']}".rstrip())
    L+=["","Safety: read the label; wear mask and gloves; never mix two products unless the label allows; do not spray before rain or in wind."]
    open(f"{K}/pest_{p['pest_id']}.md","w",encoding="utf-8").write("\n".join(L)+"\n")
c=json.load(open(f"{D}/claim_rules.json",encoding="utf-8"))
open(f"{K}/claim_guide.md","w",encoding="utf-8").write("\n".join([
 "# Crop loss: what to do (PMFBY + TN relief)","",f"Sources: {', '.join(c['sources'])} (verified: no)","",
 f"1. Report the loss within {c['report_within_hours']} hours: "+"; ".join(x['en'] for x in c['report_channels'])+".",
 f"2. A surveyor is appointed within {c['after_report']['surveyor_appointed_within_hours']} hours; loss is assessed within {c['after_report']['loss_assessment_within_days']} days.",
 "3. Take 4 photos: "+"; ".join(x['en'] for x in c['photos_required'])+".",
 "4. Keep documents ready: "+"; ".join(x['en'] for x in c['documents'])+".",
 "5. Note the complaint / docket number you get.","",
 "Local risks assessed per farm: "+"; ".join(c['covered_local_risks_en'])+".","",
 "State relief: "+c['state_relief_tn']['note_en'],"","Feeling overwhelmed? Tele-MANAS 14416 (free)."])+"\n")
pad=[x for x in crops if x["crop_id"]=="paddy"][0]
open(f"{K}/paddy_basics.md","w",encoding="utf-8").write("\n".join([
 "# Paddy basics (Tamil Nadu)","",f"Source: TNAU Crop Production Guide 2020 - {pad['source_url']} (verified: no)","",
 "- Seasons: Kuruvai (Jun-Jul), Samba (Aug), Thaladi / late Samba (Sep-Oct), Navarai (Dec-Jan).",
 "- Seed per hectare (transplanted): 60 kg short, 40 kg medium, 30 kg long duration, 20 kg hybrid; SRI 5-7 kg.",
 "- Nursery age: 18-22 days short, 25-30 medium, 35-40 long duration.",
 "- Fertiliser (N:P:K kg/ha): 150:50:50 for Cauvery delta & Coimbatore; 120:40:40 other tracts (short duration); hybrids 175:60:60.",
 "- Split N and K into 4 equal parts: basal, active tillering, panicle initiation, heading. All P as basal.",
 "- Short duration stage days: active tillering 35-40, panicle initiation 45-50, heading 70-75.",
 "- Water: 2.5 cm after hairline cracks until PI, 5 cm from PI to flowering; PI to flowering is critical. Last irrigation 15 days before harvest.",
 "- Harvest when about 80% of panicles are straw coloured; dry grain to 12% moisture."])+"\n")
# ---- checks
errs=[]
cid={x["crop_id"] for x in crops}; pid={x["pest_id"] for x in pests}
for x in stages:
    if x["crop_id"] not in cid: errs.append("stage crop "+x["crop_id"])
    if int(x["from_day"])>int(x["to_day"]): errs.append("stage order "+x["crop_id"]+x["stage_id"])
for x in cal:
    if x["pest_id"] and x["pest_id"] not in pid: errs.append("cal pest "+x["pest_id"])
    if not int(x["due_from_day"])<=int(x["due_until_day"])<=int(x["late_until_day"]): errs.append("cal days "+x["task_id"])
for x in pu:
    if x["pest_id"] not in pid: errs.append("pu pest "+x["pest_id"])
    if x["type"]=="chemical" and not x["waiting_days"] and "not stated" not in x["notes"]: errs.append("no wait "+x["chemical"])
for n in os.listdir(D):
    if n.endswith(".csv"):
        r=rd(n)
        if any(v.get("verified")!="no" for v in r): errs.append("verified flag "+n)
print("ERRORS:",errs or "none")
# sanity: fertiliser totals per acre for paddy vs 150:50:50
tot=collections.Counter()
for x in cal:
    if x["input_id"] in("urea","dap","mop"): tot[x["input_id"]]+=float(x["qty_per_acre"])
N=tot["urea"]*0.46+tot["dap"]*0.18; P=tot["dap"]*0.46; Kk=tot["mop"]*0.60
print("per acre kg:",dict(tot)," -> N %.1f P2O5 %.1f K2O %.1f  (target 60.7/20.2/20.2)"%(N,P,Kk))
print("knowledge files:",sorted(os.listdir(K)))
