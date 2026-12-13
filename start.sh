#!/bin/sh
set -eu
python manage.py migrate --noinput
(
    while true; do
        if python manage.py backup; then sleep 86400; else sleep 3600; fi
    done
) &
(
    while true; do
        python manage.py update_critiques || echo "Weekly critique check failed" >&2
        sleep 3600
    done
) &
exec gunicorn --no-control-socket config.wsgi:application --bind 0.0.0.0:8000 --workers 1 --threads 4 --timeout 90 --access-logfile -
