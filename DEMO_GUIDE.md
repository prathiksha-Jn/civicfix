# CivicFix — 5-Minute Live Demonstration Guide

Follow this timed script to showcase all 4 roles, all 4 team modules, and all smart algorithms smoothly.

> **Development-Only Credentials Notice:** The accounts below are **development-only** fictional test accounts kept privately in this document for academic assessment. They are **not** displayed on the public login page. Outside demo environments, set `DEMO_MODE=false` (which disables `/demo-login/<role>`) and remove or deactivate seeded demo accounts in the database.

---

## Development-Only Assessment Credentials

All seeded demo accounts use the password: **`Password123!`**

| Role | Email | Dashboard |
|---|---|---|
| Citizen | `arjun.citizen@civicfix.demo` | `/citizen/dashboard` |
| Administrator | `admin@civicfix.demo` | `/admin/dashboard` |
| Department Officer (Road Maintenance) | `roads.officer@civicfix.demo` | `/officer/dashboard` |
| Field Worker (Road Maintenance) | `karthik.worker@civicfix.demo` | `/worker/dashboard` |

Additional department officers (`sanitation.officer@civicfix.demo`, `water.officer@civicfix.demo`, `drainage.officer@civicfix.demo`, `electrical.officer@civicfix.demo`) and field workers seeded by `seed.py` share the same development-only password.

---

### Minute 0:00 – 0:45 | Public Landing Page & Transparency
1. Open **http://127.0.0.1:5000**.
2. Highlight the **custom logo**, **city SVG illustration**, **academic prototype banner**, and **live database-derived statistics** (Reported, Resolved, Resolution Rate, Active Wards).
3. Scroll briefly through the **5 Categories**, **How CivicFix Works**, **6-stage Lifecycle Bar**, and **Recent Community Feed**.

### Minute 0:45 – 2:00 | Module 1 & 2 — Citizen Smart Reporting
1. Click **Sign In** and enter the **Citizen** credentials (`arjun.citizen@civicfix.demo`).
2. Open **Report an Issue** (`/report`).
3. Type title: `Large pothole near DB Road signal` and ward `RS Puram`.
   - Point out the **live Smart Processing Preview** auto-detecting *Road Damage & Potholes → Road Maintenance* and displaying the transparent priority score!
   - Point out the **Duplicate Complaint Suggestion Card** matching `CFX-2026-1001` via `difflib` similarity.
4. Submit a new unique issue (e.g. `Broken street lamp near Peelamedu park` with a photo upload). Copy the generated tracking reference ID (`CFX-2026-XXXXX`).

### Minute 2:00 – 2:45 | Module 3 — Admin Verification & Analytics
1. Sign out (or open an incognito window) → Sign in with the **Administrator** credentials (`admin@civicfix.demo`).
2. Showcase the **6 live KPI cards** and **4 interactive offline Chart.js charts** (Category, Ward, Priority, Worker Workload).
3. Click **Verify** on the newly submitted complaint — status moves from `Submitted → Verified` and routes automatically to Electrical Maintenance.
4. Open **Escalations** (`/admin/escalations`) to show duplicate-free overdue SLA breach records.

### Minute 2:45 – 3:45 | Module 3 — Department Officer Assignment & Resources
1. Sign in with the **Department Officer** credentials (`roads.officer@civicfix.demo`).
2. Show the **Smart Worker Recommendation** dropdown — top eligible worker with lowest active workload is highlighted with a star (`★`). Assign a verified complaint.
3. Open **Resources** (`/officer/resources`) → allocate a tool (e.g., *Vibratory Plate Compactor*) to an active complaint and show available stock decreasing automatically.

### Minute 3:45 – 4:30 | Field Worker Execution & Proof Upload
1. Sign in with the **Field Worker** credentials (`karthik.worker@civicfix.demo`).
2. Click **Start Work** on an assigned complaint (`Assigned → In Progress`).
3. Show that resolving requires uploading an **After-Resolution Proof Photo**. Upload a PNG/JPG photo and click **Upload Proof & Mark Resolved**.

### Minute 4:30 – 5:00 | Near-Real-Time Sync, Verification & Feedback
1. Switch back to the Citizen tracking tab (`/complaints/CFX-2026-1007` or your new complaint).
2. Point out the **Live Sync (5s)** pill — status updates automatically without manual refresh.
3. Compare the **Before & After** photographs side-by-side.
4. Click **Confirm Resolution & Close**, then submit a **5-star rating & comment**. Mention the **Reopen** option for unsatisfactory fixes.
