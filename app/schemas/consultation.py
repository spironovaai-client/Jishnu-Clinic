from datetime import date, datetime, time
import re
from typing import Literal

from pydantic import ValidationInfo, field_validator

from ..content import CLINIC
from .appointment import CLINIC_TIMEZONE, PatientContact, validate_consent, validate_request_date

booking = CLINIC["consultation_booking"]
WHATSAPP_NUMBER = re.sub(r"[^0-9]", "", booking["whatsapp_number"])
WHATSAPP_DISPLAY = booking["whatsapp_number"]

def clock_label(value: time) -> str:
    suffix = "AM" if value.hour < 12 else "PM"
    return f"{value.hour % 12 or 12}:{value.minute:02d} {suffix}"

def minutes_since_midnight(value: time) -> int:
    return value.hour * 60 + value.minute

def build_windows():
    windows = {}
    for session, bounds in booking["windows"].items():
        start = time.fromisoformat(bounds["start"])
        end = time.fromisoformat(bounds["end"])
        slots = [time(hour=minute // 60, minute=minute % 60) for minute in range(
            minutes_since_midnight(start), minutes_since_midnight(end), booking["interval_minutes"],
        )]
        windows[session] = {
            "name": session.title(),
            "end": end,
            "hours": f"{clock_label(start)} – {clock_label(end)}",
            "times": [(slot.strftime("%H:%M"), clock_label(slot)) for slot in slots],
        }
    return windows

CONSULTATION_WINDOWS = build_windows()
SLOT_SESSIONS = {
    value: session for session, window in CONSULTATION_WINDOWS.items()
    for value, _ in window["times"]
}

class ConsultationRequest(PatientContact):
    preferred_date: date
    preferred_session: Literal["morning", "evening", "any"]
    preferred_time: str | None = None
    consent: bool

    _allowed_date = field_validator("preferred_date")(validate_request_date)
    _consent_given = field_validator("consent")(validate_consent)

    @field_validator("preferred_session")
    @classmethod
    def upcoming_session(cls, value, info: ValidationInfo):
        now = datetime.now(CLINIC_TIMEZONE)
        if info.data.get("preferred_date") == now.date():
            end = max(window["end"] for window in CONSULTATION_WINDOWS.values()) if value == "any" else CONSULTATION_WINDOWS[value]["end"]
            if now.time() >= end:
                raise ValueError("Choose an upcoming session or a later date.")
        return value

    @field_validator("preferred_time", mode="before")
    @classmethod
    def empty_time(cls, value):
        return None if value == "" else value

    @field_validator("preferred_time")
    @classmethod
    def allowed_time(cls, value, info: ValidationInfo):
        if value is None:
            return None
        session = info.data.get("preferred_session")
        if value not in SLOT_SESSIONS or session not in ("any", SLOT_SESSIONS[value]):
            raise ValueError("Choose a time within the selected session.")
        now = datetime.now(CLINIC_TIMEZONE)
        if info.data.get("preferred_date") == now.date() and time.fromisoformat(value) < now.time():
            raise ValueError("Choose a future time or leave time optional.")
        return value
