from secrets import token_hex

from sqlalchemy import select
from sqlalchemy.exc import IntegrityError

from ..core.security import keyed
from ..models import Appointment
from ..schemas.appointment import clinic_today

SUCCESS = "Thank you. Your appointment request has been received. Please wait for confirmation from the clinic before visiting."

def submit(db, details, settings):
    values = details.model_dump(exclude={"consent"})
    fingerprint = "|".join(str(value) for value in (
        settings.demo_mode, clinic_today(), values["phone"], values["service"],
        values["preferred_date"], values["preferred_session"],
    ))
    dedupe = keyed(settings.secret_key, fingerprint)
    previous = db.scalar(select(Appointment).where(Appointment.dedupe_key == dedupe))
    if previous:
        return previous, False
    for _ in range(3):
        row = Appointment(reference="JHC-" + token_hex(6).upper(), dedupe_key=dedupe,
                          is_demo=settings.demo_mode, **values)
        db.add(row)
        try:
            db.commit()
            return row, True
        except IntegrityError:
            db.rollback()
            previous = db.scalar(select(Appointment).where(Appointment.dedupe_key == dedupe))
            if previous:
                return previous, False
    raise RuntimeError("Could not generate an appointment reference.")
