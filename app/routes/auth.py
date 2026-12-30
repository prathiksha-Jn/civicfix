"""
Module 1 — Authentication routes.
Public registration strictly creates citizen accounts only.
Demo one-click login is enabled strictly when DEMO_MODE=True.
"""

from flask import Blueprint, current_app, flash, redirect, render_template, request, session, url_for

from app.extensions import db
from app.models.core import User, Ward
from app.services.auth_service import dashboard_url_for_role, get_current_user, login_required

auth_bp = Blueprint("auth", __name__)

DEMO_ACCOUNTS = {
    "citizen": "arjun.citizen@civicfix.demo",
    "admin": "admin@civicfix.demo",
    "officer": "roads.officer@civicfix.demo",
    "worker": "karthik.worker@civicfix.demo",
}


@auth_bp.route("/login", methods=["GET", "POST"])
def login():
    if get_current_user():
        return redirect(dashboard_url_for_role(get_current_user().role))

    if request.method == "POST":
        email = request.form.get("email", "").strip().lower()
        password = request.form.get("password", "")
        selected_role = request.form.get("role", "").strip().lower()
        valid_roles = {"citizen", "admin", "officer", "worker"}

        if selected_role and selected_role not in valid_roles:
            flash("Please select a valid account role.", "danger")
            return render_template("auth/login.html", email=email, selected_role="citizen"), 400

        user = User.query.filter_by(email=email).first()

        if not user or not user.is_active or not user.check_password(password):
            flash("Invalid email address or password.", "danger")
            return render_template("auth/login.html", email=email, selected_role=selected_role or "citizen"), 401

        # Verify selected role card matches the user's actual database role.
        # Permissions and redirects always rely strictly on user.role from SQLite.
        if selected_role and user.role != selected_role:
            flash(
                f"Role mismatch: this account is not registered as {selected_role.replace('officer', 'Department Officer').replace('worker', 'Field Worker').replace('admin', 'Administrator').replace('citizen', 'Citizen')}. Please select the correct role.",
                "danger",
            )
            return render_template("auth/login.html", email=email, selected_role=selected_role), 401

        session.clear()
        session["user_id"] = user.id
        session.permanent = True

        if user.must_change_password:
            flash("First login detected. Please change your temporary password to continue.", "warning")
            return redirect(url_for("auth.change_password"))

        flash(f"Welcome back, {user.full_name}!", "success")

        next_url = request.args.get("next", "")
        if next_url and next_url.startswith("/") and not next_url.startswith("//"):
            return redirect(next_url)
        return redirect(dashboard_url_for_role(user.role))

    default_role = request.args.get("role", "citizen").strip().lower()
    if default_role not in {"citizen", "admin", "officer", "worker"}:
        default_role = "citizen"
    return render_template("auth/login.html", selected_role=default_role)


@auth_bp.route("/register", methods=["GET", "POST"])
def register():
    if get_current_user():
        return redirect(dashboard_url_for_role(get_current_user().role))

    wards = Ward.query.order_by(Ward.code.asc()).all()
    if request.method == "POST":
        full_name = request.form.get("full_name", "").strip()
        email = request.form.get("email", "").strip().lower()
        phone = request.form.get("phone", "").strip()
        ward_id = request.form.get("ward_id", type=int)
        password = request.form.get("password", "")
        confirm = request.form.get("confirm_password", "")

        errors = []
        if len(full_name) < 2:
            errors.append("Please enter your full name.")
        if "@" not in email or "." not in email:
            errors.append("Please enter a valid email address.")
        if len(password) < 6:
            errors.append("Password must be at least 6 characters.")
        if password != confirm:
            errors.append("Passwords do not match.")
        if User.query.filter_by(email=email).first():
            errors.append("An account with this email already exists.")

        if errors:
            for e in errors:
                flash(e, "danger")
            return (
                render_template(
                    "auth/register.html",
                    wards=wards,
                    form_data={"full_name": full_name, "email": email, "phone": phone, "ward_id": ward_id},
                ),
                400,
            )

        # Public registration always enforces role="citizen"
        user = User(
            full_name=full_name,
            email=email,
            phone=phone,
            ward_id=ward_id if ward_id else None,
            role="citizen",
            is_active=True,
        )
        user.set_password(password)
        db.session.add(user)
        db.session.commit()

        session.clear()
        session["user_id"] = user.id
        session.permanent = True
        flash("Account created successfully! Welcome to CivicFix.", "success")
        return redirect(url_for("citizen.dashboard"))

    return render_template("auth/register.html", wards=wards, form_data={})


@auth_bp.route("/demo-login/<role>", methods=["POST"])
def demo_login(role: str):
    if not current_app.config.get("DEMO_MODE", False):
        flash("Demo quick sign-in is disabled.", "warning")
        return redirect(url_for("auth.login"))

    email = DEMO_ACCOUNTS.get(role)
    if not email:
        flash("Unknown demo role.", "danger")
        return redirect(url_for("auth.login"))

    user = User.query.filter_by(email=email, is_active=True).first()
    if not user:
        flash("Demo user not found. Please run seed.py first.", "danger")
        return redirect(url_for("auth.login"))

    session.clear()
    session["user_id"] = user.id
    session.permanent = True
    flash(f"Signed in as demo {user.role_label}: {user.full_name}.", "info")
    return redirect(dashboard_url_for_role(user.role))


@auth_bp.route("/change-password", methods=["GET", "POST"])
@login_required
def change_password():
    user = get_current_user()
    if request.method == "POST":
        current_pw = request.form.get("current_password", "")
        new_pw = request.form.get("new_password", "")
        confirm_pw = request.form.get("confirm_password", "")

        errors = []
        if not user.check_password(current_pw):
            errors.append("Your current password is incorrect.")
        if len(new_pw) < 6:
            errors.append("New password must be at least 6 characters long.")
        if new_pw != confirm_pw:
            errors.append("New passwords do not match.")
        if current_pw and new_pw == current_pw:
            errors.append("Please choose a new password different from your temporary/current password.")

        if errors:
            for e in errors:
                flash(e, "danger")
            return render_template("auth/change_password.html", forced=user.must_change_password), 400

        user.set_password(new_pw)
        user.must_change_password = False
        db.session.commit()
        flash("Password updated successfully!", "success")
        return redirect(dashboard_url_for_role(user.role))

    return render_template("auth/change_password.html", forced=user.must_change_password)


@auth_bp.route("/logout", methods=["POST"])
def logout():
    session.clear()
    flash("You have been signed out safely.", "info")
    return redirect(url_for("public.landing"))
