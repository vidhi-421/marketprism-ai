"""All outbound requests intercepted. Only disposable loopback SQL is permitted."""

import hmac
import json
import os
from contextlib import nullcontext
from pathlib import Path
from secrets import token_hex
from uuid import uuid4

import httpx
import psycopg
import pytest
from fastapi import HTTPException
from fastapi.testclient import TestClient

from app.adapters import kapso
from app.adapters.whatsapp import MockWhatsAppTransport
from app.db import store
from app.main import app
from app.services import sandbox

NUMBER = "12345"
PHONE = "+1" + "0" * 10
ROOT = "/v1/notifications"


@pytest.fixture
def intercepted(monkeypatch):
    calls = []
    for name, value in {
        "APP_ENV": "development",
        "KAPSO_MODE": "sandbox",
        "WHATSAPP_PROVIDER": "kapso",
        "KAPSO_ENABLED": "true",
        "KAPSO_PHONE_NUMBER_ID": NUMBER,
        "KAPSO_API_KEY": token_hex(),
        "KAPSO_WEBHOOK_SECRET": token_hex(),
    }.items():
        monkeypatch.setenv(name, value)
    monkeypatch.setattr(kapso, "sleep", lambda _: None)

    def handle(_, request):
        calls.append(request)
        if request.method == "GET":
            return httpx.Response(200, json={"id": NUMBER, "account_mode": "SANDBOX"})
        return httpx.Response(200, json={"messages": [{"id": "wamid.test"}]})

    monkeypatch.setattr(httpx.HTTPTransport, "handle_request", handle)
    return calls


def send():
    return kapso.KapsoSandbox().send(
        recipient=PHONE, body="DEMO", key=kapso.fingerprint("event"), consented=True
    )


@pytest.mark.parametrize(
    ("name", "value"),
    [
        ("KAPSO_ENABLED", "false"),
        ("KAPSO_API_KEY", ""),
        ("KAPSO_PHONE_NUMBER_ID", ""),
        ("KAPSO_MODE", "production"),
        ("APP_ENV", "production"),
        ("WHATSAPP_PROVIDER", "mock"),
    ],
)
def test_mock_fallback(intercepted, monkeypatch, name, value):
    monkeypatch.setenv(name, value)
    assert isinstance(kapso.provider(), MockWhatsAppTransport)
    assert send() == ("blocked", None)
    assert not intercepted


def test_request_and_acceptance(intercepted):
    assert send() == ("accepted", kapso.fingerprint("wamid.test"))
    preflight, post = intercepted
    assert preflight.url.params["fields"] == "id,account_mode"
    assert post.method == "POST" and post.url.host == "api.kapso.ai"
    assert post.url.path == f"/meta/whatsapp/v24.0/{NUMBER}/messages"
    assert "x-api-key" in post.headers
    assert post.headers["x-idempotency-key"] == kapso.fingerprint("event")
    assert json.loads(post.content) == dict(
        messaging_product="whatsapp",
        recipient_type="individual",
        type="text",
        to=PHONE[1:],
        text={"body": "DEMO", "preview_url": False},
    )


@pytest.mark.parametrize(
    "failure", ["live", "timeout", "reject", "limit", "malformed", "transient"]
)
def test_fail_closed(intercepted, monkeypatch, failure):
    posts = []

    def handle(_, request):
        if request.method == "GET":
            return httpx.Response(
                200,
                json={
                    "id": NUMBER,
                    "account_mode": "LIVE" if failure == "live" else "SANDBOX",
                },
            )
        posts.append(request.headers["x-idempotency-key"])
        if failure == "timeout":
            raise httpx.ReadTimeout("private detail")
        if failure == "transient" and len(posts) == 2:
            return httpx.Response(200, json={"messages": [{"id": "wamid.retry"}]})
        return httpx.Response(
            {"reject": 403, "malformed": 200}.get(failure, 429), json={}
        )

    monkeypatch.setattr(httpx.HTTPTransport, "handle_request", handle)
    state, _ = send()
    assert state == {
        "malformed": "unknown",
        "timeout": "unknown",
        "transient": "accepted",
    }.get(failure, "failed")
    assert len(posts) == {"live": 0, "limit": 3, "transient": 2}.get(failure, 1)
    assert len(set(posts)) <= 1


