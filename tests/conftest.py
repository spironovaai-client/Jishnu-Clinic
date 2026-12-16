from contextlib import contextmanager
import os
from uuid import uuid4

import pytest
from sqlalchemy import create_engine, text
from sqlalchemy.engine import make_url
from fastapi.testclient import TestClient

from app.config import Settings
from app.core.security import PASSWORDS
from app.main import create_app, migrate
from app.models import Administrator

USERNAME = "test-staff"
PASSWORD = "synthetic-test-password-for-staff"

@pytest.fixture
def db_url(tmp_path):
    url = os.environ.get("JISHNU_TEST_DATABASE_URL")
    if not url:
        yield f"sqlite:///{tmp_path / 'test.sqlite3'}"
        return
    schema = f"pytest_{uuid4().hex}"
    engine = create_engine(url)
    with engine.begin() as connection:
        connection.execute(text(f'CREATE SCHEMA "{schema}"'))
    target = make_url(url).update_query_dict({"options": f"-csearch_path={schema}"})
    try:
        yield target.render_as_string(hide_password=False)
    finally:
        with engine.begin() as connection:
            connection.execute(text(f'DROP SCHEMA "{schema}" CASCADE'))
        engine.dispose()

def add_admin(app):
    with app.state.sessions.begin() as db:
        db.add(Administrator(username=USERNAME, password_hash=PASSWORDS.hash(PASSWORD), role="administrator"))

@contextmanager
def app_client(db_url, **options):
    settings = Settings(database_url=db_url, secret_key="test-key-generated-for-tests-only-00001", **options)
    app = create_app(settings)
    if settings.app_env == "production":
        migrate(app.state.engine)
    with TestClient(app, base_url=settings.origin, raise_server_exceptions=False) as test_client:
        yield app, test_client

@pytest.fixture
def demo(db_url):
    with app_client(db_url) as pair:
        yield pair
