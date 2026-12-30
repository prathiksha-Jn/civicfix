"""
Comprehensive Automated Test Suite for CivicFix.
Verifies all 14 mandatory functional requirements, 15 entities, RBAC,
security constraints, duplicate-free escalations, and persistence.
"""

from datetime import timedelta

from app.extensions import db
from app.models import (
    Category,
    Complaint,
    Escalation,
    Feedback,
    Notification,
    Resource,
    ResourceAllocation,
    StatusHistory,
    Upvote,
    User,
    Ward,
)
from app.models.core import utcnow
from app.services.smart_engine import (
    auto_categorize,
    detect_duplicates,
    recommend_workers,
)
from app.services.workflow_service import detect_and_escalate_overdue
from tests.conftest import login_as, make_test_png


def test_health_and_landing_page(client):
    res = client.get("/health")
    assert res.status_code == 200
    assert res.get_json()["status"] == "ok"

    home = client.get("/")
    assert home.status_code == 200
    assert b"CivicFix" in home.data
    assert b"Report an Issue" in home.data
    assert b"Academic Prototype" in home.data


def test_registration_creates_citizen_only_and_login_logout(client, app):
    res = client.post(
        "/register",
        data={
            "full_name": "Test Resident",
            "email": "resident.test@example.com",
            "phone": "9999999999",
            "password": "StrongPassword1",
            "confirm_password": "StrongPassword1",
            "role": "admin",  # Attempt privilege escalation — must be ignored
        },
        follow_redirects=True,
    )
    assert res.status_code == 200
    with app.app_context():
        user = User.query.filter_by(email="resident.test@example.com").first()
        assert user is not None
        assert user.role == "citizen"
        assert user.check_password("StrongPassword1")
        assert not user.check_password("wrongpass")

    # Logout clears session
    out = client.post("/logout", follow_redirects=False)
    assert out.status_code == 302
    assert client.get("/citizen/dashboard").status_code == 302


def test_rbac_blocks_cross_role_access(client):
    login_as(client, "arjun.citizen@civicfix.demo")
    assert client.get("/citizen/dashboard").status_code == 200
    assert client.get("/admin/dashboard").status_code == 403
    assert client.get("/officer/dashboard").status_code == 403
    assert client.get("/worker/dashboard").status_code == 403


def test_login_role_selection_verification(client):
    # Login page shows 4 role cards and no demo credentials
    page = client.get("/login")
    assert page.status_code == 200
    html = page.get_data(as_text=True)
    for label in ("Citizen", "Administrator", "Department Officer", "Field Worker"):
        assert label in html
    for secret in ("Password123!", "civicfix.demo", "Quick Demo Mode"):
        assert secret not in html

    # Mismatched role must be rejected with 401 and create no session
    mismatch = client.post(
        "/login",
        data={
            "role": "admin",
            "email": "arjun.citizen@civicfix.demo",
            "password": "Password123!",
        },
        follow_redirects=False,
    )
    assert mismatch.status_code == 401
    assert b"Role mismatch" in mismatch.data
    assert client.get("/admin/dashboard", follow_redirects=False).status_code == 302
    assert client.get("/citizen/dashboard", follow_redirects=False).status_code == 302

    # Invalid role value must be rejected with 400
    invalid = client.post(
        "/login",
        data={
            "role": "superadmin",
            "email": "admin@civicfix.demo",
            "password": "Password123!",
        },
        follow_redirects=False,
    )
    assert invalid.status_code == 400

    # Matching role redirects all 4 roles to their respective dashboards and logout clears session
    cases = [
        ("citizen", "arjun.citizen@civicfix.demo", "/citizen/dashboard"),
        ("admin", "admin@civicfix.demo", "/admin/dashboard"),
        ("officer", "roads.officer@civicfix.demo", "/officer/dashboard"),
        ("worker", "karthik.worker@civicfix.demo", "/worker/dashboard"),
    ]
    for role, email, target in cases:
        res = client.post(
            "/login",
            data={"role": role, "email": email, "password": "Password123!"},
            follow_redirects=False,
        )
        assert res.status_code == 302
        assert res.headers["Location"].endswith(target)
        assert client.get(target).status_code == 200
        out = client.post("/logout", follow_redirects=False)
        assert out.status_code == 302
        assert client.get(target, follow_redirects=False).status_code == 302


