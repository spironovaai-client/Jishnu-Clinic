from datetime import timedelta
from unittest.mock import MagicMock

from sqlalchemy import select

from app.config import Settings
from app.database import utcnow
from app.models import Appointment, RateBucket
from app.services import notification_service
from scripts import purge_expired
from tests.test_application import json_request

def test_notification_requires_starttls_and_has_no_patient_details(monkeypatch):
    mock_smtp = MagicMock()
    monkeypatch.setattr(notification_service, "SMTP", mock_smtp)
    smtp = mock_smtp.return_value.__enter__.return_value
    settings = Settings(demo_mode=False, smtp_host="mail.example.com", smtp_username="test",
                        smtp_password="test-only", smtp_from="staff@example.com", smtp_to="office@example.com")
    notification_service.notify_clinic(settings)
    smtp.starttls.assert_called_once()
    smtp.login.assert_called_once_with("test", "test-only")
    message = smtp.send_message.call_args[0][0]
    body = message.get_content()
    assert body.strip() == (
        "A new request is available. Sign into the clinic dashboard to review it.\n"
        "http://127.0.0.1:8000/admin"
    )
    mock_smtp.reset_mock()
    notification_service.notify_clinic(Settings(demo_mode=True, smtp_host="mail.example.com",
                                                 smtp_from="staff@example.com", smtp_to="office@example.com"))
    mock_smtp.assert_not_called()

def test_retention_dry_run_and_delete(demo, monkeypatch, capsys):
    app, client = demo
    assert json_request(client, preferred_session="morning").status_code == 201
    assert json_request(client, preferred_session="evening").status_code == 201
    with app.state.sessions.begin() as db:
        expired = db.scalar(select(Appointment).where(Appointment.preferred_session == "morning"))
        expired.created_at = utcnow() - timedelta(days=91)
        db.add(RateBucket(key="expired", hits=1, expires_at=utcnow() - timedelta(minutes=1)))
    monkeypatch.setattr(purge_expired, "get_settings", lambda: app.state.settings)
    monkeypatch.setattr("sys.argv", ["purge_expired"])
    purge_expired.main()
    assert "Would delete 1 expired appointment requests." in capsys.readouterr().out
    with app.state.sessions() as db:
        assert len(db.scalars(select(Appointment)).all()) == 2
    monkeypatch.setattr("sys.argv", ["purge_expired", "--apply"])
    purge_expired.main()
    with app.state.sessions() as db:
        assert db.scalars(select(Appointment)).one().preferred_session == "evening"
        assert db.get(RateBucket, "expired") is None
