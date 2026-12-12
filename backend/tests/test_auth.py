"""Authentication, authorization, rate limiting, CSRF, and user data isolation tests."""

from datetime import timedelta
from fastapi.testclient import TestClient
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.auth.models import PasswordResetToken, User
from app.auth.security import create_access_token, hash_token, utc_now


VALID_INVOICES_CSV = (
    "invoice_id,customer_id,customer_name,invoice_date,due_date,paid_date,amount,currency,payment_terms_days,type\n"
    "INV-A1,CUST-1,Alpha Co,2026-11-01,2026-12-01,,45000,INR,30,B2B\n"
)
VALID_TRANSACTIONS_CSV = (
    "date,inflow,outflow,opening_balance\n"
    "2026-12-01,55000,32000,150000\n"
)


def _csrf_headers(client: TestClient) -> dict[str, str]:
    token = client.cookies.get("csrf_token") or ""
    return {"X-CSRF-Token": token}


def test_protected_routes_require_authentication(anon_client: TestClient) -> None:
    assert anon_client.get("/api/auth/me").status_code == 401
    assert anon_client.get("/forecast?days=30").status_code == 401
    assert anon_client.get("/invoices/risk").status_code == 401
    assert anon_client.get("/alerts").status_code == 401
    resp = anon_client.post(
        "/upload",
        files={
            "invoices": ("invoices.csv", VALID_INVOICES_CSV, "text/csv"),
            "transactions": ("transactions.csv", VALID_TRANSACTIONS_CSV, "text/csv"),
        },
    )
    assert resp.status_code == 401


def test_register_duplicate_password_rules_and_me(anon_client: TestClient) -> None:
    weak_short = anon_client.post(
        "/api/auth/register",
        json={
            "email": "u1@example.com",
            "password": "Ab1",
            "full_name": "Riya",
            "business_name": "Riya Traders",
        },
    )
    assert weak_short.status_code == 422

    weak_common = anon_client.post(
        "/api/auth/register",
        json={
            "email": "u1@example.com",
            "password": "password123",
            "full_name": "Riya",
            "business_name": "Riya Traders",
        },
    )
    assert weak_common.status_code == 422

    reg = anon_client.post(
        "/api/auth/register",
        json={
            "email": "Riya@Example.com",
            "password": "StrongPassword#9",
            "full_name": "Riya Patel",
            "business_name": "Riya Traders",
        },
    )
    assert reg.status_code == 201
    assert reg.json()["user"]["email"] == "riya@example.com"
    assert "access_token" in anon_client.cookies
    assert "refresh_token" in anon_client.cookies
    assert "csrf_token" in anon_client.cookies

    me = anon_client.get("/api/auth/me")
    assert me.status_code == 200
    assert me.json()["business_name"] == "Riya Traders"

    dup = anon_client.post(
        "/api/auth/register",
        json={
            "email": "riya@example.com",
            "password": "StrongPassword#9",
            "full_name": "Riya Patel",
            "business_name": "Riya Traders",
        },
    )
    assert dup.status_code == 409


def test_login_generic_error_and_lockout(anon_client: TestClient) -> None:
    anon_client.post(
        "/api/auth/register",
        json={
            "email": "lock@example.com",
            "password": "ValidUserPass#1",
            "full_name": "Lock User",
            "business_name": "Lock SME",
        },
    )
    anon_client.post("/api/auth/logout", headers=_csrf_headers(anon_client))

    bad_email = anon_client.post(
        "/api/auth/login",
        json={"email": "nobody@example.com", "password": "ValidUserPass#1"},
    )
    bad_pass = anon_client.post(
        "/api/auth/login",
        json={"email": "lock@example.com", "password": "WrongPassword#1"},
    )
    assert bad_email.status_code == 401
    assert bad_pass.status_code == 401
    assert bad_email.json()["detail"] == bad_pass.json()["detail"]

    # Trigger lockout after 5 failed attempts
    for _ in range(4):
        anon_client.post(
            "/api/auth/login",
            json={"email": "lock@example.com", "password": "WrongPassword#1"},
        )

    locked = anon_client.post(
        "/api/auth/login",
        json={"email": "lock@example.com", "password": "ValidUserPass#1"},
    )
    assert locked.status_code == 429


def test_refresh_rotation_expiry_csrf_and_logout(
    anon_client: TestClient, db_session: Session
) -> None:
    reg = anon_client.post(
        "/api/auth/register",
        json={
            "email": "rot@example.com",
            "password": "ValidUserPass#2",
            "full_name": "Rot User",
            "business_name": "Rot SME",
        },
    )
    user_id = reg.json()["user"]["id"]
    first_refresh = anon_client.cookies.get("refresh_token")
    assert first_refresh is not None

    # Simulate expired access token
    expired_access = create_access_token(
        user_id, "owner", expires_delta=timedelta(minutes=-5)
    )
    anon_client.cookies.delete("access_token")
    anon_client.cookies.set("access_token", expired_access, domain="testserver.local")
    assert anon_client.get("/api/auth/me").status_code == 401

    # Refresh without CSRF header fails with 403
    assert anon_client.post("/api/auth/refresh").status_code == 403

    # Refresh with CSRF header succeeds and rotates refresh token
    refreshed = anon_client.post(
        "/api/auth/refresh", headers=_csrf_headers(anon_client)
    )
    assert refreshed.status_code == 200
    second_refresh = anon_client.cookies.get("refresh_token")
    assert second_refresh and second_refresh != first_refresh
    assert anon_client.get("/api/auth/me").status_code == 200

    # Reusing the revoked first refresh token invalidates the session
    anon_client.cookies.delete("refresh_token")
    anon_client.cookies.set("refresh_token", first_refresh, domain="testserver.local")
    reuse = anon_client.post(
        "/api/auth/refresh", headers=_csrf_headers(anon_client)
    )
    assert reuse.status_code == 401

    # Login again and verify logout clears cookies
    anon_client.post(
        "/api/auth/login",
        json={"email": "rot@example.com", "password": "ValidUserPass#2"},
    )
    out = anon_client.post("/api/auth/logout", headers=_csrf_headers(anon_client))
    assert out.status_code == 200
    assert anon_client.get("/api/auth/me").status_code == 401


