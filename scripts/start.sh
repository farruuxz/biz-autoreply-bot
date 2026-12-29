#!/bin/sh
set -e
# Hosts like Render pass the port in $PORT; locally it is 8000.
exec uvicorn app.main:app --host 0.0.0.0 --port "${PORT:-8000}" --proxy-headers --forwarded-allow-ips='*'
