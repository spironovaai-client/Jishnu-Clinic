from datetime import date, datetime, timedelta
from typing import Literal
from zoneinfo import ZoneInfo
import re

from pydantic import BaseModel, EmailStr, Field, ValidationInfo, field_validator

from ..content import BY_SLUG

DEMO_DETAILS = {"full_name": "Demo Patient", "phone": "9000000000", "email": ""}
SESSIONS = {"morning":"Morning preference", "evening":"Evening preference", "any":"No preference"}
CLINIC_TIMEZONE = ZoneInfo("Asia/Kolkata")

def clinic_today():
    return datetime.now(CLINIC_TIMEZONE).date()

class PatientContact(BaseModel):
    full_name: str = Field(min_length=2, max_length=100)
    phone: str = Field(max_length=40)

    @field_validator("full_name", mode="before")
    @classmethod
    def clean_name(cls, value):
        if not isinstance(value, str):
            return value
        if any(ord(char) < 32 for char in value) or any(char in "<>" for char in value):
            raise ValueError("Enter a valid name.")
        return " ".join(value.split())

    @field_validator("phone")
    @classmethod
    def normalise_phone(cls, value):
        digits = re.sub(r"[ ().-]", "", value)
        if re.fullmatch(r"(?:\+91|0091|91|0)?[6-9][0-9]{9}", digits):
            return "+91" + digits[-10:]
        raise ValueError("Enter a valid 10-digit Indian mobile number.")

class AppointmentDetails(PatientContact):
    email: EmailStr | None = None
    service: str
    preferred_date: date
    preferred_session: Literal["morning", "evening", "any"]

    @field_validator("email", mode="before")
    @classmethod
    def empty_email(cls, value):
        return value.strip() or None if isinstance(value, str) else value

    @field_validator("service")
    @classmethod
    def known_service(cls, value):
        if value not in BY_SLUG:
            raise ValueError("Select a listed service.")
        return value

def validate_request_date(value: date, info: ValidationInfo) -> date:
    today = clinic_today()
    days = (info.context or {}).get("request_window_days", 30)
    if not today <= value <= today + timedelta(days=days):
        raise ValueError(f"Choose a date from today through the next {days} days.")
    return value

def validate_consent(value: bool) -> bool:
    if not value:
        raise ValueError("Agree to the privacy notice to continue.")
    return value

class AppointmentRequest(AppointmentDetails):
    consent: bool

    _allowed_date = field_validator("preferred_date")(validate_request_date)
    _consent_given = field_validator("consent")(validate_consent)