def test_password_reset_flow_single_use_and_expiry(
    anon_client: TestClient, db_session: Session, capsys
) -> None:
    anon_client.post(
        "/api/auth/register",
        json={
            "email": "reset@example.com",
            "password": "OldPassword#1",
            "full_name": "Reset User",
            "business_name": "Reset SME",
        },
    )
    anon_client.post("/api/auth/logout", headers=_csrf_headers(anon_client))

    forgot = anon_client.post(
        "/api/auth/forgot-password", json={"email": "reset@example.com"}
    )
    assert forgot.status_code == 200
    captured = capsys.readouterr().out
    assert "token=" in captured
    raw_token = captured.split("token=")[-1].strip().splitlines()[0]

    # Reset succeeds
    res = anon_client.post(
        "/api/auth/reset-password",
        json={"token": raw_token, "new_password": "NewPassword#99"},
    )
    assert res.status_code == 200

    # Reusing same token fails
    reused = anon_client.post(
        "/api/auth/reset-password",
        json={"token": raw_token, "new_password": "AnotherPass#88"},
    )
    assert reused.status_code == 400

    # Old password fails, new password succeeds
    assert (
        anon_client.post(
            "/api/auth/login",
            json={"email": "reset@example.com", "password": "OldPassword#1"},
        ).status_code
        == 401
    )
    assert (
        anon_client.post(
            "/api/auth/login",
            json={"email": "reset@example.com", "password": "NewPassword#99"},
        ).status_code
        == 200
    )

    # Expired token fails
    user = db_session.execute(
        select(User).where(User.email == "reset@example.com")
    ).scalar_one()
    expired_raw = "expired-test-token-12345"
    db_session.add(
        PasswordResetToken(
            user_id=user.id,
            token_hash=hash_token(expired_raw),
            expires_at=(utc_now() - timedelta(minutes=5)).strftime("%Y-%m-%dT%H:%M:%SZ"),
            created_at=utc_now().strftime("%Y-%m-%dT%H:%M:%SZ"),
        )
    )
    db_session.commit()
    exp_resp = anon_client.post(
        "/api/auth/reset-password",
        json={"token": expired_raw, "new_password": "ThirdPassword#77"},
    )
    assert exp_resp.status_code == 400


def test_viewer_cannot_upload_and_users_are_isolated(anon_client: TestClient) -> None:
    # Register Viewer
    reg_viewer = anon_client.post(
        "/api/auth/register",
        json={
            "email": "viewer@example.com",
            "password": "StrongRolePass#1",
            "full_name": "Viewer",
            "business_name": "View Co",
            "role": "viewer",
        },
    )
    assert reg_viewer.status_code == 201
    viewer_upload = anon_client.post(
        "/upload",
        headers=_csrf_headers(anon_client),
        files={
            "invoices": ("invoices.csv", VALID_INVOICES_CSV, "text/csv"),
            "transactions": ("transactions.csv", VALID_TRANSACTIONS_CSV, "text/csv"),
        },
    )
    assert viewer_upload.status_code == 403

    # Register Owner A and upload data
    anon_client.post("/api/auth/logout", headers=_csrf_headers(anon_client))
    reg_a = anon_client.post(
        "/api/auth/register",
        json={
            "email": "ownera@example.com",
            "password": "SecureAlpha#2026",
            "full_name": "Owner A",
            "business_name": "A Co",
            "role": "owner",
        },
    )
    assert reg_a.status_code == 201
    owner_upload = anon_client.post(
        "/upload",
        headers=_csrf_headers(anon_client),
        files={
            "invoices": ("invoices.csv", VALID_INVOICES_CSV, "text/csv"),
            "transactions": ("transactions.csv", VALID_TRANSACTIONS_CSV, "text/csv"),
        },
    )
    assert owner_upload.status_code == 200
    assert anon_client.get("/forecast?days=30").status_code == 200

    # Register Owner B and verify B sees 404 (isolated from Owner A)
    anon_client.post("/api/auth/logout", headers=_csrf_headers(anon_client))
    reg_b = anon_client.post(
        "/api/auth/register",
        json={
            "email": "ownerb@example.com",
            "password": "SecureBeta#2026",
            "full_name": "Owner B",
            "business_name": "B Co",
            "role": "owner",
        },
    )
    assert reg_b.status_code == 201
    assert anon_client.get("/forecast?days=30").status_code == 404
    assert anon_client.get("/invoices/risk").status_code == 404
