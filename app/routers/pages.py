from fastapi import APIRouter, Request
from fastapi.responses import PlainTextResponse, Response

from ..presentation import page, sitemap

router = APIRouter()

@router.get("/", include_in_schema=False)
def home(request: Request):
    return page(request, "index.html")

@router.get("/about", include_in_schema=False)
@router.get("/doctor", include_in_schema=False)
@router.get("/medical-certificates", include_in_schema=False)
@router.get("/gallery", include_in_schema=False)
@router.get("/patient-information", include_in_schema=False)
@router.get("/contact", include_in_schema=False)
@router.get("/privacy-policy", include_in_schema=False)
@router.get("/terms", include_in_schema=False)
def public_page(request: Request):
    return page(request, request.url.path[1:].replace("-", "_").replace("privacy_policy", "privacy") + ".html")

@router.get("/robots.txt", response_class=PlainTextResponse, include_in_schema=False)
def robots(request: Request):
    settings = request.app.state.settings
    if settings.demo_mode or not settings.indexing_enabled:
        return "User-agent: *\nDisallow: /\n"
    return f"User-agent: *\nDisallow: /admin\nDisallow: /api/\nSitemap: {settings.origin}/sitemap.xml\n"

@router.get("/sitemap.xml", include_in_schema=False)
def sitemap_xml(request: Request):
    return Response(sitemap(request.app.state.settings.origin), media_type="application/xml")
