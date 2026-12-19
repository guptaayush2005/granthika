import os
import sys
from datetime import datetime, timedelta, timezone
from pathlib import Path
from urllib.parse import parse_qs, urlparse

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker

BACKEND_DIR = Path(__file__).resolve().parent.parent / "backend"
sys.path.insert(0, str(BACKEND_DIR))

TEST_DB_URL = "sqlite:///./test_auth_personal.db"
os.environ["DATABASE_URL"] = TEST_DB_URL
os.environ["RATE_LIMIT_REQUESTS"] = "5000"

from app.database import Base, get_db  # noqa: E402
from app.main import app  # noqa: E402
from app.models import OtpVerification, User  # noqa: E402
from app.routers import auth as auth_router  # noqa: E402
from app.services.seed_service import ensure_seed_data  # noqa: E402

connect_args = {"check_same_thread": False}
test_engine = create_engine(TEST_DB_URL, connect_args=connect_args)
TestingSessionLocal = sessionmaker(autocommit=False, autoflush=False, bind=test_engine)


def override_get_db():
    db = TestingSessionLocal()
    try:
        yield db
    finally:
        db.close()


@pytest.fixture(scope="module", autouse=True)
def setup_auth_test_db():
    prev_override = app.dependency_overrides.get(get_db)
    app.dependency_overrides[get_db] = override_get_db
    Base.metadata.drop_all(bind=test_engine)
    Base.metadata.create_all(bind=test_engine)
    db = TestingSessionLocal()
    try:
        ensure_seed_data(db)
    finally:
        db.close()
    yield
    if prev_override is not None:
        app.dependency_overrides[get_db] = prev_override
    else:
        app.dependency_overrides.pop(get_db, None)
    Base.metadata.drop_all(bind=test_engine)
    test_engine.dispose()
    db_file = Path("test_auth_personal.db")
    if db_file.exists():
        try:
            db_file.unlink()
        except PermissionError:
            pass


def make_client() -> TestClient:
    return TestClient(app)


