#!/bin/sh
# Fetch once at start if there is no data yet, then hand over to the CMD (crond).
if [ ! -s /tmp/price-data/prices.csv ]; then
    /usr/bin/python3 /opt/prices/fetch_prices.py -o /tmp/price-data/prices.csv || true
fi
exec "$@"
