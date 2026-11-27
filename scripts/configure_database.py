"""Create a private .env file without echoing the database password."""
from getpass import getpass
from pathlib import Path
from urllib.parse import quote
import os
import re

ROOT = Path(__file__).resolve().parents[1]
target = ROOT / ".env"
if target.exists():
    raise SystemExit(".env already exists; preserve it and edit locally if a change is needed")

host = input("PostgreSQL host [localhost]: ").strip() or "localhost"
port_text = input("PostgreSQL port [5432]: ").strip() or "5432"
user = input("DB username [payledger_admin]: ").strip() or "payledger_admin"
database = input("DB name [payledger]: ").strip() or "payledger"
sslmode = input("SSL mode [prefer; use require for managed cloud DB]: ").strip() or "prefer"
if not re.fullmatch(r"[A-Za-z0-9.-]+", host):
    raise SystemExit("Enter a hostname or IP address only")
if not port_text.isdigit() or not 1 <= int(port_text) <= 65535:
    raise SystemExit("Port must be an integer between 1 and 65535")
if not re.fullmatch(r"[A-Za-z0-9_.-]+", database):
    raise SystemExit("Database name contains unsupported characters")
if not sslmode.isalpha():
    raise SystemExit("SSL mode must be a simple value such as prefer or require")
password = getpass("DB password (hidden): ")
if not password:
    raise SystemExit("A non-empty password is required")

url = (
    f"postgresql+psycopg2://{quote(user, safe='')}:{quote(password, safe='')}@"
    f"{host}:{int(port_text)}/{quote(database, safe='')}?sslmode={sslmode}"
)
flags = os.O_WRONLY | os.O_CREAT | os.O_EXCL
fd = os.open(target, flags, 0o600)
with os.fdopen(fd, "w", encoding="utf-8") as file:
    file.write("DATABASE_URL=" + url + "\n")
print("Created private .env. Next run: python -m alembic upgrade head")
print("Keep .env out of screenshots, source control, and submissions.")
