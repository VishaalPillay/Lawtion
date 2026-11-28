#!/bin/sh
# Container entrypoint: apply migrations, then serve API + SPA on $PORT (default 3000).
set -e
alembic upgrade head
exec uvicorn lawtion.main:app --host 0.0.0.0 --port "${PORT:-3000}" \
  --proxy-headers --forwarded-allow-ips='*'