def test_registration_validation_duplicate_and_otp_lifecycle():
    c = make_client()

    # Missing mandatory Roll No / Branch / Year rejected (422)
    missing_fields = c.post(
        "/api/auth/register",
        json={
            "full_name": "Missing Academic",
            "email": "missing@example.com",
            "password": "Password@123",
            "confirm_password": "Password@123",
            "send_otp": True,
        },
    )
    assert missing_fields.status_code == 422

    # Password mismatch rejected
    bad = c.post(
        "/api/auth/register",
        json={
            "full_name": "Mismatch User",
            "email": "mismatch@example.com",
            "enrollment_number": "2026CSE001",
            "branch_name": "CSE",
            "academic_year": "1st Year",
            "password": "Password@123",
            "confirm_password": "Password@999",
            "send_otp": True,
        },
    )
    assert bad.status_code == 422

    # Valid OTP registration with mandatory Name, Roll No, Branch, Year
    reg = c.post(
        "/api/auth/register",
        json={
            "full_name": "Ananya Verma",
            "email": "ananya.verma@example.com",
            "phone": "+919876543210",
            "enrollment_number": "2024CSE1099",
            "branch_name": "CSE",
            "academic_year": "3rd Year",
            "password": "Password@123",
            "confirm_password": "Password@123",
            "role_code": "student",
            "send_otp": True,
        },
    )
    assert reg.status_code == 200, reg.text
    reg_data = reg.json()
    assert reg_data["otp_required"] is True
    assert reg_data["email_sent"] is False
    assert isinstance(reg_data["email_sent"], bool)
    otp_code = reg_data["dev_otp"]
    assert len(otp_code) == 6

    # Duplicate email prevented
    dup = c.post(
        "/api/auth/register",
        json={
            "full_name": "Another Name",
            "email": "ananya.verma@example.com",
            "enrollment_number": "2024CSE1099",
            "branch_name": "CSE",
            "academic_year": "3rd Year",
            "password": "Password@123",
            "confirm_password": "Password@123",
            "send_otp": True,
        },
    )
    assert dup.status_code == 400

    # Password & OTP must NOT be stored in plain text
    db = TestingSessionLocal()
    try:
        user_row = db.query(User).filter(User.email == "ananya.verma@example.com").first()
        assert user_row is not None
        assert user_row.password_hash.startswith("$2")
        assert user_row.is_verified is False

        otp_row = db.query(OtpVerification).filter(OtpVerification.email == "ananya.verma@example.com").first()
        assert otp_row is not None
        assert otp_row.otp_hash != otp_code
        assert len(otp_row.otp_hash) == 64  # HMAC-SHA256 hex digest
    finally:
        db.close()

    # Login blocked before OTP verification
    blocked_login = c.post(
        "/api/auth/login",
        json={"username_or_email": "ananya.verma@example.com", "password": "Password@123"},
    )
    assert blocked_login.status_code == 403

    # Cooldown enforced on immediate resend
    cd = c.post("/api/auth/resend-otp", json={"email": "ananya.verma@example.com", "purpose": "register"})
    assert cd.status_code == 429

    # Wrong OTP decrements remaining attempts
    wrong = c.post(
        "/api/auth/verify-otp",
        json={"email": "ananya.verma@example.com", "otp": "000000", "purpose": "register"},
    )
    assert wrong.status_code == 400

    # Correct OTP activates account & issues JWT + cookies
    ok = c.post(
        "/api/auth/verify-otp",
        json={"email": "ananya.verma@example.com", "otp": otp_code, "purpose": "register"},
    )
    assert ok.status_code == 200, ok.text
    assert ok.json()["access_token"]
    assert ok.json()["user"]["is_verified"] is True

    # Mandatory academic fields visible in personal profile
    prof_res = c.get("/api/personal/profile", headers={"Authorization": f"Bearer {ok.json()['access_token']}"})
    assert prof_res.status_code == 200
    assert prof_res.json()["roll_number"] == "2024CSE1099"
    assert prof_res.json()["branch_name"] == "CSE"
    assert prof_res.json()["academic_year"] == "3rd Year"

    # Now login works with email + password
    logged = c.post(
        "/api/auth/login",
        json={"username_or_email": "ananya.verma@example.com", "password": "Password@123"},
    )
    assert logged.status_code == 200


def test_otp_expiry_and_attempt_limits():
    c = make_client()
    reg = c.post(
        "/api/auth/register",
        json={
            "full_name": "OTP Limit User",
            "email": "otplimit@example.com",
            "enrollment_number": "2024ECE001",
            "branch_name": "ECE",
            "academic_year": "2nd Year",
            "password": "Password@123",
            "confirm_password": "Password@123",
            "send_otp": True,
        },
    )
    assert reg.status_code == 200
    valid_otp = reg.json()["dev_otp"]

    # Exceed attempt limit
    wrong_guess = "999999" if valid_otp != "999999" else "888888"
    for idx in range(4):
        r = c.post("/api/auth/verify-otp", json={"email": "otplimit@example.com", "otp": wrong_guess, "purpose": "register"})
        assert r.status_code == 400, f"Attempt {idx+1}: {r.text}"
    locked = c.post("/api/auth/verify-otp", json={"email": "otplimit@example.com", "otp": wrong_guess, "purpose": "register"})
    assert locked.status_code == 429

    # Bypass cooldown directly in DB, force resend, then expire OTP and verify rejection
    db = TestingSessionLocal()
    try:
        row = db.query(OtpVerification).filter(OtpVerification.email == "otplimit@example.com").order_by(OtpVerification.id.desc()).first()
        row.resend_available_at = datetime.now(timezone.utc).replace(tzinfo=None) - timedelta(seconds=5)
        db.commit()
    finally:
        db.close()

    res = c.post("/api/auth/resend-otp", json={"email": "otplimit@example.com", "purpose": "register"})
    assert res.status_code == 200
    fresh_otp = res.json()["dev_otp"]

    db = TestingSessionLocal()
    try:
        row = db.query(OtpVerification).filter(OtpVerification.email == "otplimit@example.com").order_by(OtpVerification.id.desc()).first()
        row.expires_at = datetime.now(timezone.utc).replace(tzinfo=None) - timedelta(minutes=1)
        db.commit()
    finally:
        db.close()

    expired = c.post("/api/auth/verify-otp", json={"email": "otplimit@example.com", "otp": fresh_otp, "purpose": "register"})
    assert expired.status_code == 400
    assert "expired" in expired.json()["detail"].lower()