def signed(value):
    body = json.dumps(
        {
            "object": "whatsapp_business_account",
            "entry": [
                {
                    "changes": [
                        {
                            "field": "messages",
                            "value": {"metadata": {"phone_number_id": NUMBER}, **value},
                        }
                    ]
                }
            ],
        }
    ).encode()
    signature = hmac.digest(
        os.environ["KAPSO_WEBHOOK_SECRET"].encode(), body, "sha256"
    ).hex()
    return body, signature


def test_signed_webhook(intercepted, monkeypatch):
    client = TestClient(app)
    endpoint = ROOT + "/webhook/kapso"
    body, sig = signed(
        {
            "messages": [
                {"id": "a", "from": PHONE[1:], "type": "text", "text": {"body": "STOP"}}
            ]
        }
    )
    monkeypatch.setenv("PRIVATE_USERS", "{}")
    seen = []
    monkeypatch.setattr(sandbox, "receive", seen.extend)
    headers = {"X-Webhook-Signature": sig}
    assert (
        client.post(endpoint, content=body + b" ", headers=headers).status_code == 401
    )
    assert not seen
    assert client.post(endpoint, content=body, headers=headers).status_code == 200
    assert seen == [(PHONE, kapso.fingerprint("a"), "revoked")]
    assert (
        client.post(endpoint, content=b"x" * 65537, headers=headers).status_code == 413
    )
    monkeypatch.delenv("KAPSO_WEBHOOK_SECRET")
    assert client.post(endpoint, content=body, headers=headers).status_code == 503


def test_self_test_requires_confirmation(intercepted, monkeypatch):
    uid = str(uuid4())
    token = token_hex()
    monkeypatch.setenv("PRIVATE_USERS", json.dumps({uid: kapso.fingerprint(token)}))
    client = TestClient(app)
    data = dict(event_id=str(uuid4()), category="news")
    assert client.post(ROOT + "/sandbox", json=data).status_code == 401
    client.headers["Authorization"] = "Bearer " + token
    assert client.post(ROOT + "/sandbox", json=data).status_code == 403
    assert (
        client.post(ROOT + "/sandbox", json=data | {"recipient": "other"}).status_code
        == 422
    )
    assert not intercepted