def test_auto_categorization_and_duplicate_detection(app):
    with app.app_context():
        r1 = auto_categorize("Broken water pipe", "Clean drinking water leak on street")
        assert r1["category"].slug == "water-leakage"
        assert r1["auto_matched"] is True

        r2 = auto_categorize("Dark streetlight", "Flickering LED lamp pole not working")
        assert r2["category"].slug == "streetlight-failure"

        cat_road = Category.query.filter_by(slug="road-damage").first()
        ward1 = Ward.query.filter_by(code="W-01").first()
        dupes = detect_duplicates(
            cat_road.id,
            ward1.id,
            "DB Road, West Club Junction",
            "Deep pothole near DB Road signal",
            "Large pothole causing sudden braking for two wheelers",
        )
        assert len(dupes) >= 1
        assert any(d["reference_code"] == "CFX-2026-1001" for d in dupes)


def test_full_end_to_end_lifecycle_proof_reopen_close_feedback(client, app):
    # 1. Citizen submits new complaint with photo
    login_as(client, "arjun.citizen@civicfix.demo")
    with app.app_context():
        ward = Ward.query.filter_by(code="W-03").first()
        ward_id = ward.id

    res = client.post(
        "/report",
        data={
            "title": "Unique streetlight pole wire outage",
            "description": "Lamp pole near East park gate is completely dark and flickering at night.",
            "ward_id": str(ward_id),
            "address": "East Park Avenue 9th Cross",
            "landmark": "Near Badminton Court",
            "ignore_duplicates": "1",
            "photo": (make_test_png(), "issue.png"),
        },
        content_type="multipart/form-data",
        follow_redirects=False,
    )
    assert res.status_code == 302
    ref = res.headers["Location"].rsplit("/", 1)[-1]

    with app.app_context():
        c = Complaint.query.filter_by(reference_code=ref).first()
        assert c is not None
        assert c.status == "Submitted"
        assert c.category.slug == "streetlight-failure"
        assert c.primary_before_image is not None
        cid = c.id

    # 2. Admin verifies complaint
    client.post("/logout")
    login_as(client, "admin@civicfix.demo")
    verify_res = client.post(f"/admin/complaints/{cid}/verify", follow_redirects=True)
    assert verify_res.status_code == 200
    with app.app_context():
        assert db.session.get(Complaint, cid).status == "Verified"

    # 3. Officer assigns recommended worker
    client.post("/logout")
    login_as(client, "electrical.officer@civicfix.demo")
    with app.app_context():
        recs = recommend_workers(db.session.get(Complaint, cid))
        assert len(recs) >= 1
        top_worker_id = recs[0]["worker_id"]
    assign_res = client.post(
        f"/officer/complaints/{cid}/assign",
        data={"worker_id": str(top_worker_id), "notes": "Urgent night safety check"},
        follow_redirects=True,
    )
    assert assign_res.status_code == 200
    with app.app_context():
        c = db.session.get(Complaint, cid)
        assert c.status == "Assigned"
        assert c.assigned_worker_id == top_worker_id
        worker_email = c.assigned_worker.user.email

    # 4. Worker starts work & attempts resolve WITHOUT proof (must fail!)
    client.post("/logout")
    login_as(client, worker_email)
    client.post(f"/worker/complaints/{cid}/start", follow_redirects=True)
    with app.app_context():
        assert db.session.get(Complaint, cid).status == "In Progress"

    no_proof = client.post(f"/worker/complaints/{cid}/resolve", data={"note": "Done"}, follow_redirects=True)
    assert no_proof.status_code == 200
    with app.app_context():
        assert db.session.get(Complaint, cid).status == "In Progress"  # Proof required!

    # Upload proof photo & resolve
    client.post(
        f"/worker/complaints/{cid}/resolve",
        data={"note": "Replaced LED fixture.", "proof_photo": (make_test_png((22, 163, 74)), "after.png")},
        content_type="multipart/form-data",
        follow_redirects=True,
    )
    with app.app_context():
        c = db.session.get(Complaint, cid)
        assert c.status == "Resolved"
        assert c.has_after_proof is True

    # 5. Citizen reopens complaint -> returns to Verified with preserved history
    client.post("/logout")
    login_as(client, "arjun.citizen@civicfix.demo")
    client.post(
        f"/complaints/{ref}/reopen",
        data={"reason": "The pole light switched off again after two hours."},
        follow_redirects=True,
    )
    with app.app_context():
        c = db.session.get(Complaint, cid)
        assert c.status == "Verified"
        assert c.reopen_count == 1
        assert StatusHistory.query.filter_by(complaint_id=cid).count() >= 5

    # Re-assign, re-start, resolve again, verify & close, submit feedback
    client.post("/logout")
    login_as(client, "electrical.officer@civicfix.demo")
    client.post(f"/officer/complaints/{cid}/assign", data={"worker_id": str(top_worker_id)})
    client.post("/logout")
    login_as(client, worker_email)
    client.post(f"/worker/complaints/{cid}/start")
    client.post(
        f"/worker/complaints/{cid}/resolve",
        data={"note": "Replaced timer relay.", "proof_photo": (make_test_png((20, 184, 166)), "after2.png")},
        content_type="multipart/form-data",
    )
    client.post("/logout")
    login_as(client, "arjun.citizen@civicfix.demo")
    client.post(f"/complaints/{ref}/verify", follow_redirects=True)
    with app.app_context():
        assert db.session.get(Complaint, cid).status == "Closed"

    # Submit rating & verify duplicate feedback prevention
    client.post(f"/complaints/{ref}/feedback", data={"rating": "5", "comment": "Fixed properly!"}, follow_redirects=True)
    client.post(f"/complaints/{ref}/feedback", data={"rating": "2", "comment": "Duplicate attempt"}, follow_redirects=True)
    with app.app_context():
        fb = Feedback.query.filter_by(complaint_id=cid).all()
        assert len(fb) == 1
        assert fb[0].rating == 5


