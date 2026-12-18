"""Builds the farm-assistant data files from researched sources.
Every row carries source_url and verified=no so a teammate can tick-check."""
import csv, json, os

OUT = "/home/claude/farm_data/data"
CPG = "https://agritech.tnau.ac.in/pdf/AGRICULTURE.pdf"  # TNAU + TN Agri Dept Crop Production Guide 2020
CIB = "https://ppqs.gov.in/divisions/cib-rc/major-uses-of-pesticides"  # CIB&RC Major Uses of Pesticides
EXP = "https://agritech.tnau.ac.in/expert_system/paddy/"
HA_PER_ACRE = 0.4047


def w(name, header, rows):
    with open(os.path.join(OUT, name), "w", newline="", encoding="utf-8") as f:
        wr = csv.DictWriter(f, fieldnames=header, extrasaction="raise")
        wr.writeheader()
        for r in rows:
            wr.writerow({k: r.get(k, "") for k in header})
    print(f"{name}: {len(rows)} rows")


def acre(kg_ha):
    return round(kg_ha * HA_PER_ACRE, 1)

# ---------------------------------------------------------------- crops.csv
# pH / EC / soil / water are general agronomy ranges (NOT from CPG) -> ph_source column says so.
GEN = "general agronomy range - not from TNAU CPG, verify"
crops = [
 # id, en, ta, variety, dur, seed kg/ha, N,P,K, phmin,phmax,ec, soil, water, months, nursery, organic, support, notes
 ("paddy","Paddy (rice)","நெல்","ADT 53 (short duration)",112,60,150,50,50,5.5,7.5,4.0,"clay;clay loam;loam","high","Jun-Jul (Kuruvai);Dec-Jan (Navarai)",20,
  "FYM 12.5 t/ha; Azospirillum + Phosphobacteria 1 kg/ha each (or Azophos)","full",
  "NPK 150:50:50 is for Cauvery delta & Coimbatore tract; other tracts 120:40:40. Seed 60 kg/ha = short duration transplanted."),
 ("paddy_samba","Paddy - Samba (long)","நெல் - சம்பா","CR 1009 Sub1 / CR 1009",157,30,150,50,50,5.5,7.5,4.0,"clay;clay loam","high","Aug (Samba)",37,
  "FYM 12.5 t/ha; Azospirillum + Phosphobacteria 1 kg/ha each","basic","Long duration 155-160 d; nursery 35-40 d."),
 ("maize","Maize","மக்காச்சோளம்","CO 6 (hybrid)",110,20,250,75,75,5.5,7.5,4.0,"loam;sandy loam;red soil","medium","Jan-Feb;Apr-May;Jun-Jul;Sep-Oct",0,
  "Azospirillum 2 kg/ha with FYM","basic","Hybrid irrigated NPK; rainfed 60:30:30 (Alfisols)."),
 ("ragi","Ragi (finger millet)","கேழ்வரகு","(variety not named in CPG extract)",100,10,60,30,30,5.0,8.2,4.0,"red soil;loam;sandy loam","low","Jun-Jul (rainfed);Sep-Oct;Jan-Feb (irrigated)",18,
  "Azospirillum + Phosphobacteria 2 kg/ha each in nursery","basic","Rainfed NPK 40:20:20. Duration varies 80-120 d by variety."),
 ("tenai","Foxtail millet (Tenai)","தினை","CO(Te) 7",82,10,44,22,0,5.5,8.0,4.0,"red soil;sandy loam","low","Feb-Mar;Jun-Jul;Sep-Oct",0,"Seed treatment only","basic","Rainfed crop."),
 ("samai","Little millet (Samai)","சாமை","CO(Samai) 4",78,10,44,22,0,5.5,8.0,4.0,"red soil;sandy loam","low","Feb-Mar;Jun-Jul;Sep-Oct",0,"Seed treatment only","basic","Rainfed crop."),
 ("varagu","Kodo millet (Varagu)","வரகு","TNAU 86",108,10,44,22,0,5.5,8.0,4.0,"red soil;sandy loam","low","Feb-Mar;Jun-Jul;Sep-Oct",0,"Seed treatment only","basic","Rainfed crop."),
 ("wheat","Wheat","கோதுமை","COW(W) 2",110,100,80,40,40,6.0,7.5,4.0,"loam;clay loam","medium","Oct-Nov (15 Oct - 1st week Nov)",0,"","basic","Grown in limited TN areas."),
 ("redgram","Redgram (Thuvarai)","துவரை","CO(Rg) 7",125,13,25,50,25,6.0,7.5,2.0,"red soil;loam","low","May-Jun;Jun-Aug;Sep-Oct",0,
  "Rhizobium + Phosphobacteria + PGPR 200 g/ha each (seed treatment)","basic","Irrigated NPK + 20 kg S; rainfed 12.5:25:12.5 + 10 S. Seed 13 kg/ha short-duration low fertility."),
 ("blackgram","Blackgram (Ulundu)","உளுந்து","VBN 8",68,20,25,50,25,6.0,7.5,2.0,"loam;clay loam;rice fallow","low","Jun-Aug;Sep-Nov;Dec-Jan;Jan (rice fallow)",0,
  "Rhizobium + Phosphobacteria + PGPR 200 g/ha each","basic","Irrigated NPK + 40 S + 25 ZnSO4; rice fallow seed 25 kg/ha."),
 ("greengram","Greengram (Pasipayaru)","பாசிப்பயறு","CO 8",58,20,25,50,25,6.0,7.5,2.0,"loam;sandy loam","low","Jun-Jul;Sep-Oct;Dec-Jan;Feb-Mar",0,
  "Rhizobium + Phosphobacteria + PGPR 200 g/ha each","basic","Irrigated NPK + 40 S; rainfed 12.5:25:12.5 + 20 S."),
 ("cowpea","Cowpea (Thattaipayaru)","தட்டைப்பயறு","Co(CP) 7",72,25,25,50,25,5.5,7.5,2.0,"sandy loam;red soil","low","Jun-Aug;Sep-Nov;Dec-Feb",0,
  "Rhizobium + Phosphobacteria 200 g/ha each","basic","Irrigated values; rainfed 12.5:25:12.5 + 10 S."),
 ("horsegram","Horsegram (Kollu)","கொள்ளு","Paiyur 2",102,20,12.5,25,12.5,5.5,7.5,2.0,"red soil;gravelly","low","Nov",0,
  "Rhizobium + Phosphobacteria 200 g/ha each; FYM 12.5 t/ha","basic","Rainfed; NPK only if soil deficient."),
 ("bengalgram","Bengalgram (Kadalai)","கொண்டைக்கடலை","CO 4",85,75,25,50,25,6.0,8.0,2.0,"black soil;clay loam","low","Nov",0,
  "Rhizobium + Phosphobacteria 200 g/ha each","basic","CPG prints irrigated P2O5 as '5' (likely 50 - verify)."),
 ("avarai","Field bean (Avarai)","அவரை","CO(Gb) 14",82,25,25,50,25,5.5,7.5,2.0,"loam;sandy loam","medium","Jul-Aug;Sep-Nov;Apr",0,"Bacterial culture 3 packets/ha","basic","Garden lab-lab; 70-75 d as vegetable."),
 ("soybean","Soybean","சோயாபீன்ஸ்","CO(Soy) 3",95,75,20,80,40,6.0,7.5,2.0,"loam;clay loam","medium","Jun-Jul;Sep-Oct;Feb-Mar",0,
  "Rhizobium (COS-1) + Phosphobacteria 600 g/ha each","basic","+40 S as gypsum 220 kg/ha. Seed 75 kg/ha (rice fallow figure)."),
 ("groundnut","Groundnut (Nilakadalai)","நிலக்கடலை","CO 7",102,125,25,50,75,6.0,7.5,2.0,"red soil;sandy loam","medium","Jun-Jul;Dec-Jan;Jan-Feb;Apr-May;Jul-Aug",0,
  "Rhizobium (TNAU 14) 600 g/ha; gypsum 400 kg/ha at 40-45 DAS","basic","Irrigated: 125 kg kernels/ha, NPK 25:50:75. Rainfed seed 120 kg kernels/ha."),
]
crop_hdr = ["crop_id","name_en","name_ta","variety","duration_days","seed_rate_kg_per_acre","npk_n_kg_per_ha","npk_p_kg_per_ha","npk_k_kg_per_ha",
            "ph_min","ph_max","ec_max","soil_pref","water_need","sowing_months","nursery_days","organic_inputs","source_url","verified",
            "support_level","ph_source","notes","aliases"]