def test_sandbox_ledger_and_revocation(intercepted, monkeypatch, caplog):
    url = os.getenv("TEST_DATABASE_URL")
    if not url:
        pytest.skip("Disposable loopback PostgreSQL required")
    monkeypatch.setenv("DATABASE_URL", url)
    assert store.local_demo()
    a, b = str(uuid4()), str(uuid4())
    monkeypatch.setenv(
        "PRIVATE_USERS", json.dumps({a: token_hex(32), b: token_hex(32)})
    )
    caplog.set_level("INFO")
    with psycopg.connect(url) as db:
        try:
            store.migrate(db)
            sql = Path(store.__file__).parent
            if (
                db.execute(
                    "select to_regclass('marketprism.notification_profiles')"
                ).fetchone()[0]
                is None
            ):
                db.execute((sql / "009_notifications.sql").read_text())
            db.execute((sql / "010_kapso_sandbox.sql").read_text())
            monkeypatch.setattr(sandbox, "connection", lambda: nullcontext(db))
            for uid, phone in [(a, PHONE), (b, PHONE[:-1] + "2")]:
                db.execute(
                    """insert into marketprism.notification_profiles
                    (user_id,phone_e164,phone_verified,consent,language,categories,quiet_start_ist,quiet_end_ist,daily_cap)
                    values(%s,%s,true,%s,'hinglish','["news"]','00:00','00:00',1)""",
                    (uid, phone, uid == a),
                )
            event = str(uuid4())
            assert sandbox.dispatch(b, event, "news")["status"] == "blocked_no_consent"
            assert (
                sandbox.dispatch(a, event, "weekly_report")["status"]
                == "skipped_category"
            )
            assert not intercepted
            result = sandbox.dispatch(a, event, "news")
            assert result["status"] == "accepted" and not result["delivered"]
            assert "ka test" in json.loads(intercepted[-1].content)["text"]["body"]
            assert sandbox.dispatch(a, event, "news")["status"] == "duplicate"
            assert (
                sandbox.dispatch(a, str(uuid4()), "news")["status"]
                == "blocked_daily_cap"
            )
            with pytest.raises(HTTPException) as exc:
                sandbox.status(b, event)
            assert exc.value.status_code == 404
            assert not db.execute(
                "select user_id from marketprism.kapso_events"
            ).fetchall()
            # A valid signature for a different verified phone must not
            # acknowledge a message issued to the first user.
            for wrong in (PHONE[1:-1] + "2", PHONE[1:-1] + "3"):
                body, sig = signed(
                    {
                        "statuses": [
                            {
                                "id": "wamid.test",
                                "recipient_id": wrong,
                                "status": "delivered",
                            }
                        ]
                    }
                )
                sandbox.receive(kapso.normalize(body, sig))
                assert sandbox.status(a, event)["status"] == "accepted"
            for state in ("delivered", "sent", "delivered"):
                body, sig = signed(
                    {
                        "statuses": [
                            {
                                "id": "wamid.test",
                                "recipient_id": PHONE[1:],
                                "status": state,
                            }
                        ]
                    }
                )
                sandbox.receive(kapso.normalize(body, sig))
            assert sandbox.status(a, event)["delivered"]
            # The fixture shares one connection. Finish in the owner's RLS scope
            # before counting the owner's deduplicated confirmations below.
            assert sandbox.latest_confirmation(b) is None
            assert sandbox.latest_confirmation(a)[0] == "delivered"
            assert (
                db.execute(
                    "select count(*) from marketprism.kapso_events where status='delivered'"
                ).fetchone()[0]
                == 1
            )
            sandbox.receive([(PHONE, kapso.fingerprint("stop"), "revoked")])
            assert (
                sandbox.dispatch(a, str(uuid4()), "news")["status"]
                == "blocked_no_consent"
            )
            assert len(intercepted) == 2
            assert all(
                s not in caplog.text
                for s in (a, b, PHONE, event, "wamid.test", "ka test")
            )
        finally:
            db.rollback()


@pytest.mark.parametrize("state", ["received", "sent", "delivered", "read", "failed"])
def test_native_v2_subscription(intercepted, monkeypatch, state):
    inbound = state == "received"
    received = []
    monkeypatch.setattr(sandbox, "receive", received.extend)
    message = {
        "id": "wamid.test",
        "type": "text",
        "text": {"body": "STOP"},
        ("from" if inbound else "to"): PHONE[1:],
        "kapso": {"direction": "inbound" if inbound else "outbound", "status": state},
    }

    def request(number, event):
        data = json.dumps({"phone_number_id": number, "message": message}).encode()
        signature = hmac.new(
            os.environ["KAPSO_WEBHOOK_SECRET"].encode(), data, "sha256"
        ).hexdigest()
        return TestClient(app).post(
            ROOT + "/webhook/kapso",
            content=data,
            headers={
                "X-Webhook-Signature": signature,
                "X-Webhook-Event": "whatsapp.message." + event,
            },
        )

    assert request("wrong", state).status_code == 400
    assert request(NUMBER, "failed" if inbound else "received").status_code == 400
    assert not received
    assert request(NUMBER, state).status_code == 200
    assert received == [
        (PHONE, kapso.fingerprint("wamid.test"), "revoked" if inbound else state)
    ]
    assert not intercepted