def test_upvote_uniqueness_and_priority_recalculation(client, app):
    login_as(client, "sanjay.citizen@civicfix.demo")
    with app.app_context():
        c = Complaint.query.filter_by(reference_code="CFX-2026-1022").first()
        before_votes = c.upvote_count
        before_score = c.priority_score

    r1 = client.post(
        "/complaints/CFX-2026-1022/upvote",
        json={},
        headers={"X-Requested-With": "fetch"},
    )
    assert r1.status_code == 200
    assert r1.get_json()["upvote_count"] == before_votes + 1

    # Second upvote by same citizen must be rejected
    r2 = client.post(
        "/complaints/CFX-2026-1022/upvote",
        json={},
        headers={"X-Requested-With": "fetch"},
    )
    assert r2.status_code == 409

    with app.app_context():
        c = Complaint.query.filter_by(reference_code="CFX-2026-1022").first()
        assert c.upvote_count == before_votes + 1
        assert c.priority_score > before_score
        assert Upvote.query.filter_by(complaint_id=c.id, user_id=User.query.filter_by(email="sanjay.citizen@civicfix.demo").first().id).count() == 1


def test_resource_allocation_overstock_guard_and_tool_return(client, app):
    login_as(client, "roads.officer@civicfix.demo")
    with app.app_context():
        tool = Resource.query.filter_by(name="Vibratory Plate Compactor").first()
        complaint = Complaint.query.filter_by(reference_code="CFX-2026-1001").first()
        orig_avail = tool.available_quantity
        tid, cid = tool.id, complaint.id

    # Reject over-allocation beyond available stock
    client.post(
        "/officer/resources",
        data={"action": "allocate", "resource_id": str(tid), "complaint_id": str(cid), "quantity": str(orig_avail + 99)},
        follow_redirects=True,
    )
    with app.app_context():
        assert db.session.get(Resource, tid).available_quantity == orig_avail

    # Valid allocation reduces stock
    client.post(
        "/officer/resources",
        data={"action": "allocate", "resource_id": str(tid), "complaint_id": str(cid), "quantity": "1"},
        follow_redirects=True,
    )
    with app.app_context():
        assert db.session.get(Resource, tid).available_quantity == orig_avail - 1
        alloc = ResourceAllocation.query.filter_by(resource_id=tid, complaint_id=cid, status="allocated").order_by(ResourceAllocation.id.desc()).first()
        aid = alloc.id

    # Return reusable tool restores stock
    client.post("/officer/resources", data={"action": "return", "allocation_id": str(aid)}, follow_redirects=True)
    with app.app_context():
        assert db.session.get(Resource, tid).available_quantity == orig_avail
        assert db.session.get(ResourceAllocation, aid).status == "returned"


