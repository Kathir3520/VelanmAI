"""Builds data/places_tn.csv: Tamil Nadu district towns and big towns with their Tamil names, so Ask can give the live
forecast for a place the farmer names ("சென்னையில் மழை வருமா?").

Coordinates come from the Open-Meteo geocoding API (GeoNames data, free, no key). Run again to refresh:
    .venv/bin/python -m backend.scripts.build_places
"""
import csv, time
import httpx
from ..app.config import settings

# English name for the geocoder, district, Tamil names (first = the usual written name, then short / spoken forms)
PLACES = [
    ("Ariyalur", "Ariyalur", "அரியலூர்"), ("Chengalpattu", "Chengalpattu", "செங்கல்பட்டு"), ("Chennai", "Chennai", "சென்னை|மெட்ராஸ்"),
    ("Coimbatore", "Coimbatore", "கோயம்புத்தூர்|கோவை"), ("Cuddalore", "Cuddalore", "கடலூர்"), ("Dharmapuri", "Dharmapuri", "தர்மபுரி|தருமபுரி"),
    ("Dindigul", "Dindigul", "திண்டுக்கல்"), ("Erode", "Erode", "ஈரோடு"), ("Kallakurichi", "Kallakurichi", "கள்ளக்குறிச்சி"),
    ("Kanchipuram", "Kanchipuram", "காஞ்சிபுரம்|காஞ்சி"), ("Nagercoil", "Kanyakumari", "நாகர்கோவில்|கன்னியாகுமரி|குமரி"),
    ("Karur", "Karur", "கரூர்"), ("Krishnagiri", "Krishnagiri", "கிருஷ்ணகிரி"), ("Madurai", "Madurai", "மதுரை"),
    ("Mayiladuthurai", "Mayiladuthurai", "மயிலாடுதுறை"), ("Nagapattinam", "Nagapattinam", "நாகப்பட்டினம்|நாகை"),
    ("Namakkal", "Namakkal", "நாமக்கல்"), ("Ooty", "Nilgiris", "ஊட்டி|உதகமண்டலம்|நீலகிரி"), ("Perambalur", "Perambalur", "பெரம்பலூர்"),
    ("Pudukkottai", "Pudukkottai", "புதுக்கோட்டை"), ("Ramanathapuram", "Ramanathapuram", "ராமநாதபுரம்|இராமநாதபுரம்"),
    ("Ranipet", "Ranipet", "ராணிப்பேட்டை"), ("Salem", "Salem", "சேலம்"), ("Sivaganga", "Sivaganga", "சிவகங்கை"),
    ("Tenkasi", "Tenkasi", "தென்காசி"), ("Thanjavur", "Thanjavur", "தஞ்சாவூர்|தஞ்சை"), ("Theni", "Theni", "தேனி"),
    ("Thoothukudi", "Thoothukudi", "தூத்துக்குடி"), ("Tiruchirappalli", "Tiruchirappalli", "திருச்சிராப்பள்ளி|திருச்சி"),
    ("Tirunelveli", "Tirunelveli", "திருநெல்வேலி|நெல்லை"), ("Tirupattur", "Tirupathur", "திருப்பத்தூர்"), ("Tiruppur", "Tiruppur", "திருப்பூர்"),
    ("Tiruvallur", "Tiruvallur", "திருவள்ளூர்"), ("Tiruvannamalai", "Tiruvannamalai", "திருவண்ணாமலை"), ("Thiruvarur", "Tiruvarur", "திருவாரூர்"),
    ("Vellore", "Vellore", "வேலூர்"), ("Villupuram", "Viluppuram", "விழுப்புரம்"), ("Virudunagar", "Virudhunagar", "விருதுநகர்"),
    ("Kumbakonam", "Thanjavur", "கும்பகோணம்"), ("Mannargudi", "Tiruvarur", "மன்னார்குடி"), ("Pollachi", "Coimbatore", "பொள்ளாச்சி"),
    ("Hosur", "Krishnagiri", "ஓசூர்"), ("Karaikudi", "Sivaganga", "காரைக்குடி"), ("Rameswaram", "Ramanathapuram", "ராமேஸ்வரம்|இராமேஸ்வரம்"),
    ("Chidambaram", "Cuddalore", "சிதம்பரம்"), ("Puducherry", "Puducherry", "புதுச்சேரி|பாண்டிச்சேரி"), ("Karaikal", "Karaikal", "காரைக்கால்"),
]
URL = "https://geocoding-api.open-meteo.com/v1/search"


def main():
    out = settings.data_dir / "places_tn.csv"
    rows = []
    with httpx.Client(timeout=20) as c:
        for name, district, ta in PLACES:
            r = c.get(URL, params={"name": name, "count": 10, "countryCode": "IN", "language": "en"}).json().get("results") or []
            hit = next((x for x in r if x.get("admin1") in ("Tamil Nadu", "Puducherry")), None)
            if not hit:
                print("not found:", name)
                continue
            rows.append({"place": name, "place_ta": ta, "district": district, "lat": round(hit["latitude"], 4), "lon": round(hit["longitude"], 4),
                         "source_url": "https://open-meteo.com/en/docs/geocoding-api"})
            print(name, hit["latitude"], hit["longitude"], hit.get("admin2"))
            time.sleep(0.2)
    with out.open("w", newline="", encoding="utf-8") as f:
        w = csv.DictWriter(f, fieldnames=list(rows[0]))
        w.writeheader(); w.writerows(rows)
    print("wrote", out, len(rows))


if __name__ == "__main__":
    main()
