from alembic import context
from app.config import get_settings
from app.database import Base, make_database
import app.models

def run(connection):
    context.configure(connection=connection, target_metadata=Base.metadata)
    with context.begin_transaction():
        context.run_migrations()

if context.is_offline_mode():
    context.configure(url=get_settings().database_url, target_metadata=Base.metadata, literal_binds=True)
    with context.begin_transaction():
        context.run_migrations()
elif (connection := context.config.attributes.get("connection")) is not None:
    run(connection)
else:
    engine, _ = make_database(get_settings().database_url)
    with engine.connect() as connection:
        run(connection)
    engine.dispose()
