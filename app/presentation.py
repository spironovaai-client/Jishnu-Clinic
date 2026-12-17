from datetime import timedelta, timezone
from xml.sax.saxutils import escape

from fastapi.templating import Jinja2Templates
from jinja2 import Environment, FileSystemLoader, select_autoescape

from .config import ROOT
from .content import CARE_GROUPS, CERTIFICATES, CLINIC, DIAGNOSTICS, DIRECTIONS, DOCTOR, FAQS, GALLERY, HOURS, PHONE, SERVICES, whatsapp_enquiry
from .schemas.appointment import CLINIC_TIMEZONE, SESSIONS, clinic_today
from .seo import page_schema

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

PAGE_METADATA = {
    "/": ("Home", "Dr. H. Anand | Family Physician & Sonologist in Perungudi", "Consult Dr. H. Anand, Family Physician and Consultant Sonologist in Perungudi, Chennai, with over 27 years of medical experience."),
    "/doctor": ("About Doctor", "About Dr. H. Anand | Experienced Family Physician in Chennai", "Learn about Dr. H. Anand, a Madras Medical College graduate, Consultant Family Physician and Consultant Sonologist with 27+ years of experience."),
    "/services": ("Medical Services", "Medical Services | Dr. H. Anand Clinic, Perungudi", "Explore general physician consultations, family healthcare, diabetes management, hypertension management and preventive healthcare services in Perungudi."),
    "/medical-certificates": ("Medical Certificates", "Medical & Fitness Certificates in Perungudi | Dr. H. Anand", "Enquire about medical fitness, medical leave, employment, driving licence and insurance medical certificate services in Perungudi, Chennai."),
}
PAGES = {
    **PAGE_METADATA,
    "/about": ("About Us", "About Our Clinic in Perungudi", "Learn about Jishnu Health Centre and the physician consultations and diagnostic services available in Perungudi."),
    "/gallery": ("Gallery", "Clinic Gallery in Perungudi", "Explore the consultation room and clinic signage at Jishnu Health Centre."),
    "/patient-information": ("Patient Information", "Patient Information & Visit Planning", "Find information to help plan your consultation or diagnostic appointment in Perungudi."),
    "/appointment": ("Request Appointment", "Request an Appointment in Perungudi", "Request a consultation or enquire about diagnostic services at Jishnu Health Centre, Perungudi."),
    "/contact": ("Contact Us", "Contact & Directions in Perungudi", "Find the address, directions and phone number for Jishnu Health Centre, Perungudi."),
    "/privacy-policy": ("Privacy Policy", "Privacy Policy", "Read how Jishnu Health Centre uses and retains appointment request information."),
    "/terms": ("Terms of Use", "Terms of Use", "Read the terms for using the Jishnu Health Centre website and appointment request service."),
}
NAV = ("/", "/about", "/doctor", "/services", "/medical-certificates", "/gallery", "/contact")
GENERAL_WHATSAPP = whatsapp_enquiry(f'Hello {CLINIC["brand"]}, I would like to enquire about a clinic visit.')
CERTIFICATE_WHATSAPP = whatsapp_enquiry(f'Hello {CLINIC["brand"]}, I would like to enquire about a medical certificate examination.')

def page(request, template, *, status_code=200, path=None, page_title=None, title=None, blurb=None, crumbs=None, **extra):
    settings = request.app.state.settings
    path = path or request.url.path
    label, default_title, description = PAGES.get(path, (page_title or CLINIC["brand"], page_title or CLINIC["brand"], CLINIC["description"]))
    if title is None:
        title = default_title if path in PAGE_METADATA else f'{default_title} | {CLINIC["brand"]}'
    description = blurb or description
    crumbs = crumbs if crumbs is not None else [("Home", "/"), (label, path)] if path != "/" else []
    private = path.startswith("/admin") or status_code >= 400
    rating = CLINIC["rating"]
    today = clinic_today()
    context = {
        "clinic":CLINIC, "doctor":DOCTOR, "phone":PHONE, "directions":DIRECTIONS, "hours":HOURS,
        "services":SERVICES, "diagnostics":DIAGNOSTICS, "faqs":FAQS,
        "care_groups":CARE_GROUPS, "certificates":CERTIFICATES,
        "general_whatsapp":GENERAL_WHATSAPP, "certificate_whatsapp":CERTIFICATE_WHATSAPP,
        "gallery":GALLERY if settings.demo_mode or settings.clinic_media_approved else [],
        "rating":rating if settings.demo_mode or rating["verified"] else None,
        "demo":settings.demo_mode, "intake":settings.demo_mode or settings.appointments_enabled,
        "whatsapp_consultations":settings.whatsapp_consultations_enabled,
        "retention_days":settings.retention_days,
        "nav":[(key, PAGES[key][0]) for key in NAV], "current_path":path,
        "page_title":label, "title":title, "description":description, "canonical":settings.origin + path,
        "origin":settings.origin, "noindex":private or settings.demo_mode or not settings.indexing_enabled,
        "schema":None if private else page_schema(settings.origin, path, title, description, crumbs),
        "crumbs":crumbs, "year":today.year, "sessions":SESSIONS,
        "date_min":today.isoformat(), "date_max":(today + timedelta(days=settings.request_window_days)).isoformat(),
        **extra,
    }
    return templates.TemplateResponse(request, template, context, status_code=status_code)

def sitemap(origin):
    urls = [*PAGES, *(f'/services/{item["slug"]}' for item in SERVICES)]
    entries = "".join(f"<url><loc>{escape(origin + url)}</loc></url>" for url in urls)
    return '<?xml version="1.0" encoding="UTF-8"?><urlset xmlns="http://www.sitemaps.org/schemas/sitemap/0.9">' + entries + '</urlset>'