def test_overdue_escalation_prevents_duplicates(app):
    with app.app_context():
        c = Complaint.query.filter_by(reference_code="CFX-2026-1006").first()
        c.due_at = utcnow() - timedelta(hours=10)
        db.session.commit()

        detect_and_escalate_overdue()
        detect_and_escalate_overdue()  # Second run must NOT duplicate
        active_escs = Escalation.query.filter_by(complaint_id=c.id, is_active=True).all()
        assert len(active_escs) == 1
        assert Notification.query.filter_by(complaint_id=c.id).count() >= 1


def test_polling_and_analytics_endpoints_return_real_db_data(client):
    login_as(client, "admin@civicfix.demo")
    poll = client.get("/api/poll?ref=CFX-2026-1001")
    assert poll.status_code == 200
    data = poll.get_json()
    assert data["authenticated"] is True
    assert data["complaint"]["reference_code"] == "CFX-2026-1001"
    assert data["kpis"]["total"] >= 20

    analytics = client.get("/api/analytics")
    assert analytics.status_code == 200
    ad = analytics.get_json()
    assert ad["kpis"]["total"] == data["kpis"]["total"]
    assert len(ad["charts"]["wards"]["labels"]) == 5


def test_invalid_file_upload_rejected(client, app):
    login_as(client, "arjun.citizen@civicfix.demo")
    with app.app_context():
        ward_id = Ward.query.first().id
    res = client.post(
        "/report",
        data={
            "title": "Test bad file upload attempt",
            "description": "Attempting to upload an executable disguised as png.",
            "ward_id": str(ward_id),
            "address": "Test Street 1",
            "ignore_duplicates": "1",
            "photo": (make_test_png() if False else (__import__("io").BytesIO(b"not-an-image"), "malware.exe")),
        },
        content_type="multipart/form-data",
        follow_redirects=True,
    )
    assert res.status_code == 400
    assert b"Unsupported image format" in res.data


