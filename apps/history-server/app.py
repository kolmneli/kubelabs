"""History data server: stores daily electricity prices as JSON objects in Garage (S3).

GET  /api/prices?day=YYYY-MM-DD   -> stored prices for that day (404 if none)
POST /api/prices?day=YYYY-MM-DD   -> store the JSON body for that day
GET  /                            -> health check

Configuration (environment): GARAGE_URI, ACCESS_KEY, SECRET_KEY, optional BUCKET.
"""
import datetime as dt
import json
import logging
import os
import threading

import boto3
from botocore.client import Config
from botocore.exceptions import ClientError
from flask import Flask, abort, jsonify, request

BUCKET = os.environ.get("BUCKET", "price-data")

app = Flask(__name__)
log = logging.getLogger("history-server")

s3 = boto3.client(
    "s3",
    endpoint_url=os.environ["GARAGE_URI"],
    aws_access_key_id=os.environ["ACCESS_KEY"],
    aws_secret_access_key=os.environ["SECRET_KEY"],
    region_name="garage",
    config=Config(signature_version="s3v4", s3={"addressing_style": "path"}),
)

_bucket_ready = False
_bucket_lock = threading.Lock()


def ensure_bucket() -> None:
    """Create the bucket on first use if it does not exist yet."""
    global _bucket_ready
    if _bucket_ready:
        return
    with _bucket_lock:
        if _bucket_ready:
            return
        try:
            s3.head_bucket(Bucket=BUCKET)
        except ClientError as exc:
            if exc.response["Error"]["Code"] not in ("404", "NoSuchBucket", "NotFound"):
                raise
            log.info("bucket %s not found, creating it", BUCKET)
            s3.create_bucket(Bucket=BUCKET)
        _bucket_ready = True


def day_param() -> str:
    day = request.args.get("day", "")
    try:
        return dt.date.fromisoformat(day).isoformat()
    except ValueError:
        abort(400, description="query parameter 'day' must be YYYY-MM-DD")


def object_key(day: str) -> str:
    return f"{day}.json"


@app.get("/")
def health():
    return jsonify(status="ok")


@app.get("/api/prices")
def get_prices():
    day = day_param()
    ensure_bucket()
    try:
        obj = s3.get_object(Bucket=BUCKET, Key=object_key(day))
    except ClientError as exc:
        if exc.response["Error"]["Code"] in ("NoSuchKey", "404"):
            abort(404, description=f"no prices stored for {day}")
        raise
    return app.response_class(obj["Body"].read(), mimetype="application/json")


@app.post("/api/prices")
def post_prices():
    day = day_param()
    records = request.get_json(silent=True)
    if not isinstance(records, list):
        abort(400, description="body must be a JSON array of price records")
    ensure_bucket()
    s3.put_object(
        Bucket=BUCKET,
        Key=object_key(day),
        Body=json.dumps(records).encode(),
        ContentType="application/json",
    )
    log.info("stored %d records for %s", len(records), day)
    return jsonify(day=day, stored=len(records)), 201


@app.errorhandler(400)
@app.errorhandler(404)
def json_error(err):
    return jsonify(error=err.description), err.code
