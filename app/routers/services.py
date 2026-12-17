from fastapi import APIRouter, HTTPException, Request

from ..content import BY_SLUG, CLINIC, SERVICES
from ..presentation import page

router = APIRouter()

@router.get("/services", include_in_schema=False)
def services(request: Request):
    return page(request, "services.html")

@router.get("/services/{slug}", include_in_schema=False)
def service(request: Request, slug: str):
    item = BY_SLUG.get(slug)
    if not item:
        raise HTTPException(404)
    related = [s for s in SERVICES if s != item and s["category"] == item["category"]][:3]
    if len(related) < 2:
        related.append(BY_SLUG["ultrasound"])
    return page(request, "service_detail.html", service=item, related=related, page_title=item["name"],
                title=item.get("seo_title", f'{item["name"]} in {CLINIC["area"]} | {CLINIC["brand"]}'),
                blurb=item.get("seo_description", item["description"]),
                crumbs=[("Home", "/"), ("Medical Services", "/services"), (item["name"], request.url.path)])

@router.get("/api/services")
def services_api():
    return SERVICES
