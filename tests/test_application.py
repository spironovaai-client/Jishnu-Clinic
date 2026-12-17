import json
import re
from datetime import timedelta
from html import unescape
from concurrent.futures import ThreadPoolExecutor
from xml.etree import ElementTree

import pytest
from sqlalchemy import func, select

from app.content import CERTIFICATES, SERVICES
from app.database import utcnow
from app.models import AdminSession, Appointment, RateBucket
from app.presentation import PAGES
from app.schemas.appointment import clinic_today
from app.services.appointment_service import submit
from app.schemas.appointment import AppointmentRequest
from tests.conftest import PASSWORD, USERNAME, add_admin, app_client

def csrf(response):
    return unescape(re.search(r'name="csrf" value="([^"]+)"', response.text)[1])

def request_data(**extra):
    return {"full_name":"Synthetic Test", "phone":"+91 90000 00001", "email":"", "service":"ecg",
            "preferred_date": clinic_today().isoformat(), "preferred_session":"any", "consent":True, **extra}

def json_request(client, **extra):
    token = csrf(client.get("/appointment"))
    return client.post("/api/appointments", json=request_data(**extra), headers={"X-CSRF-Token":token})

def login(client):
    token = csrf(client.get("/admin/login"))
    return client.post("/admin/login", data={"csrf":token,"username":USERNAME,"password":PASSWORD},
                       follow_redirects=False)

@pytest.mark.parametrize("path", [*PAGES, *(f'/services/{s["slug"]}' for s in SERVICES)])
def test_public_page(demo, path):
    _, client = demo
    response = client.get(path)
    assert response.status_code == 200
    assert "<h1" in response.text
    assert 'name="robots" content="noindex, nofollow"' in response.text
    assert 'href="tel:+919884239777"' in response.text
    assert "Open 24 Hours · Monday to Sunday" in response.text
    assert "11:00 AM – 1:00 PM" not in response.text
    assert "6:00 PM – 9:00 PM" not in response.text
    assert "Content-Security-Policy" in response.headers

def test_public_utilities_and_errors(demo):
    app, client = demo
    @app.get("/test-error")
    def error_page():
        raise RuntimeError("isolated test error")
    assert client.get("/health").json()["status"] == "ok"
    assert len(client.get("/api/services").json()) == 6
    assert "Disallow: /" in client.get("/robots.txt").text
    sitemap = client.get("/sitemap.xml")
    assert sitemap.status_code == 200 and "/services/ultrasound" in sitemap.text
    assert client.get("/test-error").status_code == 500
    assert client.get("/not-a-page").status_code == 404
    assert client.get("/services/unknown").status_code == 404
    assert client.get("/admin", follow_redirects=False).headers["location"] == "/admin/login"
    assert client.post("/admin/appointments/1/status", data={}).status_code == 403

def test_certificate_page_requires_explicit_approval_for_each_item(demo, monkeypatch):
    _, client = demo
    path = "/medical-certificates"
    categories = CERTIFICATES["categories"]
    response = client.get(path)
    assert all(category["title"].replace("&", "&amp;") in response.text for category in categories)
    assert "Official birth and death registration certificates" in response.text
    first, second = categories[0]["items"][:2]
    assert f"<li>{first['name']}" not in response.text
    assert second["name"] not in response.text
    monkeypatch.setitem(second, "published", True)
    response = client.get(path)
    assert f">{second['name']}</li>" in response.text
    assert f">{first['name']}</li>" not in response.text