ALIASES = {"paddy":"nel;nellu;arisi;rice;nelpayir","paddy_samba":"samba;samba nel","maize":"makkacholam;solam;corn","ragi":"kelvaragu;kezhvaragu;keppai",
           "tenai":"thinai;thenai","samai":"saamai","varagu":"varagu","wheat":"godhumai;kothumai","redgram":"thuvarai;tuvar;thovarai",
           "blackgram":"ulundu;urad","greengram":"pasipayaru;payaru;moong","cowpea":"thattai payaru;karamani","horsegram":"kollu",
           "bengalgram":"kadalai;kondakadalai;chana","avarai":"avarakkai;mochai","soybean":"soya","groundnut":"verkadalai;kadalai;nilakadalai"}
rows = []
for c in crops:
    (cid,en,ta,var,dur,seed,n,p,k,pmin,pmax,ec,soil,water,months,nur,org,sup,notes) = c
    rows.append(dict(crop_id=cid,name_en=en,name_ta=ta,variety=var,duration_days=dur,seed_rate_kg_per_acre=acre(seed),
        npk_n_kg_per_ha=n,npk_p_kg_per_ha=p,npk_k_kg_per_ha=k,ph_min=pmin,ph_max=pmax,ec_max=ec,soil_pref=soil,water_need=water,
        sowing_months=months,nursery_days=nur,organic_inputs=org,source_url=CPG,verified="no",support_level=sup,ph_source=GEN,
        notes=notes,aliases=ALIASES.get(cid,"")))
w("crops.csv", crop_hdr, rows)

