"""
CivicFix — Flask Application Factory.
Registers extensions, security hooks, context processors, error handlers,
and modular route blueprints.
"""

from pathlib import Path

from flask import Flask, abort, flash, jsonify, redirect, render_template, request, url_for
from sqlalchemy import inspect, text

from app.config import Config
from app.extensions import db
from app.models.operations import Notification
from app.services.auth_service import get_csrf_token, get_current_user, validate_csrf_token


def create_app(config_class=Config) -> Flask:
    app = Flask(
        __name__,
        instance_path=config_class.INSTANCE_PATH,
        instance_relative_config=False,
    )
    app.config.from_object(config_class)

    # Ensure persistent directories exist for SQLite DB & uploads
    Path(app.config["INSTANCE_PATH"]).mkdir(parents=True, exist_ok=True)
    Path(app.config["UPLOAD_FOLDER"]).mkdir(parents=True, exist_ok=True)

    db.init_app(app)

    # Register blueprints
    from app.routes.admin import admin_bp
    from app.routes.api import api_bp
    from app.routes.auth import auth_bp
    from app.routes.citizen import citizen_bp
    from app.routes.officer import officer_bp
    from app.routes.public import public_bp
    from app.routes.worker import worker_bp

    app.register_blueprint(public_bp)
    app.register_blueprint(auth_bp)
    app.register_blueprint(citizen_bp)
    app.register_blueprint(admin_bp)
    app.register_blueprint(officer_bp)
    app.register_blueprint(worker_bp)
    app.register_blueprint(api_bp)

    @app.before_request
    def csrf_and_security_guard():
        # Protect state-changing methods against CSRF
        if request.method in {"POST", "PUT", "PATCH", "DELETE"}:
            # Skip static files just in case
            if request.endpoint != "static" and not validate_csrf_token():
                if request.path.startswith("/api/") or request.is_json:
                    return jsonify({"error": "Invalid or missing CSRF token."}), 400
                abort(400, description="Security token expired or missing. Please refresh and try again.")

        # Enforce mandatory password change on first login for staff accounts created with temporary passwords
        allowed_endpoints = {"static", "auth.change_password", "auth.logout", "public.health"}
        if request.endpoint and request.endpoint not in allowed_endpoints:
            user = get_current_user()
            if user and user.must_change_password:
                if request.path.startswith("/api/") or request.is_json:
                    return jsonify({"error": "Please change your temporary password before continuing."}), 403
                flash("Please update your temporary password before accessing CivicFix.", "warning")
                return redirect(url_for("auth.change_password"))

    @app.after_request
    def add_security_headers(response):
        response.headers["X-Content-Type-Options"] = "nosniff"
        response.headers["X-Frame-Options"] = "SAMEORIGIN"
        response.headers["Referrer-Policy"] = "strict-origin-when-cross-origin"
        return response

    @app.context_processor
    def inject_globals():
        user = get_current_user()
        unread_count = 0
        recent_notifications = []
        if user:
            unread_count = Notification.query.filter_by(user_id=user.id, is_read=False).count()
            recent_notifications = (
                Notification.query.filter_by(user_id=user.id)
                .order_by(Notification.created_at.desc())
                .limit(6)
                .all()
            )
        return {
            "app_title": app.config["APP_TITLE"],
            "app_subtitle": app.config["APP_SUBTITLE"],
            "app_tagline": app.config["APP_TAGLINE"],
            "app_disclaimer": app.config["APP_DISCLAIMER"],
            "demo_mode": app.config["DEMO_MODE"],
            "polling_interval_ms": app.config["POLLING_INTERVAL_MS"],
            "dashboard_labels": app.config["DASHBOARD_LABELS"],
            "status_flow": app.config["STATUS_FLOW"],
            "csrf_token": get_csrf_token,
            "current_user": user,
            "unread_notifications_count": unread_count,
            "recent_notifications": recent_notifications,
        }

    # Friendly error handlers
    @app.errorhandler(400)
    def handle_400(err):
        if request.path.startswith("/api/"):
            return jsonify({"error": getattr(err, "description", "Bad request.")}), 400
        return render_template("errors/403.html", code=400, title="Invalid Request", message=getattr(err, "description", "The request could not be processed.")), 400

    @app.errorhandler(403)
    def handle_403(_err):
        if request.path.startswith("/api/"):
            return jsonify({"error": "Forbidden."}), 403
        return render_template("errors/403.html", code=403, title="Access Denied", message="You do not have permission to view this page."), 403

    @app.errorhandler(404)
    def handle_404(_err):
        if request.path.startswith("/api/"):
            return jsonify({"error": "Not found."}), 404
        return render_template("errors/404.html"), 404

    @app.errorhandler(413)
    def handle_413(_err):
        max_mb = app.config["MAX_UPLOAD_MB"]
        if request.path.startswith("/api/"):
            return jsonify({"error": f"File exceeds the {max_mb} MB limit."}), 413
        return render_template("errors/403.html", code=413, title="File Too Large", message=f"Uploaded files must be smaller than {max_mb} MB."), 413

    @app.errorhandler(500)
    def handle_500(_err):
        db.session.rollback()
        if request.path.startswith("/api/"):
            return jsonify({"error": "Internal server error."}), 500
        return render_template("errors/500.html"), 500

    with app.app_context():
        db.create_all()
        # Lightweight non-destructive schema check for existing SQLite databases
        inspector = inspect(db.engine)
        if inspector.has_table("users"):
            user_cols = {col["name"] for col in inspector.get_columns("users")}
            if "must_change_password" not in user_cols:
                db.session.execute(
                    text("ALTER TABLE users ADD COLUMN must_change_password BOOLEAN NOT NULL DEFAULT 0")
                )
                db.session.commit()

    return app