def test_cookie_auth_csrf_protection_and_logout():
    # Protected route rejects unauthenticated client
    anon = make_client()
    assert anon.get("/api/personal/profile").status_code == 401
    assert anon.get("/api/auth/me").status_code == 401

    c = make_client()
    login = c.post(
        "/api/auth/login",
        json={"username_or_email": "ananya.verma@example.com", "password": "Password@123"},
    )
    assert login.status_code == 200
    assert "eg_access_token" in c.cookies
    csrf_tok = c.cookies.get("eg_csrf_token")
    assert csrf_tok

    # Cookie-based GET succeeds without Authorization header
    me_res = c.get("/api/personal/profile")
    assert me_res.status_code == 200
    assert me_res.json()["email"] == "ananya.verma@example.com"

    # Cookie-based state mutation WITHOUT X-CSRF-Token must fail (403)
    csrf_fail = c.put("/api/personal/profile", json={"bio": "Should be blocked"})
    assert csrf_fail.status_code == 403

    # Cookie-based state mutation WITH X-CSRF-Token succeeds
    csrf_ok = c.put(
        "/api/personal/profile",
        headers={"X-CSRF-Token": csrf_tok},
        json={"bio": "Distributed Systems & Poetry", "reading_goal_books": 24},
    )
    assert csrf_ok.status_code == 200
    assert csrf_ok.json()["reading_goal_books"] == 24

    # Logout clears cookies so subsequent protected calls return 401
    out = c.post("/api/auth/logout", headers={"X-CSRF-Token": csrf_tok})
    assert out.status_code == 200
    assert c.get("/api/personal/profile").status_code == 401


def test_forgot_and_reset_password_via_otp():
    c = make_client()
    fp = c.post("/api/auth/forgot-password", json={"email": "ananya.verma@example.com"})
    assert fp.status_code == 200
    otp = fp.json()["dev_otp"]

    rp = c.post(
        "/api/auth/reset-password",
        json={
            "email": "ananya.verma@example.com",
            "otp": otp,
            "new_password": "ResetPass@2026",
            "confirm_password": "ResetPass@2026",
        },
    )
    assert rp.status_code == 200

    assert c.post(
        "/api/auth/login",
        json={"username_or_email": "ananya.verma@example.com", "password": "Password@123"},
    ).status_code == 401
    assert c.post(
        "/api/auth/login",
        json={"username_or_email": "ananya.verma@example.com", "password": "ResetPass@2026"},
    ).status_code == 200