# ---------------------------------------------------------- crop_stages.csv
ST = [  # crop, stage_id, en, ta, from, to, sourced?
 ("paddy","nursery","Nursery","நாற்றங்கால்",0,20,1),("paddy","establishment","Transplant & establishment","நடவு",21,34,1),
 ("paddy","tillering","Active tillering","தூர் கட்டும் பருவம்",35,44,1),("paddy","panicle_init","Panicle initiation","கதிர் உருவாகும் பருவம்",45,69,1),
 ("paddy","heading","Heading & flowering","கதிர் வெளிவரும் / பூக்கும் பருவம்",70,85,1),("paddy","grain_fill","Grain filling","பால் பிடிக்கும் பருவம்",86,104,0),
 ("paddy","maturity","Maturity & harvest","முதிர்ச்சி / அறுவடை",105,112,0),
 ("paddy_samba","nursery","Nursery","நாற்றங்கால்",0,37,1),("paddy_samba","tillering","Active tillering","தூர் கட்டும் பருவம்",55,84,1),
 ("paddy_samba","panicle_init","Panicle initiation","கதிர் உருவாகும் பருவம்",85,114,1),("paddy_samba","heading","Heading & flowering","கதிர் வெளிவரும் பருவம்",115,130,1),
 ("paddy_samba","maturity","Grain fill & maturity","முதிர்ச்சி",131,157,0),
 ("maize","establishment","Germination & establishment","முளைப்பு",1,14,1),("maize","vegetative","Vegetative","வளர்ச்சி பருவம்",15,39,1),
 ("maize","flowering","Flowering (critical for water 45-65)","பூக்கும் பருவம்",40,65,1),("maize","maturity","Maturity","முதிர்ச்சி",66,110,1),
 ("ragi","nursery","Nursery","நாற்றங்கால்",1,18,1),("ragi","vegetative","Vegetative (main field)","வளர்ச்சி பருவம்",19,40,1),
 ("ragi","flowering","Flowering","பூக்கும் பருவம்",41,75,1),("ragi","maturity","Maturity","முதிர்ச்சி",76,100,1),
 ("wheat","cri","Crown root initiation","வேர் உருவாகும் பருவம்",15,20,1),("wheat","tillering","Active tillering","தூர் கட்டும் பருவம்",35,40,1),
 ("wheat","flowering","Flowering","பூக்கும் பருவம்",50,55,1),("wheat","grain_fill","Grain filling","மணி பிடிக்கும் பருவம்",70,75,1),("wheat","maturity","Maturity","முதிர்ச்சி",76,110,0),
 ("groundnut","pre_flowering","Pre-flowering","பூக்கும் முன்",1,25,1),("groundnut","flowering","Flowering & pegging (gypsum 40-45 d)","பூக்கும் / விழுது இறங்கும் பருவம்",26,60,1),
 ("groundnut","maturity","Pod fill & maturity","காய் முதிர்ச்சி",61,102,1),
 ("cowpea","vegetative","Vegetative","வளர்ச்சி பருவம்",1,39,0),("cowpea","flowering","Flowering (50% at 40-45 d)","பூக்கும் பருவம்",40,55,1),("cowpea","maturity","Pod fill & maturity","காய் முதிர்ச்சி",56,72,0),
 ("bengalgram","vegetative","Vegetative","வளர்ச்சி பருவம்",1,39,0),("bengalgram","flowering","Flowering (50% at 40 d)","பூக்கும் பருவம்",40,55,1),("bengalgram","maturity","Pod fill & maturity","காய் முதிர்ச்சி",56,85,0),
 ("horsegram","vegetative","Vegetative","வளர்ச்சி பருவம்",1,44,0),("horsegram","flowering","Flowering (50% at 45-50 d)","பூக்கும் பருவம்",45,65,1),("horsegram","maturity","Pod fill & maturity","காய் முதிர்ச்சி",66,102,0),
 ("soybean","vegetative","Vegetative","வளர்ச்சி பருவம்",1,38,0),("soybean","flowering","Flowering (50% at 39-41 d)","பூக்கும் பருவம்",39,55,1),("soybean","maturity","Pod fill & maturity","காய் முதிர்ச்சி",56,95,0),
 ("avarai","vegetative","Vegetative","வளர்ச்சி பருவம்",1,34,0),("avarai","flowering","First flowering 35-40 d","பூக்கும் பருவம்",35,50,1),("avarai","maturity","Pods / harvest","காய் அறுவடை",51,82,0),
 ("redgram","vegetative","Vegetative","வளர்ச்சி பருவம்",1,59,0),("redgram","flowering","Flowering","பூக்கும் பருவம்",60,90,0),("redgram","maturity","Pod fill & maturity","காய் முதிர்ச்சி",91,125,0),
]
for gid,dur in [("blackgram",68),("greengram",58),("tenai",82),("samai",78),("varagu",108)]:
    a, b = round(dur*0.45), round(dur*0.75)
    ST += [(gid,"vegetative","Vegetative","வளர்ச்சி பருவம்",1,a,0),(gid,"flowering","Flowering","பூக்கும் பருவம்",a+1,b,0),
           (gid,"maturity","Grain/pod fill & maturity","முதிர்ச்சி",b+1,dur,0)]
w("crop_stages.csv", ["crop_id","stage_id","stage_en","stage_ta","from_day","to_day","day_basis","is_estimated","source_url","verified"],
  [dict(crop_id=s[0],stage_id=s[1],stage_en=s[2],stage_ta=s[3],from_day=s[4],to_day=s[5],day_basis="days after sowing",
        is_estimated="no" if s[6] else "yes (split by duration - verify)",source_url=CPG,verified="no") for s in ST])

