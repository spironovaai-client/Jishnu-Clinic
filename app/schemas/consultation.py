from datetime import date, datetime, time

from pydantic import ValidationInfo, field_validator

from ..content import CLINIC
from .appointment import CLINIC_TIMEZONE, PatientContact, validate_consent, validate_request_date

booking = CLINIC["consultation_booking"]
WHATSAPP_DISPLAY = booking["whatsapp_number"]

def clock_label(value: time) -> str:
    suffix = "AM" if value.hour < 12 else "PM"
    return f"{value.hour % 12 or 12}:{value.minute:02d} {suffix}"

CONSULTATION_TIMES = {
    slot.strftime("%H:%M"): clock_label(slot)
    for slot in (
        time(hour=minute // 60, minute=minute % 60)
        for minute in range(0, 24 * 60, booking["interval_minutes"])
    )
}

class ConsultationRequest(PatientContact):
    preferred_date: date
    preferred_time: str | None = None
    consent: bool

    _allowed_date = field_validator("preferred_date")(validate_request_date)
    _consent_given = field_validator("consent")(validate_consent)

    @field_validator("preferred_time", mode="before")
    @classmethod
    def empty_time(cls, value):
        return None if value == "" else value

    @field_validator("preferred_time")
    @classmethod
    def allowed_time(cls, value, info: ValidationInfo):
        if value is None:
            return None
        if value not in CONSULTATION_TIMES:
            raise ValueError("Choose a time from the list.")
        now = datetime.now(CLINIC_TIMEZONE)
        if info.data.get("preferred_date") == now.date() and time.fromisoformat(value) < now.time():
            raise ValueError("Choose a future time or leave time optional.")
        return value