def test_google_oauth_new_and_existing_user_linking(monkeypatch):
    monkeypatch.setattr(auth_router.settings, "GOOGLE_CLIENT_ID", "test-google-client-id")
    monkeypatch.setattr(auth_router.settings, "GOOGLE_CLIENT_SECRET", "test-google-secret")

    async def fake_google_userinfo(code: str, redirect_uri: str) -> dict:
        if code == "new-user-code":
            return {
                "id": "google-sub-9001",
                "email": "google.reader@example.com",
                "verified_email": True,
                "name": "Google Reader",
                "picture": "https://example.com/avatar.png",
            }
        return {
            "id": "google-sub-9002",
            "email": "ananya.verma@example.com",
            "verified_email": True,
            "name": "Ananya Verma",
        }

    monkeypatch.setattr(auth_router, "_fetch_google_userinfo", fake_google_userinfo)

    c = make_client()
    cfg = c.get("/api/auth/google/config")
    assert cfg.status_code == 200 and cfg.json()["enabled"] is True

    # Start OAuth login (captures CSRF state cookie + redirect)
    start = c.get("/api/auth/google/login", follow_redirects=False)
    assert start.status_code == 302
    assert "accounts.google.com" in start.headers["location"]
    state = parse_qs(urlparse(start.headers["location"]).query)["state"][0]

    # Tampered state rejected
    bad_cb = c.get(f"/api/auth/google/callback?code=new-user-code&state=tampered", follow_redirects=False)
    assert bad_cb.status_code == 403

    # Valid new-user callback auto-creates active verified user & redirects with one-time oauth_code
    cb = c.get(f"/api/auth/google/callback?code=new-user-code&state={state}", follow_redirects=False)
    assert cb.status_code == 302
    oauth_code = parse_qs(urlparse(cb.headers["location"]).query)["oauth_code"][0]

    ex = c.post("/api/auth/google/exchange", json={"code": oauth_code})
    assert ex.status_code == 200
    assert ex.json()["user"]["email"] == "google.reader@example.com"
    assert ex.json()["user"]["auth_provider"] == "google"

    # Existing verified email account linking
    c2 = make_client()
    s2 = c2.get("/api/auth/google/login", follow_redirects=False)
    st2 = parse_qs(urlparse(s2.headers["location"]).query)["state"][0]
    cb2 = c2.get(f"/api/auth/google/callback?code=link-existing&state={st2}", follow_redirects=False)
    assert cb2.status_code == 302
    code2 = parse_qs(urlparse(cb2.headers["location"]).query)["oauth_code"][0]
    ex2 = c2.post("/api/auth/google/exchange", json={"code": code2})
    assert ex2.status_code == 200
    assert ex2.json()["user"]["email"] == "ananya.verma@example.com"
    assert ex2.json()["user"]["auth_provider"] == "hybrid"


def test_personal_library_user_data_isolation():
    c_a = make_client()
    tok_a = c_a.post(
        "/api/auth/login",
        json={"username_or_email": "ananya.verma@example.com", "password": "ResetPass@2026"},
    ).json()["access_token"]
    h_a = {"Authorization": f"Bearer {tok_a}"}

    # Find a real seeded book from public OPAC
    opac = c_a.get("/api/opac/search").json()
    assert opac["count"] >= 1
    book_id = opac["items"][0]["id"]

    saved = c_a.post("/api/personal/saved-books", headers=h_a, json={"book_id": book_id, "notes": "Must read"})
    assert saved.status_code == 201
    saved_id = saved.json()["id"]

    rh = c_a.post(
        "/api/personal/reading-history",
        headers=h_a,
        json={"book_id": book_id, "progress_percent": 60, "status": "reading", "notes": "Chapter 4"},
    )
    assert rh.status_code == 201
    rh_id = rh.json()["id"]

    # Verify /api/personal/dashboard & /api/personal/my-books work cleanly
    dash = c_a.get("/api/personal/dashboard", headers=h_a)
    assert dash.status_code == 200 and dash.json()["stats"]["saved_books"] >= 1
    my_b = c_a.get("/api/personal/my-books", headers=h_a)
    assert my_b.status_code == 200 and len(my_b.json()["saved"]) >= 1

    # Login as different student user ("student1")
    c_b = make_client()
    tok_b = c_b.post(
        "/api/auth/login",
        json={"username_or_email": "student1", "password": "Student@123"},
    ).json()["access_token"]
    h_b = {"Authorization": f"Bearer {tok_b}"}

    # User B must NOT see User A's saved books or reading history
    assert all(x["id"] != saved_id for x in c_b.get("/api/personal/saved-books", headers=h_b).json())
    assert all(x["id"] != rh_id for x in c_b.get("/api/personal/reading-history", headers=h_b).json())

    # User B must be blocked (403) from deleting User A's private records
    assert c_b.delete(f"/api/personal/saved-books/{saved_id}", headers=h_b).status_code == 403
    assert c_b.delete(f"/api/personal/reading-history/{rh_id}", headers=h_b).status_code == 403


