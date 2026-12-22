# History data server (lab 5): Flask + boto3, served by gunicorn on port 8080.
ARG BASE_IMAGE=registry.hpc.ut.ee/mirror/library/alpine:latest
FROM ${BASE_IMAGE}

RUN apk add --no-cache python3 py3-pip \
 && python3 -m venv /venv

COPY requirements.txt /opt/history-server/requirements.txt
RUN /venv/bin/pip install --no-cache-dir -r /opt/history-server/requirements.txt

COPY app.py /opt/history-server/app.py

RUN adduser -D -H -u 10001 app
USER 10001
WORKDIR /opt/history-server
EXPOSE 8080
CMD ["/venv/bin/gunicorn", "--bind", "0.0.0.0:8080", "--workers", "2", "--access-logfile", "-", "app:app"]
