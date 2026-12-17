import json
import re
from urllib.parse import quote

from .config import ROOT

def read(name):
    return json.loads((ROOT / "app" / "data" / f"{name}.json").read_text(encoding="utf-8"))

CLINIC = read("clinic")
DOCTOR = CLINIC["doctor"]
DOCTOR["designation"] = " & ".join(DOCTOR["designations"])
CERTIFICATES = read("certificates")
CARE_GROUPS = read("care_groups")
SERVICES = read("services")
BY_SLUG = {item["slug"]: item for item in SERVICES}
DIAGNOSTICS = [item for item in SERVICES if item["category"] == "Diagnostics"]
OPEN_ALL_WEEK = CLINIC["availability"]["weekly_24_hours_confirmed"]
HOURS = "Open 24 Hours · Monday to Sunday" if OPEN_ALL_WEEK else CLINIC["hours"] or CLINIC["hours_enquiry"]
PHONE = CLINIC["phone"].replace(" ", "")
WHATSAPP_NUMBER = re.sub(r"[^0-9]", "", CLINIC["consultation_booking"]["whatsapp_number"])
DIRECTIONS = CLINIC["map_url"] or ("https://www.google.com/maps/search/?api=1&query=" + quote(CLINIC["address"]))

def whatsapp_enquiry(message):
    return f"https://wa.me/{WHATSAPP_NUMBER}?text={quote(message)}"

FAQS = [
    {**faq, "answer": faq["answer"].format(
        address=CLINIC["address"], phone=CLINIC["phone"], doctor=CLINIC["doctor"]["name"],
        designation=CLINIC["doctor"]["designation"], hours=HOURS,
        diagnostics=", ".join(item["short"] for item in DIAGNOSTICS),
    )}
    for faq in read("faqs")
]
GALLERY = [
    {"file":"consultation-bright", "name":"Consultation room", "alt":"A consultation desk and two visitor chairs in the clinic image", "width":1199, "height":1312},
    {"file":"health-centre-sign", "name":"Jishnu Health Centre signage", "alt":"Blue and teal Jishnu Health Centre sign", "width":1536, "height":1024},
    {"file":"consultation-warm", "name":"Consultation desk", "alt":"A doctor's chair beside a desk and a stethoscope", "width":1448, "height":1086},
    {"file":"temple-sign", "name":"Clinic sign by the temple", "alt":"Blue and orange Jishnu Clinic sign with a temple in the background", "width":1199, "height":1312},
    {"file":"street-sign", "name":"Clinic street-facing sign", "alt":"Blue and red Jishnu Clinic sign viewed from the street", "width":1199, "height":1312},
]