# ------------------------------------------------------- crop_calendar.csv (paddy full support)
# ADT 53 short duration, transplanted. Day = days after sowing (DAS); transplant ~20 DAS, so DAT = DAS - 20.
# Fertiliser: 150:50:50 kg/ha -> per acre; N & K 4 equal splits (basal, AT, PI, heading); full P basal as DAP.
N, P, K = 150*HA_PER_ACRE, 50*HA_PER_ACRE, 50*HA_PER_ACRE
dap = P/0.46; n_dap = dap*0.18; split_n = N/4; split_k = K/4
urea_basal = max(0,(split_n-n_dap)/0.46); urea_top = split_n/0.46; mop_split = split_k/0.60
EXPB = EXP
cal = [
 # task_id, en, ta, from, until, late, if_missed, weather, input, qty, unit, check, pest, stage, src
 ("seed_treat","Treat seed with Pseudomonas fluorescens (10 g per kg seed)","விதையை சூடோமோனாஸ் கொண்டு நேர்த்தி செய்யவும் (1 கிலோ விதைக்கு 10 கிராம்)",0,0,1,"skip","","pseudomonas",round(10*24.3/1000,2),"kg","no","blast","nursery",EXPB+"cpdisblast.html"),
 ("nursery_sow","Sow nursery (24 kg seed per acre for short duration)","நாற்றங்கால் விதைக்கவும் (குறுகிய கால ரகம் - ஏக்கருக்கு 24 கிலோ விதை)",0,1,3,"shift_schedule","no_heavy_rain","seed_paddy",24.3,"kg","no","","nursery",CPG),
 ("nursery_fym","Apply 1 t decomposed FYM per 20 cents of nursery","நாற்றங்காலுக்கு 20 சென்டுக்கு 1 டன் மக்கிய தொழுஉரம் இடவும்",-3,0,1,"skip","","fym",1000,"kg","no","","nursery",CPG),
 ("land_prep","Puddle main field, keep 2.5 cm water","நடவு வயலை சேறாக்கவும், 2.5 செ.மீ நீர் வைக்கவும்",15,19,21,"do_now","","",0,"","no","","nursery",CPG),
 ("fym_main","Apply FYM 12.5 t/ha (about 5 t per acre) before last ploughing","கடைசி உழவுக்கு முன் தொழுஉரம் இடவும் (ஏக்கருக்கு சுமார் 5 டன்)",12,18,20,"skip","","fym",round(12500*HA_PER_ACRE),"kg","no","","nursery",CPG),
 ("root_dip","Dip seedling roots in Azospirillum + Phosphobacteria / Pseudomonas for 30 min","நாற்று வேர்களை அசோஸ்பைரில்லம் + பாஸ்போபாக்டீரியா / சூடோமோனாஸ் கரைசலில் 30 நிமிடம் நனைக்கவும்",18,22,22,"skip","","biofert",0.4,"kg","no","","establishment",CPG),
 ("transplant","Transplant 18-22 day old seedlings, 2 cm water","18-22 நாள் வயதுள்ள நாற்றுகளை நடவும், 2 செ.மீ நீர்",18,22,25,"do_now","no_heavy_rain","",0,"","no","","establishment",CPG),
 ("fert_basal_dap","Basal: DAP (full phosphorus)","அடியுரம்: டிஏபி (முழு மணிச்சத்து)",18,22,30,"do_now","no_heavy_rain","dap",round(dap,1),"kg","no","","establishment",CPG),
 ("fert_basal_urea","Basal: Urea (1/4 nitrogen)","அடியுரம்: யூரியா (தழைச்சத்து 1/4 பங்கு)",18,22,30,"do_now","no_heavy_rain","urea",round(urea_basal,1),"kg","no","","establishment",CPG),
 ("fert_basal_mop","Basal: Potash MOP (1/4)","அடியுரம்: பொட்டாஷ் (1/4 பங்கு)",18,22,30,"do_now","no_heavy_rain","mop",round(mop_split,1),"kg","no","","establishment",CPG),
 ("check_gallmidge","Check for silver shoots (gall midge)","வெள்ளி குருத்து (ஆனைக்கொம்பன் ஈ) உள்ளதா என பார்க்கவும்",28,40,45,"skip","","",0,"","yes","gall_midge","establishment",EXPB+"cppests_gallmidge.html"),
 ("weed1","First hand weeding / rotary weeder","முதல் களை எடுப்பு",30,35,40,"do_now","","",0,"","no","","establishment",CPG),
 ("top_at_urea","Top dress at active tillering: Urea","தூர் கட்டும் பருவ மேலுரம்: யூரியா",35,40,45,"do_now_reduce_note","no_rain_24h","urea",round(urea_top,1),"kg","no","","tillering",CPG),
 ("top_at_mop","Top dress at active tillering: Potash","தூர் கட்டும் பருவ மேலுரம்: பொட்டாஷ்",35,40,45,"do_now","no_rain_24h","mop",round(mop_split,1),"kg","no","","tillering",CPG),
 ("check_stemborer","Check for dead hearts (stem borer): spray only if 10% or more","குருத்துப்பூச்சி - நடுக்குருத்து காய்தல் பார்க்கவும் (10% மேல் இருந்தால் மட்டும் மருந்து)",40,60,60,"skip","","",0,"","yes","stem_borer","tillering",EXPB+"cppests_SB.html"),
 ("check_leaffolder","Check folded white-streaked leaves (leaf folder): act at 10% leaf damage","இலைச்சுருட்டுப் புழு - சுருண்ட இலைகளை பார்க்கவும் (10% இலை சேதம்)",45,70,70,"skip","","",0,"","yes","leaf_folder","tillering",EXPB+"cppests_lf.html"),
 ("check_blast","Check for spindle-shaped grey spots (blast), more after cloudy drizzly days","குலை நோய் - கண் வடிவ சாம்பல் புள்ளிகள் உள்ளதா பார்க்கவும்",35,85,85,"skip","humid_cloudy","",0,"","yes","blast","tillering",EXPB+"cpdisblast.html"),
 ("check_sheathblight","Check sheaths near water level for grey-green patches (sheath blight)","நீர் மட்டத்தருகே இலையுறையில் சாம்பல்-பச்சை திட்டுகள் உள்ளதா பார்க்கவும் (இலையுறை கருகல்)",40,85,85,"skip","humid_hot","",0,"","yes","sheath_blight","tillering",EXPB+"cpdissheathblight.html"),
 ("top_pi_urea","Top dress at panicle initiation: Urea","கதிர் உருவாகும் பருவ மேலுரம்: யூரியா",45,50,55,"do_now","no_rain_24h","urea",round(urea_top,1),"kg","no","","panicle_init",CPG),
 ("top_pi_mop","Top dress at panicle initiation: Potash","கதிர் உருவாகும் பருவ மேலுரம்: பொட்டாஷ்",45,50,55,"do_now","no_rain_24h","mop",round(mop_split,1),"kg","no","","panicle_init",CPG),
 ("check_bph","Check base of plants for brown planthoppers: act at 1 per tiller (2 if spiders present)","பயிரின் அடியில் புகையான் பூச்சி பார்க்கவும் (ஒரு தூருக்கு 1 / சிலந்தி இருந்தால் 2)",50,95,95,"skip","","",0,"","yes","bph","panicle_init",EXPB+"cppests_BPH.html"),
 ("water_critical","Keep water: PI to flowering is the critical stage","கதிர் உருவாகும் முதல் பூக்கும் வரை நீர் தவறாமல் வைக்கவும்",45,85,85,"note","","",0,"","no","","panicle_init",CPG),
 ("top_h_urea","Top dress at heading: Urea","கதிர் வெளிவரும் பருவ மேலுரம்: யூரியா",70,75,80,"do_now","no_rain_24h","urea",round(urea_top,1),"kg","no","","heading",CPG),
 ("top_h_mop","Top dress at heading: Potash","கதிர் வெளிவரும் பருவ மேலுரம்: பொட்டாஷ்",70,75,80,"do_now","no_rain_24h","mop",round(mop_split,1),"kg","no","","heading",CPG),
 ("check_neckblast","Check neck of panicle for blackening (neck blast): act at 1-2% neck infection","கதிர் கழுத்து கருப்பாகிறதா பார்க்கவும் (கழுத்து குலை நோய்)",70,90,90,"skip","humid_cloudy","",0,"","yes","blast","heading",EXPB+"cpdisblast.html"),
 ("check_falsesmut","Check grains for yellow-green balls (false smut) at boot / milk stage","மணிகளில் மஞ்சள்-பச்சை உருண்டைகள் (பொய் கரிப்பூட்டை) உள்ளதா பார்க்கவும்",65,95,95,"skip","humid_cloudy","",0,"","yes","false_smut","heading","https://agritech.tnau.ac.in/crop_protection/pdf/2023/CPPS-Pest Forecast-December 2023.pdf"),
 ("last_irrigation","Stop irrigation (last irrigation 15 days before harvest)","அறுவடைக்கு 15 நாள் முன் கடைசி நீர் பாய்ச்சவும்",95,98,100,"do_now","","",0,"","no","","maturity",CPG),
 ("harvest","Harvest when ~80% panicles are straw coloured","80% கதிர்கள் வைக்கோல் நிறமானதும் அறுவடை செய்யவும்",108,115,120,"do_now","no_rain_48h","",0,"","no","","maturity",CPG),
 ("dry_grain","Dry grain to 12% moisture before storage","சேமிக்கும் முன் நெல்லை 12% ஈரப்பதத்துக்கு உலர்த்தவும்",110,120,125,"do_now","no_rain_24h","",0,"","no","","maturity",CPG),
]
cal_hdr = ["crop_id","method","task_id","task_en","task_ta","due_from_day","due_until_day","late_until_day","if_missed","weather_condition",
           "input_id","qty_per_acre","unit","is_check_task","pest_id","stage","source_url","verified","day_basis"]