def test_24h_trial_expiry_and_admin_timeline_activation():
    c = make_client()
    em = "trial24h@example.com"
    reg = c.post(
        "/api/auth/register",
        json={
            "full_name": "Trial Reader",
            "email": em,
            "enrollment_number": "2025IT055",
            "branch_name": "IT",
            "academic_year": "1st Year",
            "password": "Password@123",
            "confirm_password": "Password@123",
            "send_otp": True,
        },
    )
    assert reg.status_code == 200
    uid = reg.json()["user_id"]
    otp = reg.json()["dev_otp"]

    ver = c.post("/api/auth/verify-otp", json={"email": em, "otp": otp, "purpose": "register"})
    assert ver.status_code == 200
    u_info = ver.json()["user"]
    tok = ver.json()["access_token"]
    assert u_info["is_permanent_active"] is False
    assert u_info["access_expires_at"] is not None

    # Member works inside 24h window
    assert c.get("/api/personal/dashboard", headers={"Authorization": f"Bearer {tok}"}).status_code == 200

    # Simulate 24h expiry -> both existing token & fresh login must be blocked (403)
    db = TestingSessionLocal()
    try:
        u = db.get(User, uid)
        u.access_expires_at = datetime.now(timezone.utc).replace(tzinfo=None) - timedelta(minutes=5)
        db.commit()
    finally:
        db.close()

    assert c.get("/api/personal/dashboard", headers={"Authorization": f"Bearer {tok}"}).status_code == 403
    assert c.post("/api/auth/login", json={"username_or_email": em, "password": "Password@123"}).status_code == 403

    # Admin activates with 7-day timeline
    adm_tok = c.post("/api/auth/login", json={"username_or_email": "superadmin", "password": "Admin@123"}).json()["access_token"]
    act_7d = c.post(
        f"/api/admin/users/{uid}/activate",
        headers={"Authorization": f"Bearer {adm_tok}"},
        json={"mode": "days", "duration_value": 7},
    )
    assert act_7d.status_code == 200
    assert act_7d.json()["is_permanent_active"] is False
    assert act_7d.json()["access_expires_at"] is not None
    assert c.post("/api/auth/login", json={"username_or_email": em, "password": "Password@123"}).status_code == 200

    # Admin activates permanently (humesha ke liye)
    act_perm = c.post(
        f"/api/admin/users/{uid}/activate",
        headers={"Authorization": f"Bearer {adm_tok}"},
        json={"mode": "permanent"},
    )
    assert act_perm.status_code == 200
    assert act_perm.json()["is_permanent_active"] is True
    assert act_perm.json()["access_expires_at"] is None
    assert c.post("/api/auth/login", json={"username_or_email": em, "password": "Password@123"}).status_code == 200