def test_local_search_metadata_and_canonical_sitemap(db_url):
    origin = "https://clinic.example.com"
    with app_client(db_url, base_url=origin, demo_mode=False, indexing_enabled=True) as (_,client):
        for path in ("/", "/doctor", "/services", "/services/ultrasound", "/medical-certificates"):
            response = client.get(path)
            assert response.status_code == 200
            html = response.text
            assert f'<link rel="canonical" href="{origin}{path}">' in html
            assert 'name="robots" content="index, follow"' in html
            assert 'name="twitter:title"' in html and 'property="og:title"' in html
            assert "Medical Registration No. 65446" in html
            data = json.loads(re.search(r'<script type="application/ld\+json">([^<]+)', html)[1])
            by_type = {node["@type"]: node for node in data["@graph"] if isinstance(node["@type"], str)}
            doctor = next(node for node in data["@graph"] if node["@id"].endswith("#doctor"))
            assert {"Person", "Physician"} <= set(doctor["@type"])
            assert doctor["identifier"]["value"] == "65446"
            assert {credential["name"] for credential in doctor["hasCredential"]} == {"MBBS", "FCIP", "FIS"}
            clinic_hours = by_type["MedicalClinic"]["openingHoursSpecification"]
            assert (clinic_hours["opens"], clinic_hours["closes"], len(clinic_hours["dayOfWeek"])) == ("00:00", "23:59", 7)
            assert "openingHoursSpecification" not in doctor
            assert by_type["MedicalClinic"]["address"]["postalCode"] == "600096"
            assert by_type["WebPage"]["url"] == origin + path
            if path != "/":
                assert by_type["BreadcrumbList"]["itemListElement"][-1]["item"] == origin + path
        assert f"Sitemap: {origin}/sitemap.xml" in client.get("/robots.txt").text
        locs = [item.text for item in ElementTree.fromstring(client.get("/sitemap.xml").content).iterfind(".//{*}loc")]
        assert origin + "/medical-certificates" in locs
        assert len(locs) == len(set(locs))

def test_demo_sanitises_identity_and_deduplicates(demo):
    app, client = demo
    response = json_request(client, full_name="Excluded Synthetic Name", phone="9000000001", email="tester@invalid")
    assert response.status_code == 201
    reference = response.json()["reference"]
    assert response.json()["demo"]
    duplicate = json_request(client)
    assert duplicate.status_code == 200 and duplicate.json()["reference"] == reference
    with app.state.sessions() as db:
        record = db.scalars(select(Appointment)).one()
        assert (record.full_name, record.phone, record.email, record.is_demo) == ("Demo Patient", "+919000000000", None, True)
        assert record.status == "pending"

def test_demo_never_sends_smtp(demo, monkeypatch):
    _, client = demo
    def fail_if_called(_):
        pytest.fail("Demo attempted to notify clinic staff")
    monkeypatch.setattr("app.routers.appointments.notify_clinic", fail_if_called)
    assert json_request(client).status_code == 201

@pytest.mark.parametrize("invalid,field", [
    ({"preferred_date":(clinic_today()-timedelta(days=1)).isoformat()}, "preferred_date"),
    ({"preferred_date":(clinic_today()+timedelta(days=31)).isoformat()}, "preferred_date"),
    ({"preferred_session":"midnight"}, "preferred_session"),
    ({"service":"other"}, "service"),
    ({"consent":False}, "consent"),
])
def test_request_validation(demo, invalid, field):
    _, client = demo
    response = json_request(client, **invalid)
    assert response.status_code == 422 and field in response.json()["errors"]

def test_csrf_honeypot_and_limit(demo):
    _, client = demo
    assert client.post("/api/appointments", json=request_data()).status_code == 403
    assert json_request(client, website="spam").status_code == 400
    for _ in range(11):
        assert json_request(client).status_code in {200,201}
    over = json_request(client)
    assert over.status_code == 429
    assert int(over.headers["retry-after"]) > 0

def test_disabled_intake_and_unapproved_assets(db_url):
    with app_client(db_url, demo_mode=False) as (app, client):
        result = client.post("/api/appointments", json=request_data())
        assert result.status_code == 503
        assert "Call to Arrange a Visit" in client.get("/appointment/online").text
        assert client.get("/static/images/clinic/consultation-bright.webp").status_code == 404
        assert "Patient feedback on Google" not in client.get("/").text
        with app.state.sessions() as db:
            assert db.scalar(select(func.count()).select_from(Appointment)) == 0

def test_live_database_notifications_and_phone(db_url, monkeypatch):
    notifications = []
    monkeypatch.setattr("app.routers.appointments.notify_clinic", lambda settings: notifications.append(settings.demo_mode))
    with app_client(db_url, demo_mode=False, appointments_enabled=True) as (_, client):
        assert json_request(client, phone="12345").status_code == 422
        result = json_request(client)
        assert result.status_code == 201 and not result.json()["demo"]
        assert json_request(client, phone="09000000001").status_code == 200
    with app_client(db_url, demo_mode=False, appointments_enabled=True) as (app, client):
        with app.state.sessions() as db:
            row = db.scalars(select(Appointment)).one()
            assert row.phone == "+919000000001" and not row.is_demo
        assert notifications == [False]