w("crop_calendar.csv", cal_hdr, [dict(crop_id="paddy",method="transplanted",task_id=t[0],task_en=t[1],task_ta=t[2],due_from_day=t[3],
   due_until_day=t[4],late_until_day=t[5],if_missed=t[6],weather_condition=t[7],input_id=t[8],qty_per_acre=t[9],unit=t[10],
   is_check_task=t[11],pest_id=t[12],stage=t[13],source_url=t[14],verified="no",day_basis="days after nursery sowing (DAS); transplant ~20 DAS")
   for t in cal])

# ------------------------------------------------------------- pests.csv
pests = [
 ("stem_borer","insect","Yellow stem borer","குருத்துப்பூச்சி (தண்டு துளைப்பான்)",
  "Central shoot dries (dead heart) in young crop; whole earhead turns white and empty (white ear) at flowering; small holes on stem",
  "இளம் பயிரில் நடுக்குருத்து காய்ந்துவிடும்; பூக்கும் போது கதிர் முழுவதும் வெள்ளையாகி பதராகும்; தண்டில் சிறு துளைகள்",
  "2 egg masses/m2, or 10% dead hearts (vegetative), or 2% white ears (flowering)","",
  "tillering;panicle_init;heading","Light trap 1/5 ha; pheromone traps 10-12/ha; Trichogramma japonicum 5 cc/ha weekly from 28 DAT",
  "Clip seedling tips before transplanting; remove stubbles after harvest",EXP+"cppests_SB.html"),
 ("leaf_folder","insect","Leaf folder","இலைச்சுருட்டுப் புழு",
  "Leaves folded lengthwise; white scraped streaks inside the fold; field looks whitish and scorched when severe",
  "இலைகள் நீளவாக்கில் சுருண்டிருக்கும்; உள்ளே வெள்ளை கோடுகள்; அதிகம் என்றால் வயல் வெள்ளையாக கருகியது போல் தெரியும்",
  "10% leaf damage (vegetative) or 5% flag leaf damage (flowering)","",
  "tillering;panicle_init;heading","Trichogramma chilonis 5 cc/ha at 37, 44, 51 DAT; bird perches 40-50/ha",
  "Clean bunds; avoid excess nitrogen; resistant varieties e.g. ADT 46, TPS 3",EXP+"cppests_lf.html"),
 ("bph","insect","Brown planthopper","புகையான்",
  "Brown hoppers crowd at plant base above water; circular patches dry and turn brown (hopper burn); plants may lodge",
  "பயிரின் அடியில் நீர் மட்டத்துக்கு மேல் பழுப்பு பூச்சிகள் கூட்டமாக; வட்டமாக பயிர் காய்ந்து பழுப்பாகும் (தீய்ந்தது போல்)",
  "1 hopper/tiller without spiders; 2 hoppers/tiller when spiders present at 1/hill","",
  "panicle_init;heading;grain_fill","Conserve spiders and mirid bugs; avoid synthetic pyrethroids (cause resurgence)",
  "Avoid excess nitrogen; drain field 3-4 days; alternate wetting and drying; spray at plant base after draining",EXP+"cppests_BPH.html"),
 ("gall_midge","insect","Rice gall midge","ஆனைக்கொம்பன் ஈ",
  "Central leaf turns into a hollow silvery tube like an onion leaf (silver shoot); affected tiller gives no earhead",
  "நடு இலை வெங்காய இலை போல் வெள்ளி நிற குழாயாக மாறும் (ஆனைக்கொம்பு); அந்த தூரில் கதிர் வராது",
  "Not stated on TNAU expert page","",
  "nursery;establishment;tillering","Release Platygaster oryzae parasitised galls 1 per 10 m2 at 10 DAT",
  "Avoid late planting; resistant varieties; remove grass weeds; light traps",EXP+"cppests_gallmidge.html"),
 ("blast","disease","Blast","குலை நோய்",
  "Spindle (eye) shaped spots with grey centre and brown border on leaves; neck of panicle turns black and breaks (neck blast); nodes blacken",
  "இலைகளில் கண் வடிவ புள்ளிகள் - நடுவில் சாம்பல், ஓரம் பழுப்பு; கதிர் கழுத்து கருப்பாகி முறியும்; கணுக்கள் கருப்பாகும்",
  "2-5% disease severity (tillering/booting); 5% leaf area or 1-2% neck infection (flowering)",
  "Cloudy, drizzly days; RH 90%+; 25-28 C; excess nitrogen",
  "nursery;tillering;panicle_init;heading","Pseudomonas fluorescens: seed 10 g/kg; nursery root dip 2.5 kg; foliar 0.5% from 45 DAT, 3 times at 10 days",
  "Resistant varieties; split nitrogen, delay N top dressing when disease seen",EXP+"cpdisblast.html"),
 ("brown_spot","disease","Brown spot","பழுப்பு இலைப்புள்ளி நோய்",
  "Small oval brown spots like sesame seeds on leaves; spots join and leaves dry; brown spots on grains",
  "இலைகளில் எள் விதை போன்ற பழுப்பு நிற ஓவல் புள்ளிகள்; ஒன்றாக சேர்ந்து இலை காயும்; நெல் மணிகளில் பழுப்பு புள்ளிகள்",
  "Not stated on TNAU expert page","25-30 C; RH above 80%; long leaf wetness; poor / nutrient deficient soil",
  "nursery;tillering;heading","Pseudomonas fluorescens seed treatment 10 g/kg",
  "Use disease-free seed; correct nutrient deficiency; calcium silicate slag",EXP+"cpdisbrownspot.html"),
 ("sheath_blight","disease","Sheath blight","இலையுறை கருகல் நோய்",
  "Oval grey-green spots on leaf sheath near water level; centre turns greyish white with brown border; leaves dry when severe",
  "நீர் மட்டத்தருகே இலையுறையில் ஓவல் சாம்பல்-பச்சை புள்ளிகள்; நடுவில் சாம்பல் வெள்ளை, ஓரம் பழுப்பு; அதிகமானால் இலைகள் காயும்",
  "Not stated","High temperature and humidity; dense planting; excess nitrogen",
  "tillering;panicle_init;heading","TNAU Pf1 liquid: seed 10 ml/kg; root dip 500 ml/ha; soil 500 ml/ha; foliar 5 ml/L",
  "Avoid dense planting; balanced nitrogen; remove weeds on bunds",EXP+"cpdissheathblight.html"),
 ("blb","disease","Bacterial leaf blight","பாக்டீரியா இலைக் கருகல் நோய்",
  "Yellow wavy stripes from leaf tip/edges downward; leaves dry and curl; young plants may wilt (kresek) 1-3 weeks after transplanting",
  "இலை நுனி / ஓரங்களில் இருந்து அலை போன்ற மஞ்சள் கோடுகள் கீழ் நோக்கி; இலைகள் காய்ந்து சுருளும்; இளம் பயிர் வாடலாம்",
  "Not stated","Wet weather, high temperature and humidity; storms that wound leaves",
  "establishment;tillering;heading","Neem oil 3% or NSKE 5% spray",
  "Disease-free seed; avoid excess nitrogen; do not let water flow from infected field",EXP+"cpdisblb.html"),
 ("false_smut","disease","False smut","பொய் கரிப்பூட்டை நோய்",
  "Individual grains turn into yellow-orange then greenish-black velvety balls",
  "தனி நெல் மணிகள் மஞ்சள்-ஆரஞ்சு பின் பச்சை-கருப்பு வெல்வெட் உருண்டைகளாக மாறும்",
  "Not stated","Rain and high humidity at flowering; excess nitrogen",
  "heading;grain_fill","","Balanced nitrogen; remove affected panicles",
  "https://agritech.tnau.ac.in/crop_protection/pdf/2023/CPPS-Pest Forecast-December 2023.pdf"),
]
w("pests.csv", ["pest_id","crop_id","type","name_en","name_ta","symptoms_en","symptoms_ta","etl","favourable_weather","stages",
                "bio_control","cultural_control","source_url","verified"],
  [dict(pest_id=p[0],crop_id="paddy",type=p[1],name_en=p[2],name_ta=p[3],symptoms_en=p[4],symptoms_ta=p[5],etl=p[6],
        favourable_weather=p[7],stages=p[8],bio_control=p[9],cultural_control=p[10],source_url=p[11],verified="no") for p in pests])

