# CivicFix — Smart Civic Issue Management System

**Tagline:** *Report. Resolve. Transform Your City.*

> **Academic Prototype Notice:** CivicFix is a four-member CSE team project built for a Real-Time Project Development and Docker Deployment assessment. It uses fictional Coimbatore-inspired demo data and is **not** affiliated with or endorsed by any government agency.

---

## 1. Project Overview & Problem Statement

Municipal infrastructure issues such as potholes, overflowing garbage bins, water pipe bursts, clogged drains, and non-functioning streetlights often suffer from duplicate reports, unclear departmental ownership, slow manual triage, and lack of transparent resolution proof.

**CivicFix** solves this with a centralized, offline-ready civic technology platform providing:

- Automated keyword-based complaint categorization and department routing
- Explainable duplicate detection (`difflib` + ward/category/address similarity)
- Transparent rule-based priority scoring (severity + community upvotes + age)
- Automated field worker recommendation (department + skill + availability + lowest active load)
- Tools & materials inventory allocation with automatic reusable tool return
- Strict six-stage complaint lifecycle with audited history and photo proof enforcement
- Overdue SLA breach detection with duplicate-free escalation alerts
- Near-real-time updates via lightweight 5-second HTTP polling (Fetch API)
- Full Docker & Gunicorn deployment readiness with persistent SQLite + uploads volume

---

## 2. Technology Stack

- **Frontend:** HTML5, CSS3, Vanilla JavaScript, Jinja2 templates
- **Data Visualization:** Chart.js 4.4.7 (bundled locally in `app/static/vendor/` for 100% offline use)
- **Backend:** Python 3.12 (compatible with 3.11+), Flask 3.1, Flask-SQLAlchemy
- **Database:** SQLite with `PRAGMA foreign_keys=ON` and WAL mode
- **Security:** Werkzeug password hashing, Flask sessions, CSRF token protection, Pillow image verification
- **Testing:** Pytest
- **Deployment Target:** Docker (`python:3.12-slim`) + Gunicorn on `0.0.0.0:5000`

---

## 3. Four-Module Team Architecture

| Module | Owner | Files | Responsibilities |
|---|---|---|---|
| **Module 1 — Citizen & Community Management** | Member 1 | `app/routes/auth.py`, `app/routes/citizen.py`, `app/services/auth_service.py`, `app/templates/citizen/`, `app/templates/auth/` | Registration (citizen-only), login/logout, CSRF, complaint reporting with drag-and-drop photo upload, community explorer, upvotes, tracking, verification, reopening & ratings |
| **Module 2 — Smart Complaint Processing** | Member 2 | `app/services/smart_engine.py`, `app/config.py` | Automatic keyword categorization, `difflib` duplicate detection, explainable priority scoring, worker recommendation algorithm |
| **Module 3 — Admin & Worker Management** | Member 3 | `app/routes/admin.py`, `app/routes/officer.py`, `app/routes/worker.py`, `app/services/workflow_service.py` | Complaint verification, category/priority override, user/ward/dept management, worker assignment, resource allocation/return, proof-gated status transitions, SLA escalation |
| **Module 4 — Analytics, Integration & Docker Readiness** | Member 4 | `app/routes/api.py`, `app/services/analytics_service.py`, `app/static/js/app.js`, `tests/`, `Dockerfile`, `seed.py` | Database-derived KPIs & Chart.js visualizations, 5-second HTTP polling API, notifications, idempotent seeding, automated pytest suite, Docker & GitHub readiness |

---

## 4. Architecture Diagram

```mermaid
flowchart LR
    C[Citizen Browser] -->|HTTP / Fetch Polling 5s| G[Gunicorn / Flask App]
    A[Admin / Officer / Worker] -->|HTTP / CSRF Forms| G
    G --> R[Modular Blueprints<br/>public · auth · citizen · admin · officer · worker · api]
    R --> S1[auth_service.py<br/>RBAC · CSRF · Uploads]
    R --> S2[smart_engine.py<br/>Categorize · Duplicates · Priority · Recommend]
    R --> S3[workflow_service.py<br/>Transitions · Escalations · Resources]
    R --> S4[analytics_service.py<br/>Live KPIs & Charts]
    S1 & S2 & S3 & S4 --> DB[(SQLite DB<br/>instance/civicfix.db)]
    S1 --> UP[(Persistent Uploads<br/>instance/uploads/)]
```