def test_admin_staff_provisioning_forced_password_change_and_edit(client, app):
    from app.models.core import Department, Worker

    with app.app_context():
        roads = Department.query.filter_by(code="ROADS").first()
        drain = Department.query.filter_by(code="DRAIN").first()
        roads_id, drain_id = roads.id, drain.id

    # 1. Administrator logs in with matching role card
    res = client.post(
        "/login",
        data={"role": "admin", "email": "admin@civicfix.demo", "password": "Password123!"},
        follow_redirects=False,
    )
    assert res.status_code == 302 and res.headers["Location"].endswith("/admin/dashboard")

    # 2. Admin creates a Department Officer account with temporary password
    create_off = client.post(
        "/admin/users",
        data={
            "action": "create",
            "full_name": "Revathi Sundaram",
            "email": "revathi.officer@civicfix.demo",
            "phone": "98400 77001",
            "role": "officer",
            "department_id": str(roads_id),
            "password": "TempPass1!",
        },
        follow_redirects=True,
    )
    assert create_off.status_code == 200
    assert b"Created Department Officer account" in create_off.data

    # Duplicate email must be rejected
    dup = client.post(
        "/admin/users",
        data={
            "action": "create",
            "full_name": "Duplicate Officer",
            "email": "revathi.officer@civicfix.demo",
            "role": "officer",
            "department_id": str(roads_id),
            "password": "TempPass1!",
        },
        follow_redirects=True,
    )
    assert b"already exists" in dup.data

    # Public role selection cannot create admin via /admin/users
    bad_role = client.post(
        "/admin/users",
        data={
            "action": "create",
            "full_name": "Sneaky Admin",
            "email": "sneaky@civicfix.demo",
            "role": "admin",
            "department_id": str(roads_id),
            "password": "TempPass1!",
        },
        follow_redirects=True,
    )
    assert b"Department Officer or Field Worker" in bad_role.data
    with app.app_context():
        assert User.query.filter_by(email="sneaky@civicfix.demo").first() is None
        off = User.query.filter_by(email="revathi.officer@civicfix.demo").first()
        assert off is not None and off.must_change_password is True
        assert off.check_password("TempPass1!")
        assert off.password_hash != "TempPass1!"

    # 3. Officer logs in with temp password & correct role -> forced to /change-password
    client.post("/logout")
    off_login = client.post(
        "/login",
        data={"role": "officer", "email": "revathi.officer@civicfix.demo", "password": "TempPass1!"},
        follow_redirects=False,
    )
    assert off_login.status_code == 302 and off_login.headers["Location"].endswith("/change-password")
    # Blocked from dashboard until password is changed
    blocked = client.get("/officer/dashboard", follow_redirects=False)
    assert blocked.status_code == 302 and blocked.headers["Location"].endswith("/change-password")

    # Cannot reuse temporary password
    same_pw = client.post(
        "/change-password",
        data={"current_password": "TempPass1!", "new_password": "TempPass1!", "confirm_password": "TempPass1!"},
        follow_redirects=False,
    )
    assert same_pw.status_code == 400

    # Valid password change -> redirected to Officer dashboard
    changed = client.post(
        "/change-password",
        data={"current_password": "TempPass1!", "new_password": "OfficerNewPass9!", "confirm_password": "OfficerNewPass9!"},
        follow_redirects=False,
    )
    assert changed.status_code == 302 and changed.headers["Location"].endswith("/officer/dashboard")
    assert client.get("/officer/dashboard").status_code == 200
    # Non-admin blocked from /admin/users
    assert client.get("/admin/users").status_code == 403

    # 4. Admin logs back in and creates a Field Worker account with skills
    client.post("/logout")
    client.post("/login", data={"role": "admin", "email": "admin@civicfix.demo", "password": "Password123!"})
    create_w = client.post(
        "/admin/users",
        data={
            "action": "create",
            "full_name": "Siva Balan",
            "email": "siva.worker@civicfix.demo",
            "phone": "98400 88002",
            "role": "worker",
            "department_id": str(drain_id),
            "skills": "jetting, drain desilting",
            "password": "WorkerTemp1!",
        },
        follow_redirects=True,
    )
    assert create_w.status_code == 200
    assert b"Created Field Worker account" in create_w.data

    with app.app_context():
        wu = User.query.filter_by(email="siva.worker@civicfix.demo").first()
        assert wu is not None and wu.must_change_password is True
        wp = Worker.query.filter_by(user_id=wu.id).first()
        assert wp is not None and wp.department_id == drain_id and "jetting" in wp.skills
        wid = wu.id

    # Admin search & edit worker details
    search_res = client.get("/admin/users?q=Siva&role=worker")
    assert search_res.status_code == 200 and b"Siva Balan" in search_res.data
    edit_res = client.post(
        "/admin/users",
        data={
            "action": "edit",
            "user_id": str(wid),
            "full_name": "Siva Balan K",
            "email": "siva.worker@civicfix.demo",
            "phone": "98400 88999",
            "department_id": str(drain_id),
            "skills": "jetting, stormwater pump",
        },
        follow_redirects=True,
    )
    assert b"Updated account for Siva Balan K" in edit_res.data
    with app.app_context():
        wu = db.session.get(User, wid)
        assert wu.phone == "98400 88999"
        assert "stormwater pump" in wu.worker_profile.skills

    # Deactivate prevents login; reactivate restores login
    client.post("/admin/users", data={"action": "toggle", "user_id": str(wid)})
    client.post("/logout")
    denied_login = client.post(
        "/login",
        data={"role": "worker", "email": "siva.worker@civicfix.demo", "password": "WorkerTemp1!"},
        follow_redirects=False,
    )
    assert denied_login.status_code == 401

    client.post("/login", data={"role": "admin", "email": "admin@civicfix.demo", "password": "Password123!"})
    client.post("/admin/users", data={"action": "toggle", "user_id": str(wid)})
    client.post("/logout")

    # 5. Worker logs in -> forced password change -> accesses /worker/dashboard
    w_login = client.post(
        "/login",
        data={"role": "worker", "email": "siva.worker@civicfix.demo", "password": "WorkerTemp1!"},
        follow_redirects=False,
    )
    assert w_login.status_code == 302 and w_login.headers["Location"].endswith("/change-password")
    w_change = client.post(
        "/change-password",
        data={"current_password": "WorkerTemp1!", "new_password": "WorkerNewPass9!", "confirm_password": "WorkerNewPass9!"},
        follow_redirects=False,
    )
    assert w_change.status_code == 302 and w_change.headers["Location"].endswith("/worker/dashboard")
    assert client.get("/worker/dashboard").status_code == 200