# ---------------------------------------------------------- pesticide_use.csv
# (pest, chemical, ta, formulation, ai_g_ha, form_min, form_max, unit, water_min, water_max, wait, type, notes, src)
TF = "https://agritech.tnau.ac.in/crop_protection/pdf/2025/04. CPPS -Pest_Forecast_report-_December.pdf"
pu = [
 ("stem_borer","Chlorantraniliprole","குளோரான்ட்ரானிலிப்ரோல்","18.5% SC",30,150,150,"ml",500,500,47,"chemical","",CIB),
 ("stem_borer","Flubendiamide","ஃப்ளூபென்டியமைடு","20% WG",25,125,125,"g",500,500,30,"chemical","TNAU forecast: 50 g/acre",CIB),
 ("stem_borer","Cartap hydrochloride","கார்டாப் ஹைட்ரோகுளோரைடு","50% SP",500,1000,1000,"g",500,1000,21,"chemical","TNAU forecast: 400 g/acre",CIB),
 ("stem_borer","Trichogramma japonicum (egg parasitoid)","டிரைக்கோகிரம்மா ஜப்பானிகம்","egg card",0,5,5,"cc",0,0,0,"bio_release","Tie egg cards weekly from 28 DAT; not a spray",EXP+"cppests_SB.html"),
 ("leaf_folder","Chlorantraniliprole","குளோரான்ட்ரானிலிப்ரோல்","18.5% SC",30,150,150,"ml",500,500,47,"chemical","",CIB),
 ("leaf_folder","Flubendiamide","ஃப்ளூபென்டியமைடு","39.35% SC",24,50,50,"ml",375,500,40,"chemical","",CIB),
 ("leaf_folder","Cartap hydrochloride","கார்டாப் ஹைட்ரோகுளோரைடு","50% SP",500,1000,1000,"g",500,1000,21,"chemical","Second spray, if needed, after 15 days with a different chemical (TNAU)",CIB),
 ("leaf_folder","Beauveria bassiana","பெவேரியா பேசியானா","1.15% WP",0,2500,2500,"g",750,850,0,"bio","",CIB),
 ("leaf_folder","Trichogramma chilonis (egg parasitoid)","டிரைக்கோகிரம்மா கைலோனிஸ்","egg card",0,5,5,"cc",0,0,0,"bio_release","Release 3 times at 37, 44, 51 DAT; not a spray",EXP+"cppests_lf.html"),
 ("bph","Pymetrozine","பைமெட்ரோசின்","50% WG",150,300,300,"g",500,500,19,"chemical","Drain water first; spray at plant base",CIB),
 ("bph","Buprofezin","புப்ரோஃபெசின்","25% SC",200,800,800,"ml",400,500,20,"chemical","Drain water first; spray at plant base",CIB),
 ("bph","Triflumezopyrim","டிரைஃப்ளூமெசோபைரிம்","10% SC",25,236,236,"ml",500,500,21,"chemical","Drain water first; spray at plant base",CIB),
 ("bph","Metarhizium anisopliae","மெட்டாரைசியம்","1.15% WP",0,2500,2500,"g",500,500,0,"bio","",CIB),
 ("bph","Azadirachtin (neem)","அசாடிராக்டின் (வேப்பம்)","0.15% EC",0,1500,2500,"ml",500,500,5,"bio","",CIB),
 ("gall_midge","Thiamethoxam","தையாமெத்தாக்சம்","25% WG",25,100,100,"g",500,750,14,"chemical","TNAU forecast: 40 g/acre",CIB),
 ("gall_midge","Fipronil","ஃபிப்ரோனில்","5% SC",50,1000,1500,"ml",500,500,32,"chemical","TNAU forecast: 1 kg/ha for gall midge & whorl maggot",CIB),
 ("blast","Tricyclazole","டிரைசைக்ளசோல்","75% WP",225,300,400,"g",500,500,30,"chemical","",CIB),
 ("blast","Isoprothiolane","ஐசோபுரோதையோலேன்","40% EC",300,750,750,"ml",500,1000,60,"chemical","Long waiting period - not near harvest",CIB),
 ("blast","Kasugamycin","கசுகாமைசின்","3% SL",30,1000,1500,"ml",750,1000,30,"chemical","",CIB),
 ("blast","Pseudomonas fluorescens","சூடோமோனாஸ் ஃப்ளூரசன்ஸ்","talc",0,2500,2500,"g",500,500,0,"bio","Foliar 0.5% (5 g/L) from 45 DAT, 3 times at 10-day interval; 2500 g assumes 500 L - verify",EXP+"cpdisblast.html"),
 ("sheath_blight","Hexaconazole","ஹெக்சகோனசோல்","5% EC",50,1000,1000,"ml",500,500,40,"chemical","",CIB),
 ("sheath_blight","Propiconazole","புரோபிகோனசோல்","25% EC",125,500,500,"ml",750,750,30,"chemical","",CIB),
 ("sheath_blight","Validamycin","வேலிடாமைசின்","3% L",60,2000,2000,"ml",750,750,14,"chemical","",CIB),
 ("sheath_blight","Pseudomonas fluorescens (TNAU Pf1 liquid)","சூடோமோனாஸ் (TNAU Pf1 திரவம்)","liquid",0,2500,2500,"ml",500,500,0,"bio","Foliar 5 ml/L; 2500 ml assumes 500 L - verify","https://agritech.tnau.ac.in/crop_protection/crop_prot_crop diseases_cereals_paddy.html"),
 ("brown_spot","Propineb","புரோபினெப்","70% WP",1050,1500,2000,"g",500,500,"","chemical","Waiting period not stated in CIB&RC table",CIB),
 ("brown_spot","Edifenphos","எடிஃபென்பாஸ்","50% EC",250,500,600,"ml",750,1000,21,"chemical","",CIB),
 ("brown_spot","Pseudomonas fluorescens","சூடோமோனாஸ் ஃப்ளூரசன்ஸ்","talc",0,0,0,"g",0,0,0,"bio","Seed treatment 10 g per kg seed (preventive only)",EXP+"cpdisbrownspot.html"),
 ("blb","Copper hydroxide","காப்பர் ஹைட்ராக்சைடு","53.8% DF",525,1500,1500,"g",500,500,10,"chemical","",CIB),
 ("blb","Copper sulphate pentahydrate","காப்பர் சல்பேட்","6% SC",60,1000,1000,"ml",500,500,21,"chemical","",CIB),
 ("blb","Neem oil","வேப்ப எண்ணெய்","3% spray",0,15000,15000,"ml",500,500,0,"bio","3% = 30 ml per litre; 15 L assumes 500 L - verify","https://agritech.tnau.ac.in/agriculture/agri_organic Dieases mgmt.html"),
 ("false_smut","Copper hydroxide","காப்பர் ஹைட்ராக்சைடு","53.8% DF",525,1500,1500,"g",500,500,10,"chemical","",CIB),
 ("false_smut","Propiconazole","புரோபிகோனசோல்","25% EC",125,250,250,"ml",500,500,30,"chemical","TNAU forecast: 100 ml/acre at boot leaf and milky stage (= ~250 ml/ha). Not in CIB&RC false smut list - verify label",
  "https://agritech.tnau.ac.in/crop_protection/pdf/2023/CPPS-Pest Forecast-December 2023.pdf"),
]
pu_hdr = ["crop_id","pest_id","chemical","chemical_ta","formulation","dose_ai_g_per_ha","dose_form_per_ha","unit","water_l_per_ha",
          "waiting_days","type","combination_allowed","source_url","verified","dose_form_max_per_ha","water_l_max","notes"]
