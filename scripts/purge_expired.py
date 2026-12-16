"""Count or remove expired appointment requests, staff sessions and rate buckets."""
import argparse
from datetime import timedelta

from sqlalchemy import delete, func, select

from app.config import get_settings
from app.database import make_database, utcnow
from app.models import AdminSession, Appointment, RateBucket

def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--apply", action="store_true", help="Delete expired records")
    args = parser.parse_args()
    settings = get_settings()
    _, sessions = make_database(settings.database_url)
    now = utcnow()
    with sessions.begin() as db:
        for model, label, condition in [
            (Appointment, "appointment requests", Appointment.created_at < now - timedelta(days=settings.retention_days)),
            (AdminSession, "staff sessions", AdminSession.expires_at <= now),
            (RateBucket, "rate-limit entries", RateBucket.expires_at <= now),
        ]:
            if args.apply:
                count = db.execute(delete(model).where(condition)).rowcount
                print(f"Deleted {count} expired {label}.")
            else:
                count = db.scalar(select(func.count()).select_from(model).where(condition))
                print(f"Would delete {count} expired {label}.")

if __name__ == "__main__":
    main()