def test_concurrent_submissions_preserve_one_reference(demo):
    app, _ = demo
    details = AppointmentRequest.model_validate(request_data())
    def send(_):
        with app.state.sessions() as db:
            row, created = submit(db, details, app.state.settings)
            return row.reference, created
    with ThreadPoolExecutor(max_workers=4) as pool:
        results = list(pool.map(send, range(8)))
    assert len({reference for reference, _ in results}) == 1
    assert sum(created for _, created in results) == 1

def test_dashboard_history_filter_edit_status_and_logout(demo):
    app, client = demo
    add_admin(app)
    reference = json_request(client).json()["reference"]
    assert login(client).status_code == 303
    dashboard = client.get("/admin")
    assert reference in dashboard.text and "Demo Patient" in dashboard.text
    assert reference in client.get("/admin/appointments", params={"q":"Demo Patient","status":"pending","service":"ecg"}).text
    assert reference not in client.get("/admin/appointments", params={"status":"completed"}).text
    with app.state.sessions() as db:
        row = db.scalars(select(Appointment)).one()
    assert client.post(f"/admin/appointments/{row.id}/status", data={"status":"completed"}).status_code == 403
    token = csrf(dashboard)
    status = client.post(f"/admin/appointments/{row.id}/status", data={"status":"confirmed","csrf":token}, follow_redirects=False)
    assert status.status_code == 303
    updated = client.post(f"/admin/appointments/{row.id}/edit",
                          data=request_data(preferred_session="evening", csrf=token), follow_redirects=False)
    assert updated.status_code == 303
    with app.state.sessions() as db:
        changed = db.get(Appointment, row.id)
        assert (changed.status, changed.preferred_session, changed.full_name) == ("confirmed","evening","Demo Patient")
    assert client.post("/admin/logout", data={"csrf":token}, follow_redirects=False).status_code == 303
    assert client.get("/admin", follow_redirects=False).status_code == 303
    with app.state.sessions() as db:
        assert db.scalar(select(func.count()).select_from(AdminSession)) == 0

def test_login_throttle_and_session_expiry(demo):
    app, client = demo
    add_admin(app)
    token = csrf(client.get("/admin/login"))
    for _ in range(8):
        assert client.post("/admin/login", data={"username":USERNAME,"password":"wrong-password","csrf":token}).status_code == 401
    assert client.post("/admin/login", data={"username":USERNAME,"password":PASSWORD,"csrf":token}).status_code == 429
    with app.state.sessions.begin() as db:
        for row in db.scalars(select(RateBucket)):
            db.delete(row)
    assert login(client).status_code == 303
    with app.state.sessions.begin() as db:
        db.scalars(select(AdminSession)).one().expires_at = utcnow() - timedelta(minutes=1)
    assert client.get("/admin", follow_redirects=False).status_code == 303

def test_production_controls_on_postgresql(db_url):
    if db_url.startswith("sqlite:"):
        pytest.skip("Production integration requires a PostgreSQL test database")
    with app_client(db_url, app_env="production", base_url="https://clinic.example.com", secure_cookies=True,
                    demo_mode=False, indexing_enabled=True) as (_,client):
        response = client.get("/appointment/online")
        assert "Set-Cookie" not in response.headers
        consultation = client.get("/appointment")
        assert all(flag in consultation.headers["Set-Cookie"].lower() for flag in ("secure", "httponly", "samesite=lax"))
        assert consultation.headers["Cache-Control"] == "no-store"
        client.cookies.clear()
        session = client.get("/admin/login")
        assert all(flag in session.headers["Set-Cookie"].lower() for flag in ("secure", "httponly", "samesite=lax"))
        assert session.headers["Strict-Transport-Security"] == "max-age=31536000"
        assert client.get("/openapi.json").status_code == 404
        assert "Sitemap: https://clinic.example.com/sitemap.xml" in client.get("/robots.txt").text
        assert client.get("/health", headers={"Host":"other.example.com"}).status_code == 400
        insecure = client.get("http://clinic.example.com/contact", follow_redirects=False)
        assert insecure.status_code == 308 and insecure.headers["location"] == "https://clinic.example.com/contact"
        assert client.post("http://clinic.example.com/api/appointments", json=request_data()).status_code == 403