w("pesticide_use.csv", pu_hdr, [dict(crop_id="paddy",pest_id=r[0],chemical=r[1],chemical_ta=r[2],formulation=r[3],dose_ai_g_per_ha=r[4] or "",
   dose_form_per_ha=r[5],unit=r[7],water_l_per_ha=r[8],waiting_days=r[10],type=r[11],combination_allowed="no",source_url=r[13],verified="no",
   dose_form_max_per_ha=r[6], water_l_max=r[9], notes=r[12]) for r in pu])

# ------------------------------------------------------------------ schemes.csv
sch = [
 ("pm_kisan","PM-KISAN","பிஎம் கிசான்","Rs 6,000 per year in 3 instalments of Rs 2,000 to the bank account","ஆண்டுக்கு ரூ.6,000 - மூன்று தவணையாக ரூ.2,000 வங்கிக் கணக்கில்",
  "Farmer families owning cultivable land (exclusions: income tax payers, govt employees, professionals etc.)",
  '{"owns_land": true}',"pmkisan.gov.in, CSC centre, or village VAO / Agri office; e-KYC needed","https://pmkisan.gov.in/"),
 ("pmfby","Pradhan Mantri Fasal Bima Yojana (crop insurance)","பிரதம மந்திரி பயிர் காப்பீட்டு திட்டம்","Farmer premium: 2% kharif, 1.5% rabi, 5% commercial/horticulture; covers sowing failure to post-harvest loss",
  "விவசாயி பிரீமியம்: காரீப் 2%, ராபி 1.5%, வணிக / தோட்டப்பயிர் 5%; விதைப்பு தோல்வி முதல் அறுவடைக்கு பின் இழப்பு வரை காப்பீடு",
  "All farmers incl. tenants growing notified crops in notified areas; voluntary","{}",
  "Bank, CSC, pmfby.gov.in or Crop Insurance app before the cut-off date","https://pmfby.gov.in/"),
 ("kcc","Kisan Credit Card","கிசான் கடன் அட்டை","Short-term crop loan at 7% interest up to Rs 3 lakh (3% more off for prompt repayment); MISS limit announced to rise to Rs 5 lakh",
  "ரூ.3 லட்சம் வரை 7% வட்டியில் பயிர்க்கடன் (சரியான நேரத்தில் செலுத்தினால் கூடுதல் 3% தள்ளுபடி); ரூ.5 லட்சமாக உயர்த்த அறிவிப்பு",
  "Owner, tenant, sharecropper farmers; SHG/JLG","{}","Any bank / cooperative society with land records and ID","https://pib.gov.in/PressReleasePage.aspx?PRID=2106230"),
 ("soil_health_card","Soil Health Card","மண் வள அட்டை","Free soil test with crop-wise fertiliser advice","இலவச மண் பரிசோதனை மற்றும் பயிர் வாரியான உர பரிந்துரை",
  "All farmers","{}","Agriculture office / soil testing lab in the district","https://soilhealth.dac.gov.in/"),
 ("tn_agri_schemes","Tamil Nadu Agriculture Department schemes (2026-27)","தமிழ்நாடு வேளாண்மைத் துறை திட்டங்கள்","Seed, input, machinery and micro-irrigation subsidies - see portal for current list",
  "விதை, இடுபொருள், இயந்திரம், சொட்டு நீர் மானியங்கள் - தற்போதைய பட்டியலுக்கு இணையதளம் பார்க்கவும்",
  "Tamil Nadu farmers; varies by scheme","{}","Uzhavan app / block Agriculture office","https://www.tnagrisnet.tn.gov.in/HHBM/scheme-details"),
]
w("schemes.csv", ["scheme_id","name_en","name_ta","benefit_en","benefit_ta","who_en","eligibility_rules","how_to_apply_en","source_url","verified"],
  [dict(scheme_id=s[0],name_en=s[1],name_ta=s[2],benefit_en=s[3],benefit_ta=s[4],who_en=s[5],eligibility_rules=s[6],how_to_apply_en=s[7],
        source_url=s[8],verified="no") for s in sch])

