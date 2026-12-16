from datetime import date
from urllib.parse import urlencode

from fastapi import APIRouter, Depends, HTTPException, Request
from fastapi.responses import RedirectResponse
from pydantic import ValidationError
from sqlalchemy import func, or_, select
from starlette.concurrency import run_in_threadpool

from ..content import BY_SLUG
from ..core.security import (PASSWORDS, check_csrf, csrf_token, current_admin, dummy_hash,
                             form_data, rate_limit, revoke_admin_session, start_admin_session,
                             verify_password)
from ..database import session
from ..models import Administrator, Appointment
from ..models.appointment import Status
from ..presentation import page
from ..schemas.appointment import AppointmentDetails, DEMO_DETAILS

router = APIRouter(prefix="/admin", include_in_schema=False)
STATUSES = [item.value for item in Status]
PAGE_SIZE = 25

def login_page(request, error="", status=200):
    return page(request, "admin/login.html", page_title="Staff sign in", csrf=csrf_token(request),
                error=error, status_code=status, crumbs=[])

@router.get("/login")
def login(request: Request, db=Depends(session)):
    if current_admin(request, db):
        return RedirectResponse("/admin", 303)
    return login_page(request)

def authenticate(db, request, username, password):
    rate_limit(db, request, "admin-login", 8)
    admin = db.scalar(select(Administrator).where(
        Administrator.username == username, Administrator.role == "administrator",
    ))
    valid = verify_password(admin.password_hash if admin else dummy_hash(), password)
    if not valid or admin is None:
        return None
    token, rehash = start_admin_session(request, db, admin)
    if rehash:
        admin.password_hash = PASSWORDS.hash(password)
    db.commit()
    return token

@router.post("/login")
async def login_submit(request: Request, db=Depends(session)):
    data = await form_data(request)
    check_csrf(request, data.get("csrf"))
    username, password = data.get("username", ""), data.get("password", "")
    if not isinstance(username,str) or not isinstance(password,str) or len(username)>80 or len(password)>256:
        return login_page(request, "Enter a valid username and password.", 422)
    token = await run_in_threadpool(authenticate, db, request, username.strip().casefold(), password)
    if not token:
        return login_page(request, "The username or password was incorrect.", 401)
    request.session["admin"] = token
    return RedirectResponse("/admin", 303)

def scope(request):
    return Appointment.is_demo == request.app.state.settings.demo_mode

def parse_date(raw):
    try:
        return date.fromisoformat(raw)
    except ValueError:
        return None

@router.get("")
@router.get("/appointments")
def dashboard(request: Request, db=Depends(session), q: str = "", service: str = "", status: str = "",
              date_from: str = "", date_to: str = "", p: int = 1):
    if not current_admin(request, db):
        return RedirectResponse("/admin/login", 303)
    counts = dict(db.execute(select(Appointment.status, func.count()).where(scope(request))
                             .group_by(Appointment.status)).all())
    q = q.strip()[:100]
    filters = [scope(request)]
    if q:
        filters.append(or_(Appointment.reference.icontains(q, autoescape=True),
                           Appointment.full_name.icontains(q, autoescape=True)))
    if service in BY_SLUG:
        filters.append(Appointment.service == service)
    if status in STATUSES:
        filters.append(Appointment.status == status)
    if start := parse_date(date_from):
        filters.append(Appointment.preferred_date >= start)
    if end := parse_date(date_to):
        filters.append(Appointment.preferred_date <= end)
    count = db.scalar(select(func.count()).select_from(Appointment).where(*filters))
    last = max(1, (count + PAGE_SIZE - 1) // PAGE_SIZE)
    p = min(max(1, p), last)
    rows = db.scalars(select(Appointment).where(*filters)
                      .order_by(Appointment.created_at.desc(), Appointment.id.desc())
                      .offset((p - 1) * PAGE_SIZE).limit(PAGE_SIZE)).all()
    values = {"q":q,"service":service,"status":status,"date_from":date_from,"date_to":date_to}
    query = urlencode({key:value for key,value in values.items() if value})
    return page(request, "admin/dashboard.html", page_title="Appointments", crumbs=[], rows=rows,
                total=sum(counts.values()), counts=counts, statuses=STATUSES, lookup=BY_SLUG,
                values=values, csrf=csrf_token(request), current=p, last=last, query=query)

def admin_record(request, db, id):
    if not current_admin(request, db):
        raise HTTPException(403)
    row = db.scalar(select(Appointment).where(Appointment.id == id, scope(request)))
    if row is None:
        raise HTTPException(404)
    return row

@router.get("/appointments/{id}/edit")
def edit(request: Request, id: int, db=Depends(session)):
    row = admin_record(request, db, id)
    values = {name: getattr(row, name) for name in AppointmentDetails.model_fields}
    return edit_page(request, row, values)

def edit_page(request, row, values, error="", status=200):
    return page(request, "admin/edit.html", page_title="Edit appointment", crumbs=[], row=row,
                values=values, error=error, csrf=csrf_token(request), status_code=status)

@router.post("/appointments/{id}/edit")
async def save_edit(request: Request, id: int, db=Depends(session)):
    row = admin_record(request, db, id)
    data = await form_data(request)
    check_csrf(request, data.get("csrf"))
    values = {key: data.get(key,"") for key in AppointmentDetails.model_fields}
    if request.app.state.settings.demo_mode:
        values.update(DEMO_DETAILS)
    try:
        details = AppointmentDetails.model_validate(values)
    except ValidationError as error:
        fields = ", ".join(str(item["loc"][0]).replace("_", " ") for item in error.errors())
        return edit_page(request, row, values, f"Check these fields: {fields}.", 422)
    for key, value in details.model_dump().items():
        setattr(row, key, value)
    db.commit()
    return RedirectResponse("/admin/appointments", 303)

@router.post("/appointments/{id}/status")
async def set_status(request: Request, id: int, db=Depends(session)):
    row = admin_record(request, db, id)
    data = await form_data(request)
    check_csrf(request, data.get("csrf"))
    state = data.get("status")
    if state not in STATUSES:
        raise HTTPException(422, "Select a listed status.")
    row.status = state
    db.commit()
    return RedirectResponse("/admin/appointments", 303)

@router.post("/logout")
async def logout(request: Request, db=Depends(session)):
    if not current_admin(request, db):
        raise HTTPException(403)
    data = await form_data(request)
    check_csrf(request, data.get("csrf"))
    revoke_admin_session(request, db)
    db.commit()
    return RedirectResponse("/admin/login", 303)
