from datetime import datetime, time, timedelta
from urllib.parse import parse_qs, urlsplit

from fastapi.testclient import TestClient
from sqlalchemy import func, select

from app.models import Appointment
from app.schemas.appointment import CLINIC_TIMEZONE, clinic_today
from tests.test_application import csrf

def consultation_form(**changes):
    return {
        "full_name":"Consultation Test", "phone":"+91 90000 00001",
        "preferred_date":(clinic_today() + timedelta(days=1)).isoformat(),
        "preferred_time":"11:15",
        "consent":"true", **changes,
    }

def test_consultation_drafts_are_isolated_between_visitors(demo):
    app, first = demo
    with TestClient(app, base_url=app.state.settings.origin) as second:
        first_token, second_token = (csrf(client.get("/appointment")) for client in (first, second))
        assert first_token != second_token
        blocked = second.post("/appointment/whatsapp", data=consultation_form(csrf=first_token), follow_redirects=False)
        assert blocked.status_code == 403
        for client, token, own_name, other_name in (
            (first, first_token, "Visitor One", "Visitor Two"),
            (second, second_token, "Visitor Two", "Visitor One"),
        ):
            redirect = client.post("/appointment/whatsapp", data=consultation_form(csrf=token, full_name=own_name), follow_redirects=False)
            assert redirect.status_code == 303
            assert redirect.headers["cache-control"] == "no-store"
            assert redirect.headers["referrer-policy"] == "no-referrer"
            url = urlsplit(redirect.headers["location"])
            assert (url.scheme, url.netloc, url.path) == ("https","wa.me","/919884239777")
            message = parse_qs(url.query)["text"][0]
            assert own_name in message and other_name not in message
            assert "11:15 AM" in message and "+919000000001" in message
            assert own_name not in client.get("/appointment").text
    with app.state.sessions() as db:
        assert db.scalar(select(func.count()).select_from(Appointment)) == 0

def test_consultation_validates_time_and_consent(demo):
    _, client = demo
    token = csrf(client.get("/appointment"))
    for changes, expected in (
        ({"preferred_time":"24:00"}, "preferred_time-error"),
        ({"preferred_time":"11:02"}, "preferred_time-error"),
        ({"preferred_date":(clinic_today()-timedelta(days=1)).isoformat()}, "preferred_date-error"),
        ({"consent":"false"}, "consent-error"),
    ):
        response = client.post("/appointment/whatsapp", data=consultation_form(csrf=token, **changes), follow_redirects=False)
        assert response.status_code == 422 and expected in response.text
    response = client.post("/appointment/whatsapp", data=consultation_form(csrf=token, preferred_time=""), follow_redirects=False)
    assert response.status_code == 303
    assert "Preferred time (IST): Flexible" in parse_qs(urlsplit(response.headers["location"]).query)["text"][0]


def test_consultation_accepts_times_across_the_day(demo, monkeypatch):
    _, client = demo
    today = clinic_today()
    fixed_time = datetime.combine(today, time(12), tzinfo=CLINIC_TIMEZONE)

    class NoonClock(datetime):
        @classmethod
        def now(cls, tz=None):
            return fixed_time.astimezone(tz)

    monkeypatch.setattr("app.schemas.consultation.datetime", NoonClock)
    token = csrf(client.get("/appointment"))
    for slot, label in (("00:00", "12:00 AM"), ("13:00", "1:00 PM"), ("23:45", "11:45 PM")):
        response = client.post("/appointment/whatsapp", data=consultation_form(csrf=token, preferred_time=slot), follow_redirects=False)
        assert response.status_code == 303
        assert f"Preferred time (IST): {label}" in parse_qs(urlsplit(response.headers["location"]).query)["text"][0]
    response = client.post("/appointment/whatsapp", data=consultation_form(
        csrf=token, preferred_date=today.isoformat(), preferred_time="11:45",
    ), follow_redirects=False)
    assert response.status_code == 422 and "preferred_time-error" in response.text
