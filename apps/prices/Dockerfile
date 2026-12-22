# Electricity price fetcher: runs fetch_prices.py from cron inside the container.
ARG BASE_IMAGE=registry.hpc.ut.ee/mirror/library/alpine:latest
FROM ${BASE_IMAGE}

# fetch_prices.py uses only the standard library; tzdata provides Europe/Tallinn for zoneinfo.
RUN apk add --no-cache python3 tzdata

COPY fetch_prices.py /opt/prices/fetch_prices.py
COPY entrypoint.sh /opt/prices/entrypoint.sh
RUN mkdir -p /tmp/price-data/ \
 && chmod 0755 /opt/prices/fetch_prices.py /opt/prices/entrypoint.sh

COPY cronjobs /etc/crontabs/root
RUN chown root:root /etc/crontabs/root && chmod 0600 /etc/crontabs/root

VOLUME ["/tmp/price-data"]
ENTRYPOINT ["/opt/prices/entrypoint.sh"]
CMD ["crond", "-f", "-d", "8"]