---

## 5. Entity-Relationship (ER) Diagram — 15 Entities

```mermaid
erDiagram
    WARD ||--o{ USER : resides_in
    WARD ||--o{ COMPLAINT : located_in
    DEPARTMENT ||--o{ CATEGORY : owns
    DEPARTMENT ||--o{ USER : employs
    DEPARTMENT ||--o{ WORKER : assigns
    DEPARTMENT ||--o{ COMPLAINT : handles
    DEPARTMENT ||--o{ RESOURCE : stocks
    USER ||--o| WORKER : profile
    USER ||--o{ COMPLAINT : reports
    USER ||--o{ UPVOTE : casts
    USER ||--o{ FEEDBACK : submits
    USER ||--o{ NOTIFICATION : receives
    CATEGORY ||--o{ COMPLAINT : classifies
    WORKER ||--o{ COMPLAINT : assigned_to
    WORKER ||--o{ ASSIGNMENT : receives
    COMPLAINT ||--o{ COMPLAINT_IMAGE : attaches
    COMPLAINT ||--o{ ASSIGNMENT : tracks
    COMPLAINT ||--o{ STATUS_HISTORY : logs
    COMPLAINT ||--o{ UPVOTE : gains
    COMPLAINT ||--o| FEEDBACK : rated_by
    COMPLAINT ||--o{ ESCALATION : breaches
    COMPLAINT ||--o{ RESOURCE_ALLOCATION : uses
    COMPLAINT ||--o{ NOTIFICATION : triggers
    RESOURCE ||--o{ RESOURCE_ALLOCATION : allocated_in
```

---

## 6. Folder Structure

```text
civicfix/
├── app/
│   ├── __init__.py            # Application factory, CSRF guard, error handlers
│   ├── config.py              # Centralized configurable rules & weights
│   ├── extensions.py          # SQLAlchemy + SQLite foreign key PRAGMAs
│   ├── models/                # 15 relational entities (core, complaint, operations)
│   ├── routes/                # 7 modular blueprints (public, auth, citizen, admin, officer, worker, api)
│   ├── services/              # Auth, smart engine, workflow, analytics
│   ├── templates/             # Jinja2 layouts, role dashboards, tracking, auth, errors
│   └── static/
│       ├── css/civicfix.css   # Complete responsive design system (CSS custom properties)
│       ├── js/app.js          # Toasts, modals, AJAX upvotes, 5s polling engine
│       ├── images/            # Custom logo & original city-themed hero SVG
│       └── vendor/            # Local Chart.js bundle for offline execution
├── instance/                  # Runtime SQLite DB & uploaded photos (gitignored, Docker volume)
├── tests/                     # Automated Pytest suite
├── run.py                     # Local development runner (0.0.0.0:5000)
├── seed.py                    # Idempotent demo data + illustrative photo generator
├── requirements.txt           # Pinned Python dependencies
├── Dockerfile                 # Python 3.12-slim + Gunicorn container definition
├── .dockerignore
├── .gitignore
├── .env.example
├── README.md
├── DEMO_GUIDE.md
└── MODIFICATION_GUIDE.md
```

---

## 7. Local Setup Commands (Windows PowerShell)

```powershell
# 1. Navigate to project folder
cd "C:\Users\Admin\OneDrive\Desktop\civicfix"

# 2. Create & activate virtual environment
python -m venv .venv
.\.venv\Scripts\Activate.ps1

# 3. Install dependencies
pip install -r requirements.txt

# 4. Seed demo database & illustrative images (safe to re-run)
python seed.py

# 5. Start the application on http://127.0.0.1:5000
python run.py
```

Open your browser at: **http://127.0.0.1:5000** (health check: **http://127.0.0.1:5000/health**).

To run the automated test suite:

```powershell
pytest -v
```

---

## 8. Demo Account Credentials (`DEMO_MODE=true`)

All fictional demo accounts share the password: **`Password123!`**

