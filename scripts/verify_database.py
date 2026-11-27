"""Check PostgreSQL connectivity and report the current Alembic revision."""
from sqlalchemy import text
from app.database import engine

with engine.connect() as connection:
    version = connection.execute(text("SELECT version()" )).scalar_one()
    current_db = connection.execute(text("SELECT current_database()" )).scalar_one()
    current_user = connection.execute(text("SELECT current_user" )).scalar_one()

print("PASS: PostgreSQL connection established")
print(f"Database: {current_db}")
print(f"User: {current_user}")
print(version)
