# CivicFix — Live Faculty Modification Guide

This guide maps common live assessment modification requests directly to the exact file, setting, or function so any team member can apply and explain changes in under 60 seconds.

---

## 1. Change Application Title / Tagline

- **File:** `app/config.py`
- **Keys:** `APP_TITLE`, `APP_SUBTITLE`, `APP_TAGLINE`
- **Example:**
  ```python
  APP_TITLE = os.getenv("APP_TITLE", "CoimbatoreFix")
  APP_TAGLINE = os.getenv("APP_TAGLINE", "Faster Repairs. Smarter Wards.")
  ```
- **Also check:** `app/templates/base_public.html` and `app/templates/base_dashboard.html` automatically read `{{ app_title }}` and `{{ app_tagline }}` from the context processor in `app/__init__.py`.

---

## 2. Change Brand Colors

- **File:** `app/static/css/civicfix.css`
- **Section:** `:root { ... }` at the top of the file
- **Example:** Change primary brand accent from Indigo (`#4F46E5`) to Emerald (`#059669`):
  ```css
  :root {
    --color-indigo: #059669;
    --color-indigo-dark: #047857;
    --color-indigo-soft: #D1FAE5;
  }
  ```
  Hard-refresh the browser (`Ctrl + Shift + R`).

---

## 3. Add a New Complaint Category

1. **Seed script (`seed.py`)** — Add a tuple inside `cat_defs`:
   ```python
   ("Park & Tree Hazards", "park-hazards", "Fallen branches, damaged benches, or overgrown park trees.", 3, "tree,branch,park,bench,fallen", "waves", "#059669", "SANIT"),
   ```
2. **Keywords dictionary (`app/config.py`)** — Add to `CATEGORY_KEYWORDS`:
   ```python
   "park-hazards": ["tree", "branch", "park", "bench", "fallen"],
   ```
3. Re-run `python seed.py` (safe and idempotent — existing records stay intact).

---

## 4. Change Priority Calculation Weights & Thresholds

- **File:** `app/config.py`
- **Used in:** `app/services/smart_engine.py` → `calculate_priority()`
- **Example:** Give community upvotes higher impact:
  ```python
  PRIORITY_WEIGHTS = {
      "severity_weight": 12.0,
      "upvote_weight": 6.0,      # increased from 4.0
      "upvote_cap": 40.0,        # increased from 32.0
      "age_per_hour_weight": 0.45,
      "age_cap": 28.0,
  }
  PRIORITY_THRESHOLDS = {
      "Critical": 72.0,          # lowered from 78.0
      "High": 52.0,
      "Medium": 32.0,
      "Low": 0.0,
  }
  ```

---

## 5. Change Duplicate Detection Threshold

- **File:** `app/config.py`
- **Key:** `DUPLICATE_SIMILARITY_THRESHOLD` (default `0.52`)
- **Used in:** `app/services/smart_engine.py` → `detect_duplicates()`
- **Lower** (`0.40`) = catches more potential duplicates; **Higher** (`0.70`) = stricter matching only.

---

## 6. Change Complaint Resolution Deadlines (SLA Hours)

- **File:** `app/config.py`
- **Key:** `RESOLUTION_DEADLINES_HOURS`
- **Used in:** `app/services/smart_engine.py` → `compute_due_at()`
- **Example:**
  ```python
  RESOLUTION_DEADLINES_HOURS = {
      "Critical": 12,   # tightened from 24h
      "High": 36,
      "Medium": 72,
      "Low": 120,
  }
  ```

---

## 7. Change Worker Assignment Recommendation Rules

- **File:** `app/config.py` → `WORKER_ASSIGNMENT_RULES`
- **Used in:** `app/services/smart_engine.py` → `recommend_workers()`
- **Example:** Strongly penalize busy workers:
  ```python
  WORKER_ASSIGNMENT_RULES = {
      "department_match_bonus": 45.0,
      "skill_match_bonus": 25.0,
      "availability_bonus": 20.0,
      "workload_penalty_per_task": 15.0,  # raised from 8.0
      "max_capacity_default": 5,
  }
  ```

---

## 8. Change Dashboard Card Labels

- **File:** `app/config.py` → `DASHBOARD_LABELS`
- **Example:**
  ```python
  DASHBOARD_LABELS = {
      "total": "All Reported Issues",
      "overdue": "SLA Breached Issues",
      ...
  }
  ```
  Reflected automatically in `admin/dashboard.html` and `officer/dashboard.html`.

---

## 9. Add a Municipal Ward

- **Option A (Live UI — zero code edits!):** Sign in as Admin → **Wards** (`/admin/wards`) → fill Code (`W-06`), Name (`Ukkadam`), Zone, Population → click **Add Ward**.
- **Option B (Seed data):** Add `("W-06", "Ukkadam", "South Zone", 38000)` to `ward_defs` in `seed.py` and run `python seed.py`.

---

## 10. Change Application Port

- **Local run:**
  ```powershell
  $env:PORT="5050"; python run.py
  ```
  Or edit default in `app/config.py`: `PORT = int(os.getenv("PORT", "5050"))`.
- **Docker host port (no rebuild needed):**
  ```powershell
  docker run -d -p 8080:5000 --name civicfix-alt -v civicfix-data:/app/instance civicfix:v1
  ```

---

## 11. Change Near-Real-Time Polling Interval

- **File:** `app/config.py`
- **Key:** `POLLING_INTERVAL_MS` (milliseconds; default `5000` = 5 seconds)
- **Example:** Set to 3 seconds:
  ```python
  POLLING_INTERVAL_MS = int(os.getenv("POLLING_INTERVAL_MS", "3000"))
  ```
- **Or via env:** `$env:POLLING_INTERVAL_MS="3000"; python run.py`
- **Consumed by:** `app/static/js/app.js` via `window.CIVICFIX_POLL_MS`.
