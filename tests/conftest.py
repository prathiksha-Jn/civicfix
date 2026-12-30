"""Pytest fixtures providing an isolated temporary SQLite DB and upload folder."""

from io import BytesIO
from pathlib import Path

import pytest
from PIL import Image

from app import create_app
from app.config import TestConfig
from app.extensions import db
from seed import seed_database


@pytest.fixture()
def app(tmp_path: Path):
    class TempTestConfig(TestConfig):
        INSTANCE_PATH = str(tmp_path / "instance")
        SQLALCHEMY_DATABASE_URI = f"sqlite:///{(tmp_path / 'instance' / 'test.db').as_posix()}"
        UPLOAD_FOLDER = str(tmp_path / "instance" / "uploads")

    application = create_app(TempTestConfig)
    with application.app_context():
        db.create_all()
        seed_database(application)
    yield application
    with application.app_context():
        db.session.remove()
        db.drop_all()


@pytest.fixture()
def client(app):
    return app.test_client()


def login_as(client, email: str, password: str = "Password123!"):
    return client.post("/login", data={"email": email, "password": password}, follow_redirects=True)


def make_test_png(color=(79, 70, 229)) -> BytesIO:
    buf = BytesIO()
    img = Image.new("RGB", (120, 80), color=color)
    img.save(buf, format="PNG")
    buf.seek(0)
    return buf