| Role | Email | One-Click Button |
|---|---|---|
| Citizen | `arjun.citizen@civicfix.demo` | Available on `/login` |
| Administrator | `admin@civicfix.demo` | Available on `/login` |
| Department Officer (Roads) | `roads.officer@civicfix.demo` | Available on `/login` |
| Field Worker (Roads) | `karthik.worker@civicfix.demo` | Available on `/login` |

Additional seeded officers (`sanitation`, `water`, `drainage`, `electrical`) and workers can also sign in with `Password123!`. Disable demo buttons in production by setting `DEMO_MODE=false`.

---

## 9. Git & GitHub Team Collaboration Commands

Initialize and push manually (not performed automatically):

```powershell
git init
git status
git add .
git commit -m "feat: initial CivicFix full-stack application"
git branch -M main
git remote add origin https://github.com/<your-username>/civicfix.git
git push -u origin main
```

**Recommended 4-Member Branch Strategy:**

```powershell
# Each student clones and pulls latest main
git clone https://github.com/<your-username>/civicfix.git
git pull origin main

# Work on module branches
git checkout -b module1-citizen       # Member 1
git checkout -b module2-smart-engine  # Member 2
git checkout -b module3-workflow      # Member 3
git checkout -b module4-analytics     # Member 4

# Commit & push module changes
git add .
git commit -m "feat(module2): tune duplicate similarity threshold"
git push -u origin module2-smart-engine
```

Open Pull Requests on GitHub to merge each module branch cleanly into `main`.

---

## 10. Docker Deployment Commands (Manual Practice)

> **Important:** The Docker image is **ready** (`Dockerfile` and `.dockerignore` are configured), but it has **not** been built or run automatically so your team can perform these steps manually during assessment practice.

```powershell
# Build the container image
docker build -t civicfix:v1 .

# Confirm the image exists locally
docker images

# Run on default port 5000 with persistent volume for SQLite & uploads
docker run -d -p 5000:5000 --name civicfix -v civicfix-data:/app/instance civicfix:v1

# Inspect running container and logs
docker ps
docker logs civicfix

# Stop and remove container (persistent data stays in civicfix-data volume)
docker stop civicfix
docker rm civicfix

# Alternative host port mapping example (access at http://localhost:8080)
docker run -d -p 8080:5000 --name civicfix-alt -v civicfix-data:/app/instance civicfix:v1
```

### Host Port vs. Container Port (`-p HOST:CONTAINER`)
- Inside the container, Gunicorn always listens on **container port `5000`** (`0.0.0.0:5000`).
- `-p 5000:5000` maps your machine's port `5000` to container port `5000` → open `http://localhost:5000`.
- `-p 8080:5000` maps your machine's port `8080` to container port `5000` → open `http://localhost:8080`. This is useful when port `5000` is already busy on the host.

---

## 11. Functional Requirements Checklist (14/14)

1. Secure registration (citizen-only), login, logout & RBAC
2. Complaint reporting with photo upload, location & unique tracking code
3. Automatic keyword-based complaint categorization (admin-overridable)
4. Explainable duplicate complaint detection with upvote-or-continue workflow
5. One-upvote-per-citizen community upvoting with automatic priority recalculation
6. Transparent rule-based priority calculation (severity + upvotes + age)
7. Department routing & smart field worker recommendation (lowest workload preference)
8. Resource (tools & materials) stock tracking, allocation & automatic reusable tool return
9. Strict lifecycle status transitions (`Submitted → Verified → Assigned → In Progress → Resolved → Closed`)
10. Overdue SLA escalation detection without duplicate active escalations
11. Required after-resolution proof photo upload before marking Resolved
12. Citizen reopening with reason & full history preservation
13. Post-closure 1–5 star feedback and rating (duplicate-prevented)
14. In-app notifications & live database-derived analytics dashboard

---

## 12. Troubleshooting

- **Port 5000 already in use:** Run with `$env:PORT="5050"; python run.py` or map Docker `-p 8080:5000`.
- **Missing tables / fresh start:** Delete `instance/civicfix.db` and run `python seed.py`.
- **PowerShell activation blocked:** Run `Set-ExecutionPolicy -Scope CurrentUser RemoteSigned` or invoke `.\.venv\Scripts\python.exe run.py` directly.
- **Demo buttons hidden:** Verify `DEMO_MODE=true` is set in `.env` or environment variables.

Docker CI/CD automation verified using GitHub Actions.
