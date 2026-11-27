"""Create a private .env file without echoing the database password."""
from getpass import getpass
from pathlib import Path
from urllib.parse import quote
import os
import re

ROOT = Path(__file__).resolve().parents[1]
target = ROOT / ".env"

# Set PAYLEDGER_DB_HOST to your RDS endpoint to have it appear as the default.
# Example (on the EC2 shell):
# export PAYLEDGER_DB_HOST="payledger-db.xxxxxxxxxxxx.ap-northeast-2.rds.amazonaws.com"
DEFAULT_HOST = os.environ.get("PAYLEDGER_DB_HOST", "").strip()
DEFAULT_PORT = "5432"
DEFAULT_USER = "payledger_admin"
DEFAULT_DATABASE = "payledger"
DEFAULT_SSLMODE = "require"

if target.exists():
    raise SystemExit(".env already exists; preserve it and edit locally if a change is needed")

if DEFAULT_HOST:
    host_prompt = f"PostgreSQL host [{DEFAULT_HOST}]: "
else:
    host_prompt = "PostgreSQL host (RDS endpoint; required): "

host = input(host_prompt).strip() or DEFAULT_HOST
port_text = input(f"PostgreSQL port [{DEFAULT_PORT}]: ").strip() or DEFAULT_PORT
user = input(f"DB username [{DEFAULT_USER}]: ").strip() or DEFAULT_USER
database = input(f"DB name [{DEFAULT_DATABASE}]: ").strip() or DEFAULT_DATABASE
sslmode = input(f"SSL mode [{DEFAULT_SSLMODE}]: ").strip() or DEFAULT_SSLMODE

if not host:
    raise SystemExit("RDS endpoint is required. Set PAYLEDGER_DB_HOST or enter the endpoint.")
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

print("Created private .env. Next run: PYTHONPATH=\"$PWD\" venv/bin/python -m alembic upgrade head")
print("Keep .env out of screenshots, source control, and submissions.")
