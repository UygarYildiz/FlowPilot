#!/bin/sh
set -eu

# 1) Şema göçleri (worker için FLOWPILOT_SKIP_MIGRATIONS=true ile atlanabilir)
if [ "${FLOWPILOT_SKIP_MIGRATIONS:-false}" != "true" ]; then
    echo "[flowpilot] Running database migrations..."
    alembic upgrade head
fi

# 2) Demo modunda veritabanı boşsa anlık görüntüyü ve demo hesaplarını yükle (API anahtarı gerekmez)
demo_mode_lower=$(printf '%s' "${FLOWPILOT_DEMO_MODE:-false}" | tr '[:upper:]' '[:lower:]')
if [ "${FLOWPILOT_SKIP_MIGRATIONS:-false}" != "true" ] && [ "$demo_mode_lower" = "true" ]; then
    if python -c "
from sqlalchemy import text
from flowpilot.core.db import session_scope
with session_scope() as s:
    count = s.execute(text('SELECT count(*) FROM email')).scalar_one()
raise SystemExit(0 if count == 0 else 1)
"; then
        echo "[flowpilot] Empty database in demo mode — loading demo snapshot..."
        flowpilot demo reset --yes
    fi
fi

exec "$@"