def test_persistent_login_token_rotation_and_admin_force_termination():
    from app.database import SessionLocal
    from app.models.personal import UserSession
    from app.utils.deps import SESSION_TERMINATED_MESSAGE
    from app.utils.security import create_access_token

    # 1. First-time login creates persistent server-side session
    c_u1 = make_client()
    login1 = c_u1.post("/api/auth/login", json={"username_or_email": "student1", "password": "Student@123"})
    assert login1.status_code == 200, login1.text
    d1 = login1.json()
    u1_id = d1["user"]["id"]
    u1_access = d1["access_token"]
    u1_refresh = d1["refresh_token"]
    u1_sid = d1["session_id"]
    assert u1_sid

    # Verify persistent session works across "app reopen" (fresh client with saved tokens)
    c_reopen = make_client()
    st_ok = c_reopen.get("/api/auth/session-status", headers={"Authorization": f"Bearer {u1_access}"})
    assert st_ok.status_code == 200 and st_ok.json()["valid"] is True

    # 2. Second user logs in (must NOT be affected by user 1 termination)
    c_u2 = make_client()
    login2 = c_u2.post("/api/auth/login", json={"username_or_email": "faculty1", "password": "Faculty@123"})
    assert login2.status_code == 200, login2.text
    d2 = login2.json()
    u2_access = d2["access_token"]
    u2_refresh = d2["refresh_token"]

    # 3. Simulate expired access token -> automatic refresh with Refresh Token Rotation
    expired_access = create_access_token(
        {"sub": str(u1_id), "username": "student1", "role": "student", "sid": u1_sid},
        expires_minutes=-5,
    )
    assert c_reopen.get("/api/auth/me", headers={"Authorization": f"Bearer {expired_access}"}).status_code == 401

    rot = c_reopen.post("/api/auth/refresh", json={"refresh_token": u1_refresh})
    assert rot.status_code == 200, rot.text
    rot_data = rot.json()
    new_u1_access = rot_data["access_token"]
    new_u1_refresh = rot_data["refresh_token"]
    assert new_u1_access != u1_access
    assert new_u1_refresh != u1_refresh
    assert rot_data["session_id"] == u1_sid
    assert c_reopen.get("/api/auth/me", headers={"Authorization": f"Bearer {new_u1_access}"}).status_code == 200

    # 4. Non-admin cannot terminate another user's session (403)
    assert c_u2.post(
        f"/api/admin/users/{u1_id}/terminate-session",
        headers={"Authorization": f"Bearer {u2_access}"},
    ).status_code == 403

    # 5. Admin sees active session count & force-terminates user 1's session
    c_adm = make_client()
    adm_tok = c_adm.post(
        "/api/auth/login", json={"username_or_email": "superadmin", "password": "Admin@123"}
    ).json()["access_token"]
    adm_h = {"Authorization": f"Bearer {adm_tok}"}

    users_list = c_adm.get("/api/admin/users", headers=adm_h).json()
    u1_row = next(u for u in users_list if u["id"] == u1_id)
    assert u1_row["active_sessions_count"] >= 1

    term = c_adm.post(f"/api/admin/users/{u1_id}/terminate-session", headers=adm_h)
    assert term.status_code == 200, term.text
    assert term.json()["revoked_sessions"] >= 1

    # 6. Terminated user immediately gets 401 + exact termination message on protected APIs & heartbeat
    me_after = c_reopen.get("/api/auth/me", headers={"Authorization": f"Bearer {new_u1_access}"})
    assert me_after.status_code == 401
    assert me_after.headers.get("X-Session-Status") == "terminated"
    assert me_after.json()["detail"] == SESSION_TERMINATED_MESSAGE

    hb_after = c_reopen.get("/api/auth/session-status", headers={"Authorization": f"Bearer {new_u1_access}"})
    assert hb_after.status_code == 401
    assert hb_after.headers.get("X-Session-Status") == "terminated"
    assert hb_after.json()["detail"] == SESSION_TERMINATED_MESSAGE

    # 7. Terminated user CANNOT reuse old or rotated refresh tokens (401 + terminated)
    ref_after = c_reopen.post("/api/auth/refresh", json={"refresh_token": new_u1_refresh})
    assert ref_after.status_code == 401
    assert ref_after.headers.get("X-Session-Status") == "terminated"
    assert ref_after.json()["detail"] == SESSION_TERMINATED_MESSAGE

    # Also verify old refresh token fails
    ref_old = c_reopen.post("/api/auth/refresh", json={"refresh_token": u1_refresh})
    assert ref_old.status_code == 401

    # Verify DB flag is revoked server-side
    db = SessionLocal()
    try:
        sess_row = db.query(UserSession).filter(UserSession.session_id == u1_sid).first()
        assert sess_row is not None
        assert sess_row.is_revoked is True
        assert sess_row.revoked_reason == "admin_terminated"
    finally:
        db.close()

    # 8. Second user's session is COMPLETELY unaffected
    assert c_u2.get("/api/auth/me", headers={"Authorization": f"Bearer {u2_access}"}).status_code == 200
    assert c_u2.get("/api/auth/session-status", headers={"Authorization": f"Bearer {u2_access}"}).status_code == 200

    # 9. Terminated user CAN log in again normally
    relogin = c_u1.post("/api/auth/login", json={"username_or_email": "student1", "password": "Student@123"})
    assert relogin.status_code == 200
    re_tok = relogin.json()["access_token"]
    re_ref = relogin.json()["refresh_token"]
    assert c_u1.get("/api/auth/me", headers={"Authorization": f"Bearer {re_tok}"}).status_code == 200

    # 10. Refresh token reuse detection invalidates session
    r_ok = c_u1.post("/api/auth/refresh", json={"refresh_token": re_ref})
    assert r_ok.status_code == 200
    re_tok2 = r_ok.json()["access_token"]
    # Replaying old re_ref must invalidate session
    r_replay = c_u1.post("/api/auth/refresh", json={"refresh_token": re_ref})
    assert r_replay.status_code == 401
    assert c_u1.get("/api/auth/me", headers={"Authorization": f"Bearer {re_tok2}"}).status_code == 401

    # 11. Manual user logout revokes only that user's server-side session
    c_u2.post("/api/auth/logout", headers={"Authorization": f"Bearer {u2_access}"})
    assert c_u2.get("/api/auth/me", headers={"Authorization": f"Bearer {u2_access}"}).status_code == 401
    assert c_u2.post("/api/auth/refresh", json={"refresh_token": u2_refresh}).status_code == 401
    # Admin's session stays alive
    assert c_adm.get("/api/auth/me", headers=adm_h).status_code == 200

    # 12. Verify UI contains Terminate Session button & exact message
    assert "Terminate Session" in c_adm.get("/js/portal-staff.js").text
    assert SESSION_TERMINATED_MESSAGE in c_adm.get("/js/api.js").text
    assert "startSessionMonitor" in c_adm.get("/js/ui.js").text


