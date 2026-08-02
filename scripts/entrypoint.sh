#!/usr/bin/env bash
set -euo pipefail
python - <<'PY'
import os, socket, time
host=os.environ.get("POSTGRES_HOST","db")
port=int(os.environ.get("POSTGRES_PORT","5432"))
for _ in range(60):
    try:
        socket.create_connection((host,port),timeout=1).close(); break
    except OSError:
        time.sleep(1)
else:
    raise SystemExit("postgres unavailable")
PY
alembic upgrade head || true
exec "$@"
