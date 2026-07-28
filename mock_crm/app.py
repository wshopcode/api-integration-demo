import os
import secrets
import time

from dotenv import load_dotenv
from flask import Flask, jsonify, request

from mock_crm.ratelimit import RateLimiter
from mock_crm.seed import seed_store
from mock_crm.store import CrmStore

load_dotenv()

TOKEN_TTL_SECONDS = 3600
PAGE_SIZE_DEFAULT = 100


def create_app(rate_limit_per_min: int | None = None) -> Flask:
    app = Flask(__name__)
    app.store = CrmStore()
    app.rate_limiter = RateLimiter(
        rate_limit_per_min or int(os.environ.get("CRM_RATE_LIMIT_PER_MIN", "1000"))
    )
    app.tokens: dict[str, float] = {}
    client_id = os.environ.get("CRM_CLIENT_ID", "demo-client")
    client_secret = os.environ.get("CRM_CLIENT_SECRET", "demo-secret")

    def issue_token() -> str:
        token = secrets.token_hex(16)
        app.tokens[token] = time.time() + TOKEN_TTL_SECONDS
        return token

    def token_is_valid(token: str) -> bool:
        expiry = app.tokens.get(token)
        return expiry is not None and expiry > time.time()

    def is_authorized() -> bool:
        auth = request.headers.get("Authorization", "")
        if not auth.startswith("Bearer "):
            return False
        return token_is_valid(auth[len("Bearer "):])

    @app.post("/oauth/token")
    def oauth_token():
        data = request.form or request.get_json(silent=True) or {}
        if (
            data.get("grant_type") != "client_credentials"
            or data.get("client_id") != client_id
            or data.get("client_secret") != client_secret
        ):
            return jsonify({"error": "invalid_client"}), 401
        return jsonify({
            "access_token": issue_token(),
            "token_type": "bearer",
            "expires_in": TOKEN_TTL_SECONDS,
        })

    def list_records(object_type: str):
        if not is_authorized():
            return jsonify({"error": "unauthorized"}), 401
        if not app.rate_limiter.allow():
            resp = jsonify({"error": "rate_limited"})
            resp.status_code = 429
            resp.headers["Retry-After"] = "1"
            return resp

        since = request.args.get("since")
        page = int(request.args.get("page", 1))
        page_size = int(request.args.get("page_size", PAGE_SIZE_DEFAULT))
        records = app.store.query(object_type, since=since)
        start = (page - 1) * page_size
        end = start + page_size
        return jsonify({
            "results": records[start:end],
            "page": page,
            "page_size": page_size,
            "total": len(records),
            "has_more": end < len(records),
        })

    @app.get("/contacts")
    def get_contacts():
        return list_records("contacts")

    @app.get("/companies")
    def get_companies():
        return list_records("companies")

    @app.get("/deals")
    def get_deals():
        return list_records("deals")

    # --- Admin surface ---------------------------------------------------
    # Not part of the CRM's "real" API -- used by scripts/generate_crm_seed.py
    # and scripts/mutate_demo_data.py to drive and mutate the demo dataset.

    @app.post("/admin/seed")
    def admin_seed():
        body = request.get_json(force=True) or {}
        app.store.reset()
        app.tokens.clear()
        counts = seed_store(
            app.store,
            n_contacts=body.get("n_contacts", 500),
            seed=body.get("seed", 42),
            blank_email_count=body.get("blank_email_count", 3),
        )
        return jsonify(counts)

    @app.post("/admin/update/<object_type>/<record_id>")
    def admin_update(object_type, record_id):
        fields = request.get_json(force=True) or {}
        record = app.store.update_fields(object_type, record_id, fields)
        if record is None:
            return jsonify({"error": "not_found"}), 404
        return jsonify(record)

    @app.post("/admin/delete/<object_type>/<record_id>")
    def admin_delete(object_type, record_id):
        record = app.store.soft_delete(object_type, record_id)
        if record is None:
            return jsonify({"error": "not_found"}), 404
        return jsonify(record)

    @app.post("/admin/create/<object_type>")
    def admin_create(object_type):
        body = request.get_json(force=True) or {}
        body.setdefault("id", app.store.next_id(object_type))
        body.setdefault("isDeleted", False)
        return jsonify(app.store.upsert(object_type, body))

    @app.post("/admin/rate-limit")
    def admin_rate_limit():
        body = request.get_json(force=True) or {}
        if "limit_per_min" in body:
            app.rate_limiter.set_limit(body["limit_per_min"])
        if "force_block" in body:
            app.rate_limiter.force_block(body["force_block"])
        return jsonify({"ok": True})

    @app.get("/admin/state")
    def admin_state():
        return jsonify(app.store.counts())

    @app.get("/admin/list/<object_type>")
    def admin_list(object_type):
        return jsonify(app.store.query(object_type))

    return app


if __name__ == "__main__":
    port = int(os.environ.get("MOCK_CRM_PORT", "8089"))
    create_app().run(host="0.0.0.0", port=port)
