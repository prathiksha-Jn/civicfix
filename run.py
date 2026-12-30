"""
CivicFix — Local Application Entry Point.
Runs on 0.0.0.0:5000 by default (configurable via HOST and PORT env vars).
For production containers, Gunicorn invokes "app:create_app()" (see Dockerfile).
"""

from app import create_app

app = create_app()

if __name__ == "__main__":
    app.run(
        host=app.config["HOST"],
        port=app.config["PORT"],
        debug=False,
        threaded=True,
    )
