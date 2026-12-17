"""Render the public clinic site for Cloudflare Workers Static Assets."""

import json
import os
import re
import shutil
from urllib.parse import urlsplit

from fastapi.testclient import TestClient

from app.config import ROOT, Settings
from app.content import CLINIC, SERVICES, WHATSAPP_NUMBER
from app.main import create_app
from app.presentation import PAGES
from app.routers.appointments import CONSULTATION_FIELDS
from app.schemas.consultation import CONSULTATION_TIMES

BUILD = ROOT / ".cloudflare-build"
PREVIEW_ORIGIN = "https://cloudflare-preview.invalid"
SECURITY_HEADERS = (
    "content-security-policy",
    "referrer-policy",
    "x-frame-options",
    "x-content-type-options",
    "permissions-policy",
    "x-robots-tag",
)


def public_origin():
    origin = os.environ.get("SITE_URL", "").strip().rstrip("/")
    if origin:
        parts = urlsplit(origin)
        if parts.scheme != "https" or not parts.hostname or parts.path or parts.query or parts.fragment or parts.username is not None:
            raise SystemExit("SITE_URL must be the HTTPS site origin, with no path.")
    return origin


def write_asset(assets, path, content):
    destination = assets / path
    destination.parent.mkdir(parents=True, exist_ok=True)
    destination.write_text(content, encoding="utf-8")


def public_headers(response):
    return {key: response.headers[key] for key in SECURITY_HEADERS if key in response.headers}


def build():
    origin = public_origin()
    settings = Settings(
        _env_file=None,
        app_env="test",
        base_url=origin or PREVIEW_ORIGIN,
        database_url="sqlite://",
        demo_mode=False,
        appointments_enabled=False,
        whatsapp_consultations_enabled=True,
        indexing_enabled=bool(origin),
        clinic_media_approved=os.environ.get("CLINIC_MEDIA_APPROVED", "").lower() == "true",
        secure_cookies=True,
        allowed_hosts="",
    )
    assets = BUILD / "assets"
    if assets.exists():
        shutil.rmtree(assets)
    shutil.copytree(
        ROOT / "app" / "static",
        assets / "static",
        ignore=shutil.ignore_patterns("clinic") if not settings.clinic_media_approved else None,
    )

    def rendered(response):
        return response.text if origin else response.text.replace(PREVIEW_ORIGIN, "")

    with TestClient(create_app(settings), base_url=settings.origin) as client:
        pages = [*PAGES, *(f'/services/{service["slug"]}' for service in SERVICES), "/appointment/online"]
        for path in pages:
            response = client.get(path)
            response.raise_for_status()
            content = rendered(response)
            if path == "/appointment":
                # The Worker supplies a separate token for each visitor.
                content = re.sub(r'(<input type="hidden" name="csrf" value=")[^"]*(")', r"\1\2", content, count=1)
            write_asset(assets, f'{path.strip("/") or "index"}.html', content)
        write_asset(assets, "404.html", rendered(client.get("/404")))
        for path in ("/robots.txt", "/api/services", "/health", *(("/sitemap.xml",) if origin else ())):
            response = client.get(path)
            response.raise_for_status()
            write_asset(assets, path.lstrip("/"), response.text)
        site_headers = public_headers(client.get("/"))
        form_headers = public_headers(client.get("/appointment"))

    lines = ["/*", *(f"  {key}: {value}" for key, value in site_headers.items())]
    for path in ("/api/services", "/health"):
        lines.extend((path, "  Content-Type: application/json; charset=utf-8"))
    write_asset(assets, "_headers", "\n".join(lines) + "\n")
    write_asset(BUILD, "site-config.json", json.dumps({
        "clinic": CLINIC["brand"],
        "doctor": CLINIC["doctor"]["name"],
        "whatsapp": WHATSAPP_NUMBER,
        "diagnosticSlugs": [item["slug"] for item in SERVICES if item["category"] == "Diagnostics"],
        "requestWindowDays": settings.request_window_days,
        "consultationTimes": CONSULTATION_TIMES,
        "formErrors": CONSULTATION_FIELDS,
        "formHeaders": form_headers,
    }, default=lambda value: value.isoformat(), indent=2))
    print(f"Built the public site and consultation form in {assets.relative_to(ROOT)}")


if __name__ == "__main__":
    build()
