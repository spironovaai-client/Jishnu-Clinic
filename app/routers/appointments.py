from datetime import time
from urllib.parse import quote, urlencode

from fastapi import APIRouter, BackgroundTasks, Depends, Request
from fastapi.responses import JSONResponse, RedirectResponse
from pydantic import ValidationError
from starlette.concurrency import run_in_threadpool

from ..content import BY_SLUG, CLINIC
from ..core.security import check_csrf, csrf_token, form_data, rate_limit
from ..database import session
from ..presentation import page
from ..schemas.appointment import AppointmentRequest, DEMO_DETAILS
from ..schemas.consultation import (
    CONSULTATION_WINDOWS, SLOT_SESSIONS, WHATSAPP_DISPLAY, WHATSAPP_NUMBER,
    ConsultationRequest, clock_label,
)
from ..services.appointment_service import SUCCESS, submit
from ..services.notification_service import notify_clinic

router = APIRouter()
FIELD_ERRORS = {
    "full_name": "Enter the patient's full name (2–100 characters).",
    "phone": "Enter a valid 10-digit Indian mobile number.",
    "email": "Enter a valid email address or leave this field blank.",
    "service": "Select a listed service.",
    "preferred_date": "Choose a date within the displayed request range.",
    "preferred_session": "Choose a session preference.",
    "consent": "Agree to the privacy notice to send a request.",
}

def appointment_page(request, *, errors=None, values=None, status=200, result=None):
    settings = request.app.state.settings
    defaults = DEMO_DETAILS if settings.demo_mode else {}
    token = csrf_token(request) if not result and (settings.demo_mode or settings.appointments_enabled) else ""
    return page(request, "appointment.html", path="/appointment", status_code=status,
                csrf=token, values={**(values or {}), **defaults},
                errors=errors or {}, result=result)

CONSULTATION_FIELDS = {
    "full_name": FIELD_ERRORS["full_name"],
    "phone": FIELD_ERRORS["phone"],
    "preferred_date": FIELD_ERRORS["preferred_date"],
    "preferred_session": "Choose a session that is still upcoming, or pick a later date.",
    "preferred_time": "Choose a future time within your preferred session, or leave time optional.",
    "consent": "Agree to share your details via WhatsApp to continue.",
}

def consultation_page(request, *, values=None, errors=None, status=200):
    request.state.consultation_form = True
    return page(request, "consultation.html", path="/appointment", status_code=status,
                page_title="Consultation Request", csrf=csrf_token(request), values=values or {},
                errors=errors or {}, windows=CONSULTATION_WINDOWS, whatsapp_number=WHATSAPP_DISPLAY)

@router.get("/appointment", include_in_schema=False)
def appointment(request: Request, service: str = ""):
    detail = BY_SLUG.get(service)
    is_diagnostic = detail and detail["category"] == "Diagnostics"
    if request.app.state.settings.whatsapp_consultations_enabled and not is_diagnostic:
        return consultation_page(request)
    return online_appointment(request, service)

@router.get("/appointment/online", include_in_schema=False)
def online_appointment(request: Request, service: str = ""):
    return appointment_page(request, values={"service": service if service in BY_SLUG else ""})

@router.post("/appointment/whatsapp", include_in_schema=False)
async def consultation_request(request: Request, db=Depends(session)):
    settings = request.app.state.settings
    if not settings.whatsapp_consultations_enabled:
        return appointment_page(request, status=503, errors={"form": "Please call the clinic to request a consultation."})
    data = await form_data(request)
    check_csrf(request, data.get("csrf"))
    await run_in_threadpool(rate_limit, db, request, "consultation-whatsapp", 18)
    if data.get("website"):
        return consultation_page(request, errors={"form": "Unable to open WhatsApp. Please call the clinic."}, status=400)

    values = {key: value for key, value in data.items() if key in CONSULTATION_FIELDS and isinstance(value, (str, bool))}
    try:
        details = ConsultationRequest.model_validate(values, context={"request_window_days": settings.request_window_days})
    except ValidationError as error:
        errors = {field: CONSULTATION_FIELDS[field] for item in error.errors() if (field := item["loc"][0]) in CONSULTATION_FIELDS}
        return consultation_page(request, errors=errors, values=values, status=422)

    session = details.preferred_session
    if session == "any" and details.preferred_time:
        session = SLOT_SESSIONS[details.preferred_time]
    session_name = CONSULTATION_WINDOWS[session]["name"] if session in CONSULTATION_WINDOWS else "No preference"
    preferred_time = clock_label(time.fromisoformat(details.preferred_time)) if details.preferred_time else "Flexible"
    message = "\n".join((
        f"Hello {CLINIC['brand']}, I would like to request a consultation with {CLINIC['doctor']['name']}.",
        "",
        f"Patient name: {details.full_name}",
        f"Mobile number: {details.phone}",
        f"Preferred date: {details.preferred_date:%d %B %Y}",
        f"Preferred session: {session_name}",
        f"Preferred time (IST): {preferred_time}",
        "",
        "Please confirm availability. Thank you.",
    ))
    query = urlencode({"text":message}, quote_via=quote)
    return RedirectResponse(f"https://wa.me/{WHATSAPP_NUMBER}?{query}", status_code=303)

@router.post("/api/appointments")
async def appointment_request(request: Request, background: BackgroundTasks, db=Depends(session)):
    json_request = request.headers.get("content-type", "").split(";")[0] == "application/json"
    settings = request.app.state.settings
    if not settings.demo_mode and not settings.appointments_enabled:
        message = "Online appointment requests are currently closed. Please call the clinic."
        if json_request:
            return JSONResponse({"detail":message}, 503)
        return appointment_page(request, status=503, errors={"form":message})
    data = await form_data(request)
    check_csrf(request, request.headers.get("x-csrf-token") or data.get("csrf"))
    await run_in_threadpool(rate_limit, db, request, "appointment", 12)
    if data.get("website"):
        message = "Unable to send this request. Please call the clinic."
        return JSONResponse({"detail":message}, 400) if json_request else appointment_page(
            request, errors={"form":message}, status=400,
        )
    values = {name: data.get(name) for name in FIELD_ERRORS if name in data}
    if settings.demo_mode:
        values.update(DEMO_DETAILS)
    try:
        details = AppointmentRequest.model_validate(values, context={"request_window_days":settings.request_window_days})
    except ValidationError as error:
        errors = {field: FIELD_ERRORS[field] for item in error.errors() if (field := item["loc"][0]) in FIELD_ERRORS}
        if json_request:
            return JSONResponse({"errors":errors}, 422)
        clean_values = {key: value for key, value in values.items() if isinstance(value, (str, bool))}
        return appointment_page(request, errors=errors, values=clean_values, status=422)
    record, created = await run_in_threadpool(submit, db, details, settings)
    if created and not settings.demo_mode:
        background.add_task(notify_clinic, settings)
    result = {"reference":record.reference, "status":"received", "demo":settings.demo_mode, "message":SUCCESS}
    if json_request:
        return JSONResponse(result, 201 if created else 200)
    return appointment_page(request, result=result, status=201 if created else 200)
