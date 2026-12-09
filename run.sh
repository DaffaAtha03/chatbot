#!/usr/bin/env bash
cd "$(dirname "$0")/backend" && pip install -q -r requirements.txt && ADMIN_TOKEN="${ADMIN_TOKEN:-admin-demo}" uvicorn main:app --host 0.0.0.0 --port 8000