# --------------------------------------------------------------- claim_rules.json
claim = {
 "verified": "no",
 "sources": ["https://pmfby.gov.in/", "https://pmfby.gov.in/faq"],
 "report_within_hours": 72,
 "report_channels": [
   {"id":"app","en":"Crop Insurance app (PMFBY)","ta":"பயிர் காப்பீட்டு செயலி (Crop Insurance App)"},
   {"id":"helpline","en":"Call 14447 (PMFBY / KRPH helpline)","ta":"14447 எண்ணுக்கு அழைக்கவும்","phone":"14447"},
   {"id":"bank","en":"The bank where you insured / took the crop loan","ta":"காப்பீடு செய்த / பயிர்க்கடன் வாங்கிய வங்கி"},
   {"id":"officials","en":"Village Agri officer (AAO) or VAO / revenue officer","ta":"உதவி வேளாண் அலுவலர் அல்லது கிராம நிர்வாக அலுவலர்"}],
 "after_report": {"surveyor_appointed_within_hours":48,"loss_assessment_within_days":10},
 "covered_local_risks_en": ["Hailstorm","Landslide","Inundation / waterlogging","Cloudburst","Natural fire","Post-harvest loss (cut and spread crop) up to 14 days from cyclone, cyclonic rain, unseasonal rain"],
 "photos_required": [
   {"id":"wide","en":"Whole field from the bund","ta":"வரப்பில் நின்று முழு வயல்"},
   {"id":"close","en":"Close-up of the damaged plants","ta":"சேதமான பயிர் அருகில்"},
   {"id":"landmark","en":"Field with a landmark (tree / pump shed / boundary stone)","ta":"அடையாளத்துடன் வயல் (மரம் / மோட்டார் கொட்டகை / எல்லைக்கல்)"},
   {"id":"self","en":"You standing in the field","ta":"நீங்கள் வயலில் நிற்பது போல்"}],
 "documents": [
   {"en":"Aadhaar","ta":"ஆதார்"},{"en":"Bank passbook","ta":"வங்கி புத்தகம்"},
   {"en":"Insurance receipt / policy number","ta":"காப்பீட்டு ரசீது / பாலிசி எண்"},
   {"en":"Land record (Patta / Chitta / Adangal) or tenancy proof","ta":"பட்டா / சிட்டா / அடங்கல் அல்லது குத்தகை சான்று"},
   {"en":"Sowing certificate (Adangal / VAO)","ta":"விதைப்பு சான்று (அடங்கல் / வி.ஏ.ஓ)"}],
 "state_relief_tn": {
   "note_en":"Tamil Nadu govt announces input-subsidy relief per event by Government Order. Recent packages paid Rs 20,000 per hectare for paddy where damage was 33% or more. Amount and rules change each time - check the latest G.O.",
   "note_ta":"ஒவ்வொரு பேரிடருக்கும் தமிழக அரசு அரசாணை மூலம் நிவாரணம் அறிவிக்கும். சமீபத்தில் 33% மேல் சேதமான நெல்லுக்கு ஹெக்டேருக்கு ரூ.20,000 வழங்கப்பட்டது. தொகை மாறலாம் - சமீபத்திய அரசாணை பார்க்கவும்.",
   "damage_threshold_pct":33, "verified":"no"},
 "call_script_14447_ta": "வணக்கம். என் பெயர் {name}. {district} மாவட்டம், {village} கிராமம். நான் {crop} பயிர் {acres} ஏக்கர் பயிரிட்டுள்ளேன். {date} அன்று {event} காரணமாக பயிர் சேதமடைந்தது. சுமார் {damage_pct}% சேதம். என் பாலிசி / வங்கி: {policy}. சேத அறிவிப்பு பதிவு செய்ய வேண்டும். புகார் எண் தர முடியுமா?",
 "call_script_14447_en": "Hello. My name is {name}, from {village}, {district} district. I grew {crop} on {acres} acres. On {date} my crop was damaged by {event}, about {damage_pct}% loss. My policy / bank: {policy}. I want to register a crop loss intimation. Please give me the complaint / docket number.",
 "support_lines": [{"en":"Tele-MANAS (free mental health support)","ta":"டெலி-மனஸ் (இலவச மனநல உதவி)","phone":"14416"}],
}
with open(os.path.join(OUT,"claim_rules.json"),"w",encoding="utf-8") as f:
    json.dump(claim,f,ensure_ascii=False,indent=2)
print("claim_rules.json written")
