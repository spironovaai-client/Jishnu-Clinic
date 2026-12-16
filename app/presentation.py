from datetime import timedelta, timezone
from xml.sax.saxutils import escape

from fastapi.templating import Jinja2Templates
from jinja2 import Environment, FileSystemLoader, select_autoescape

from .config import ROOT
from .content import CLINIC, DIAGNOSTICS, DIRECTIONS, FAQS, GALLERY, HOURS, PHONE, SERVICES
from .schemas.appointment import CLINIC_TIMEZONE, SESSIONS, clinic_today

templates = Jinja2Templates(env=Environment(
    loader=FileSystemLoader(ROOT / "app" / "templates"),
    autoescape=select_autoescape(("html", "xml")),
))

def clinic_date(timestamp):
    if timestamp.tzinfo is None:
        timestamp = timestamp.replace(tzinfo=timezone.utc)
    return timestamp.astimezone(CLINIC_TIMEZONE).date().isoformat()

templates.env.filters["clinic_date"] = clinic_date

def static_asset_url(path):
    asset = ROOT / "app" / path.lstrip("/")
    return f"{path}?v={asset.stat().st_mtime_ns}"

templates.env.globals["static_asset_url"] = static_asset_url

PAGES = {
    "/": ("Home", "General Physician & Diagnostic Services in Perungudi", CLINIC["description"]),
    "/about": ("About Us", "About Our Clinic in Perungudi", "Learn about Jishnu Health Centre and the physician consultations and diagnostic services available in Perungudi."),
    "/doctor": ("Our Doctor", f'{CLINIC["doctor"]["name"]} | Our Doctor in Perungudi', CLINIC["doctor"]["bio"]),
    "/services": ("Services", "Medical & Diagnostic Services in Perungudi", "Explore general and family physician consultations, ultrasound, ECG, X-ray and laboratory services."),
    "/gallery": ("Gallery", "Clinic Gallery in Perungudi", "Explore the consultation room and clinic signage at Jishnu Health Centre."),
    "/patient-information": ("Patient Information", "Patient Information & Visit Planning", "Find information to help plan your consultation or diagnostic appointment in Perungudi."),
    "/appointment": ("Request Appointment", "Request an Appointment in Perungudi", "Request a consultation or enquire about diagnostic services at Jishnu Health Centre, Perungudi."),
    "/contact": ("Contact Us", "Contact & Directions in Perungudi", "Find the address, directions and phone number for Jishnu Health Centre, Perungudi."),
    "/privacy-policy": ("Privacy Policy", "Privacy Policy", "Read how Jishnu Health Centre uses and retains appointment request information."),
    "/terms": ("Terms of Use", "Terms of Use", "Read the terms for using the Jishnu Health Centre website and appointment request service."),
}
NAV = [path for path in ("/", "/about", "/doctor", "/services", "/gallery", "/contact")]

def medical_schema(origin):
    clinic = {
        "@type": "MedicalClinic", "@id": origin + "/#clinic", "name": CLINIC["name"],
        "url": origin + "/", "telephone": PHONE,
        "address": {"@type": "PostalAddress", **CLINIC["postal_address"]},
    }
    physician = {
        "@type": "Physician", "name": CLINIC["doctor"]["name"], "url": origin + "/doctor",
        "telephone": PHONE, "address": clinic["address"],
        "medicalSpecialty": "https://schema.org/PrimaryCare",
    }
    return clinic, physician

def page(request, template, *, status_code=200, path=None, page_title=None, blurb=None, crumbs=None, **extra):
    settings = request.app.state.settings
    path = path or request.url.path
    label, title, description = PAGES.get(path, (page_title or "Jishnu Health Centre", page_title or "Jishnu Health Centre", CLINIC["description"]))
    crumbs = crumbs if crumbs is not None else [("Home", "/"), (label, path)] if path != "/" else []
    private = path.startswith("/admin") or status_code >= 400
    schema = []
    if not private and path in {"/", "/doctor"}:
        clinic_schema, doctor_schema = medical_schema(settings.origin)
        schema.extend([clinic_schema, doctor_schema] if path == "/doctor" else [clinic_schema])
    if crumbs and not private:
        schema.append({"@type":"BreadcrumbList","itemListElement":[
            {"@type":"ListItem","position": i, "name": name, "item": settings.origin + url}
            for i, (name, url) in enumerate(crumbs, 1)
        ]})
    rating = CLINIC["rating"]
    today = clinic_today()
    context = {
        "clinic":CLINIC, "phone":PHONE, "directions":DIRECTIONS, "hours":HOURS,
        "services":SERVICES, "diagnostics":DIAGNOSTICS, "faqs":FAQS,
        "gallery":GALLERY if settings.demo_mode or settings.clinic_media_approved else [],
        "rating":rating if settings.demo_mode or rating["verified"] else None,
        "demo":settings.demo_mode, "intake":settings.demo_mode or settings.appointments_enabled,
        "whatsapp_consultations":settings.whatsapp_consultations_enabled,
        "retention_days":settings.retention_days,
        "nav":[(key, PAGES[key][0]) for key in NAV], "current_path":path,
        "page_title":label, "title":f'{CLINIC["brand"]} | {title}' if path == "/" else f'{title} | {CLINIC["brand"]}',
        "description":blurb or description, "canonical":settings.origin + path,
        "origin":settings.origin, "noindex":private or settings.demo_mode or not settings.indexing_enabled,
        "schema":{"@context":"https://schema.org","@graph":schema} if schema else None,
        "crumbs":crumbs, "year":today.year, "sessions":SESSIONS,
        "date_min":today.isoformat(), "date_max":(today + timedelta(days=settings.request_window_days)).isoformat(),
        **extra,
    }
    return templates.TemplateResponse(request, template, context, status_code=status_code)

def sitemap(origin):
    urls = [*PAGES, *(f'/services/{item["slug"]}' for item in SERVICES)]
    entries = "".join(f"<url><loc>{escape(origin + url)}</loc></url>" for url in urls)
    return '<?xml version="1.0" encoding="UTF-8"?><urlset xmlns="http://www.sitemaps.org/schemas/sitemap/0.9">' + entries + '</urlset>'