def test_clean_reset_database_preserves_superadmin():
    c = make_client()
    adm_tok = c.post("/api/auth/login", json={"username_or_email": "superadmin", "password": "Admin@123"}).json()["access_token"]
    stu_tok = c.post("/api/auth/login", json={"username_or_email": "student1", "password": "Student@123"}).json()["access_token"]

    # Non-super-admin rejected
    assert c.post(
        "/api/admin/system/clean-reset",
        headers={"Authorization": f"Bearer {stu_tok}"},
        json={"confirm": "CLEAR_ALL_DATA"},
    ).status_code == 403

    # Wrong confirmation rejected
    assert c.post(
        "/api/admin/system/clean-reset",
        headers={"Authorization": f"Bearer {adm_tok}"},
        json={"confirm": "NOPE"},
    ).status_code == 400

    # Super Admin wipes all books, members, and non-admin users cleanly
    res = c.post(
        "/api/admin/system/clean-reset",
        headers={"Authorization": f"Bearer {adm_tok}"},
        json={"confirm": "CLEAR_ALL_DATA"},
    )
    assert res.status_code == 200, res.text
    assert c.get("/api/opac/search").json()["count"] == 0
    assert len(c.get("/api/admin/users", headers={"Authorization": f"Bearer {adm_tok}"}).json()) == 1
    assert c.post("/api/auth/login", json={"username_or_email": "superadmin", "password": "Admin@123"}).status_code == 200


def test_android_apk_download_endpoints_and_ui_buttons():
    c = make_client()
    info = c.get("/api/app/android-info")
    assert info.status_code == 200
    data = info.json()
    assert data["app_name"] == "e-Granthakya"
    assert data["package_name"] == "com.egranthakya.app"
    assert data["version"] == "1.0.0"

    dl = c.get("/api/app/android-download", follow_redirects=False)
    assert dl.status_code in (200, 302)

    for page in ("/login.html", "/index.html", "/opac.html"):
        html = c.get(page)
        assert html.status_code == 200
        assert "data-android-download-btn" in html.text
