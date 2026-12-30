"""
CivicFix — Idempotent Demo Data Seed Script (Coimbatore-Inspired Fictional Dataset).

Creates:
- 5 Wards
- 5 Departments
- 5 Complaint Categories with keyword classification dictionaries
- Demo users for all 4 roles (Citizen, Admin, Department Officer, Field Worker)
- 10 Field Workers (2 per department) with distinct skills
- 24 realistic fictional civic complaints across all statuses, priorities, and wards
- Overdue SLA-breached complaints + active Escalation records
- Upvotes, StatusHistory timelines, Assignments, Notifications, Feedback & Ratings
- Resource inventory (reusable tools & consumable materials) and ResourceAllocations
- Original clearly-labelled illustrative before/after PNG photographs in instance/uploads

Safe to run multiple times: checks existing records before inserting.
"""

from datetime import timedelta
from pathlib import Path

from PIL import Image, ImageDraw, ImageFont

from app import create_app
from app.extensions import db
from app.models import (
    Assignment,
    Category,
    Complaint,
    ComplaintImage,
    Department,
    Escalation,
    Feedback,
    Notification,
    Resource,
    ResourceAllocation,
    StatusHistory,
    Upvote,
    User,
    Ward,
    Worker,
)
from app.models.core import utcnow
from app.services.smart_engine import calculate_priority, compute_due_at

DEMO_PASSWORD = "Password123!"


def _generate_illustrative_photo(upload_dir: Path, filename: str, title: str, subtitle: str, badge: str, bg_top: tuple, bg_bottom: tuple, accent: tuple) -> None:
    """Create a clean, clearly-labelled illustrative PNG photograph for offline demo use."""
    path = upload_dir / filename
    if path.exists():
        return
    upload_dir.mkdir(parents=True, exist_ok=True)
    w, h = 960, 600
    img = Image.new("RGB", (w, h), bg_top)
    draw = ImageDraw.Draw(img)

    # Subtle vertical gradient background
    for y in range(h):
        ratio = y / h
        r = int(bg_top[0] * (1 - ratio) + bg_bottom[0] * ratio)
        g = int(bg_top[1] * (1 - ratio) + bg_bottom[1] * ratio)
        b = int(bg_top[2] * (1 - ratio) + bg_bottom[2] * ratio)
        draw.line([(0, y), (w, y)], fill=(r, g, b))

    # Minimal architectural / urban vector shapes
    draw.rectangle([0, 400, w, h], fill=(15, 23, 42))
    # Road lane markers or horizon lines
    for x in range(40, w, 120):
        draw.rounded_rectangle([x, 488, x + 64, 500], radius=4, fill=(226, 232, 240))
    # Subtle stylized city blocks
    buildings = [(60, 220, 180, 400), (200, 160, 320, 400), (350, 250, 470, 400), (620, 185, 760, 400), (780, 235, 910, 400)]
    for bx1, by1, bx2, by2 in buildings:
        draw.rounded_rectangle([bx1, by1, bx2, by2], radius=8, fill=(255, 255, 255, 40) if False else tuple(min(255, c + 16) for c in bg_top))
        for wy in range(by1 + 22, by2 - 30, 34):
            for wx in range(bx1 + 18, bx2 - 22, 32):
                draw.rectangle([wx, wy, wx + 14, wy + 16], fill=tuple(min(255, c + 36) for c in bg_top))

    # Center spotlight illustration graphic
    draw.ellipse([395, 195, 565, 365], fill=accent)
    draw.ellipse([415, 215, 545, 345], fill=(15, 23, 42))
    # Checkmark for AFTER, alert mark for BEFORE
    if badge.startswith("AFTER"):
        draw.line([(446, 282), (470, 306), (516, 256)], fill=(22, 163, 74), width=14)
    else:
        draw.line([(480, 242), (480, 294)], fill=accent, width=14)
        draw.ellipse([472, 306, 488, 322], fill=accent)

    # Top pill badge
    pill_color = (22, 163, 74) if badge.startswith("AFTER") else (220, 38, 38)
    draw.rounded_rectangle([40, 36, 360, 82], radius=23, fill=pill_color)

    # Load fallback fonts cleanly
    def load_font(size: int):
        for candidate in ("arial.ttf", "DejaVuSans.ttf", "C:/Windows/Fonts/segoeui.ttf", "C:/Windows/Fonts/arial.ttf"):
            try:
                return ImageFont.truetype(candidate, size)
            except Exception:
                continue
        return ImageFont.load_default()

    f_badge = load_font(20)
    f_title = load_font(34)
    f_sub = load_font(21)
    f_note = load_font(16)

    draw.text((64, 48), badge, fill=(255, 255, 255), font=f_badge)

    # Bottom caption strip
    draw.rectangle([0, 415, w, h], fill=(15, 23, 42))
    draw.rectangle([0, 415, w, 421], fill=accent)
    draw.text((44, 444), title, fill=(255, 255, 255), font=f_title)
    draw.text((44, 496), subtitle, fill=(203, 213, 225), font=f_sub)
    draw.text((44, 548), "CivicFix Academic Prototype — Illustrative Fictional Demo Image", fill=(148, 163, 184), font=f_note)

    img.save(path, format="PNG", optimize=True)


def seed_database(app=None) -> None:
    if app is None:
        app = create_app()

    with app.app_context():
        db.create_all()
        upload_dir = Path(app.config["UPLOAD_FOLDER"])

        # 1. Wards (5 Coimbatore-inspired fictional wards)
        ward_defs = [
            ("W-01", "RS Puram", "West Zone", 42000),
            ("W-02", "Gandhipuram", "Central Zone", 58000),
            ("W-03", "Peelamedu", "East Zone", 51000),
            ("W-04", "Saibaba Colony", "North Zone", 39000),
            ("W-05", "Singanallur", "South Zone", 46000),
        ]
        wards = {}
        for code, name, zone, pop in ward_defs:
            w = Ward.query.filter_by(code=code).first()
            if not w:
                w = Ward(code=code, name=name, zone=zone, population_est=pop)
                db.session.add(w)
                db.session.flush()
            wards[code] = w

        # 2. Departments (5 civic departments)
        dept_defs = [
            ("ROADS", "Road Maintenance", "Handles pothole repairs, resurfacing, footpaths, and speed breakers.", "roads@civicfix.demo"),
            ("SANIT", "Sanitation", "Manages solid waste pickup, garbage dumps, bins, and street sweeping.", "sanitation@civicfix.demo"),
            ("WATER", "Water Supply", "Resolves pipeline bursts, drinking water leaks, valves, and tank supply.", "water@civicfix.demo"),
            ("DRAIN", "Drainage", "Clears stormwater drains, blocked sewers, manholes, and stagnant water.", "drainage@civicfix.demo"),
            ("ELECT", "Electrical Maintenance", "Maintains LED streetlights, poles, cables, and public area lighting.", "electrical@civicfix.demo"),
        ]
        depts = {}
        for code, name, desc, email in dept_defs:
            d = Department.query.filter_by(code=code).first()
            if not d:
                d = Department(code=code, name=name, description=desc, contact_email=email)
                db.session.add(d)
                db.session.flush()
            depts[code] = d

        # 3. Categories (5 complaint categories linked to departments)
        cat_defs = [
            ("Road Damage & Potholes", "road-damage", "Potholes, cracked asphalt, broken footpaths, and sunken stretches.", 4, "pothole,road,asphalt,crack,pavement,footpath,speed breaker,bump,tar,pit,crater", "road", "#4F46E5", "ROADS"),
            ("Garbage Accumulation", "garbage-accumulation", "Overflowing bins, uncollected waste, illegal dumping, and foul odour.", 3, "garbage,trash,waste,dump,litter,rubbish,bin,dustbin,overflow,smell,plastic,debris", "trash", "#14B8A6", "SANIT"),
            ("Water Leakage", "water-leakage", "Broken water mains, leaking taps, pipeline bursts, and clean water loss.", 5, "water,leak,pipe,burst,pipeline,tap,supply,seepage,flooding,valve,drinking,tank", "droplet", "#0284C7", "WATER"),
            ("Drainage Blockage", "drainage-blockage", "Choked drains, sewage overflow, broken manhole covers, and waterlogging.", 4, "drain,drainage,sewer,sewage,clog,blocked,gutter,manhole,stormwater,stagnant,choked", "waves", "#F59E0B", "DRAIN"),
            ("Streetlight Failure", "streetlight-failure", "Non-working lamps, flickering LED fixtures, dark stretches, and damaged poles.", 3, "streetlight,street light,light,lamp,pole,bulb,dark,flicker,outage,led,wire", "lightbulb", "#7C3AED", "ELECT"),
        ]
        cats = {}
        for name, slug, desc, sev, kw, icon, color, dcode in cat_defs:
            c = Category.query.filter_by(slug=slug).first()
            if not c:
                c = Category(
                    name=name,
                    slug=slug,
                    description=desc,
                    severity_score=sev,
                    keywords=kw,
                    icon=icon,
                    color=color,
                    department_id=depts[dcode].id,
                )
                db.session.add(c)
                db.session.flush()
            cats[slug] = c

        # 4. Users (Admin, 5 Officers, 10 Field Workers, 5 Citizens)
        def ensure_user(full_name, email, role, phone="", ward_code=None, dept_code=None):
            u = User.query.filter_by(email=email).first()
            if not u:
                u = User(
                    full_name=full_name,
                    email=email,
                    phone=phone,
                    role=role,
                    is_active=True,
                    must_change_password=False,
                    ward_id=wards[ward_code].id if ward_code else None,
                    department_id=depts[dept_code].id if dept_code else None,
                )
                u.set_password(DEMO_PASSWORD)
                db.session.add(u)
                db.session.flush()
            return u

        admin = ensure_user("Priya Nair", "admin@civicfix.demo", "admin", "98400 10001")

        officers = {
            "ROADS": ensure_user("Ramesh Kumar", "roads.officer@civicfix.demo", "officer", "98400 20001", dept_code="ROADS"),
            "SANIT": ensure_user("Kavitha Selvam", "sanitation.officer@civicfix.demo", "officer", "98400 20002", dept_code="SANIT"),
            "WATER": ensure_user("Suresh Babu", "water.officer@civicfix.demo", "officer", "98400 20003", dept_code="WATER"),
            "DRAIN": ensure_user("Meena Krishnan", "drainage.officer@civicfix.demo", "officer", "98400 20004", dept_code="DRAIN"),
            "ELECT": ensure_user("Vijay Anand", "electrical.officer@civicfix.demo", "officer", "98400 20005", dept_code="ELECT"),
        }

        citizens = [
            ensure_user("Arjun Menon", "arjun.citizen@civicfix.demo", "citizen", "98400 30001", ward_code="W-01"),
            ensure_user("Divya Lakshmi", "divya.citizen@civicfix.demo", "citizen", "98400 30002", ward_code="W-02"),
            ensure_user("Sanjay Patel", "sanjay.citizen@civicfix.demo", "citizen", "98400 30003", ward_code="W-03"),
            ensure_user("Ananya Iyer", "ananya.citizen@civicfix.demo", "citizen", "98400 30004", ward_code="W-04"),
            ensure_user("Vikram Rao", "vikram.citizen@civicfix.demo", "citizen", "98400 30005", ward_code="W-05"),
        ]

        worker_defs = [
            ("Karthik Raja", "karthik.worker@civicfix.demo", "ROADS", "pothole patching, asphalt, road roller", True),
            ("Mani Vel", "mani.worker@civicfix.demo", "ROADS", "footpath, concrete, paving, bump repair", True),
            ("Senthil Nathan", "senthil.worker@civicfix.demo", "SANIT", "garbage collection, tipper truck, bin clearing", True),
            ("Lakshmi Devi", "lakshmi.worker@civicfix.demo", "SANIT", "waste segregation, sanitation, street sweeping", True),
            ("Prakash Raj", "prakash.worker@civicfix.demo", "WATER", "pipeline welding, burst repair, leak detection", True),
            ("Bala Murugan", "bala.worker@civicfix.demo", "WATER", "valve repair, drinking water tap, pressure test", True),
            ("Aravind S", "aravind.worker@civicfix.demo", "DRAIN", "drain desilting, jetting, manhole repair", True),
            ("Deepak K", "deepak.worker@civicfix.demo", "DRAIN", "sewage blockage, stormwater, pump operation", False),
            ("Naveen Kumar", "naveen.worker@civicfix.demo", "ELECT", "led streetlight, pole wiring, timer repair", True),
            ("Gokul Prasad", "gokul.worker@civicfix.demo", "ELECT", "cable fault, transformer, lamp replacement", True),
        ]
        workers = {}
        for name, email, dcode, skills, avail in worker_defs:
            u = ensure_user(name, email, "worker", "98400 40000", dept_code=dcode)
            w = Worker.query.filter_by(user_id=u.id).first()
            if not w:
                w = Worker(user_id=u.id, department_id=depts[dcode].id, skills=skills, is_available=avail, max_capacity=5)
                db.session.add(w)
                db.session.flush()
            workers[email] = w

        # 5. Resources (Tools & Materials per department)
        if Resource.query.count() == 0:
            res_defs = [
                ("Vibratory Plate Compactor", "tool", "units", 4, 3, "ROADS"),
                ("Cold Mix Asphalt Bags", "material", "bags", 80, 62, "ROADS"),
                ("Road Safety Cones", "tool", "sets", 12, 9, "ROADS"),
                ("High-Pressure Jetting Hose", "tool", "units", 3, 2, "DRAIN"),
                ("Precast Manhole Covers", "material", "units", 18, 15, "DRAIN"),
                ("Heavy Duty Garbage Bins", "material", "units", 25, 21, "SANIT"),
                ("Sanitation Disinfectant", "material", "litres", 60, 48, "SANIT"),
                ("Pipe Leak Repair Clamps", "material", "units", 30, 22, "WATER"),
                ("Acoustic Leak Detector", "tool", "units", 2, 1, "WATER"),
                ("Hydraulic Aerial Ladder", "tool", "units", 3, 2, "ELECT"),
                ("45W LED Luminaire Fixtures", "material", "units", 40, 31, "ELECT"),
                ("Insulated Voltage Tester", "tool", "units", 6, 5, "ELECT"),
            ]
            for name, rtype, unit, total, avail, dcode in res_defs:
                db.session.add(
                    Resource(
                        name=name,
                        resource_type=rtype,
                        unit=unit,
                        total_quantity=total,
                        available_quantity=avail,
                        department_id=depts[dcode].id,
                    )
                )
            db.session.flush()

        # Skip sample complaints if already seeded
        if Complaint.query.count() >= 20:
            db.session.commit()
            return

        # Generate crisp illustrative before/after photos
        photo_specs = [
            ("demo_pothole_before.png", "DB Road — Deep Asphalt Pothole", "RS Puram Main Junction • Ward W-01", "BEFORE • ISSUE REPORT", (30, 41, 59), (51, 65, 85), (220, 38, 38)),
            ("demo_pothole_after.png", "DB Road — Cold-Mix Resurfacing Complete", "RS Puram Main Junction • Ward W-01", "AFTER • RESOLVED PROOF", (15, 39, 52), (30, 64, 75), (22, 163, 74)),
            ("demo_garbage_before.png", "Overflowing Waste Collection Point", "Cross Cut Road Corner • Ward W-02", "BEFORE • ISSUE REPORT", (39, 39, 58), (64, 62, 89), (245, 158, 11)),
            ("demo_garbage_after.png", "Cleared & Sanitized Collection Zone", "Cross Cut Road Corner • Ward W-02", "AFTER • RESOLVED PROOF", (17, 45, 47), (20, 83, 78), (22, 163, 74)),
            ("demo_water_before.png", "Main Pipeline Leakage Near Bus Stop", "Avinashi Road Service Lane • Ward W-03", "BEFORE • ISSUE REPORT", (15, 38, 66), (29, 78, 118), (2, 132, 199)),
            ("demo_water_after.png", "Clamped & Pressure-Tested Water Pipe", "Avinashi Road Service Lane • Ward W-03", "AFTER • RESOLVED PROOF", (15, 48, 56), (17, 94, 89), (22, 163, 74)),
            ("demo_drain_before.png", "Blocked Stormwater Drainage Grate", "NSR Road Market • Ward W-04", "BEFORE • ISSUE REPORT", (48, 38, 30), (92, 64, 51), (245, 158, 11)),
            ("demo_light_before.png", "Non-Functioning LED Streetlight Pole", "Trichy Road Signal • Ward W-05", "BEFORE • ISSUE REPORT", (23, 27, 54), (49, 46, 129), (124, 58, 237)),
            ("demo_light_after.png", "New 45W LED Fixture Installed & Active", "Trichy Road Signal • Ward W-05", "AFTER • RESOLVED PROOF", (17, 45, 47), (20, 83, 78), (22, 163, 74)),
        ]
        for spec in photo_specs:
            _generate_illustrative_photo(upload_dir, *spec)

        now = utcnow()
        # 24 realistic fictional complaints across all statuses, priorities, wards & categories
        # Tuple: (ref, title, desc, addr, landmark, cat_slug, ward_code, reporter_idx, status, age_hrs, votes, worker_email, before_img, after_img, force_overdue, rating_comment)
        samples = [
            ("CFX-2026-1001", "Deep pothole near DB Road signal", "Large pothole across the left turn lane causing sudden braking and splash hazards for two-wheelers during evening traffic.", "DB Road, West Club Junction", "Opp. Annapoorna Bakery", "road-damage", "W-01", 0, "In Progress", 18, 7, "karthik.worker@civicfix.demo", "demo_pothole_before.png", None, False, None),
            ("CFX-2026-1002", "Major drinking water pipe burst", "Clean drinking water has been gushing out of a cracked main supply line for several hours, wasting water across the service road.", "Avinashi Road Service Lane", "Near Peelamedu Bus Bay", "water-leakage", "W-03", 2, "Assigned", 60, 11, "prakash.worker@civicfix.demo", "demo_water_before.png", None, True, None),
            ("CFX-2026-1003", "Overflowing garbage bins behind market", "Three community waste bins have not been emptied for two days, attracting stray animals and creating strong odour near shops.", "Cross Cut Road 4th Street", "Behind City Arcade", "garbage-accumulation", "W-02", 1, "Verified", 36, 5, None, "demo_garbage_before.png", None, False, None),
            ("CFX-2026-1004", "Choked stormwater drain causing flooding", "Drainage grate is completely blocked with silt and plastic debris, leaving stagnant water over half the road after light rain.", "NSR Road, Market Stretch", "Near Central Pharmacy", "drainage-blockage", "W-04", 3, "In Progress", 72, 9, "aravind.worker@civicfix.demo", "demo_drain_before.png", None, True, None),
            ("CFX-2026-1005", "Streetlight outage on residential lane", "Four consecutive LED streetlights along the park road stopped working last week, making evening walking unsafe for seniors.", "Trichy Road, 2nd Cross", "Beside Green Park", "streetlight-failure", "W-05", 4, "Closed", 140, 6, "naveen.worker@civicfix.demo", "demo_light_before.png", "demo_light_after.png", False, (5, "Prompt replacement and the entire stretch is brightly lit again. Thank you!")),
            ("CFX-2026-1006", "Cracked asphalt and sunken manhole edge", "Road surface around the center utility cover has caved in by nearly 10 cm, creating a dangerous bump for buses and commuters.", "Mettupalayam Road, North Flyover", "Near Metro Hardware", "road-damage", "W-04", 3, "Submitted", 8, 2, None, "demo_pothole_before.png", None, False, None),
            ("CFX-2026-1007", "Broken footpath slabs near school gate", "Uneven paving blocks force students to walk on the busy carriageway during morning drop-off hours.", "Thadagam Road", "Outside St. Joseph Primary Gate", "road-damage", "W-01", 0, "Resolved", 92, 8, "mani.worker@civicfix.demo", "demo_pothole_before.png", "demo_pothole_after.png", False, None),
            ("CFX-2026-1008", "Continuous water leakage from street valve", "Steady seepage from a corroded underground valve box is forming muddy pools along the bus stop entrance.", "Dr. Nanjappa Road", "Gandhipuram Town Hall", "water-leakage", "W-02", 1, "Submitted", 5, 3, None, "demo_water_before.png", None, False, None),
            ("CFX-2026-1009", "Illegal construction debris dump", "Mixed rubble, concrete bags, and plastic waste were dumped beside the vacant corner plot overnight.", "Hope College East Avenue", "Next to Water Tank", "garbage-accumulation", "W-03", 2, "Assigned", 28, 4, "senthil.worker@civicfix.demo", "demo_garbage_before.png", None, False, None),
            ("CFX-2026-1010", "Sewage overflow near apartment lane", "Foul wastewater is backing up from a clogged inspection chamber right outside two apartment entrances.", "Bharathi Park 3rd Cross", "Opposite Oak Residency", "drainage-blockage", "W-01", 0, "Verified", 54, 10, None, "demo_drain_before.png", None, True, None),
            ("CFX-2026-1011", "Flickering LED street lamp pole #14", "Lamp turns on and off every few seconds throughout the night and emits a buzzing sound.", "Alagesan Road", "Near Community Library", "streetlight-failure", "W-04", 3, "Assigned", 20, 2, "gokul.worker@civicfix.demo", "demo_light_before.png", None, False, None),
            ("CFX-2026-1012", "Pothole cluster near railway underpass", "Multiple shallow potholes merged into a wide crater that fills with muddy water every evening.", "Singanallur Bypass Road", "Before Flyover Ramp", "road-damage", "W-05", 4, "Closed", 180, 12, "karthik.worker@civicfix.demo", "demo_pothole_before.png", "demo_pothole_after.png", False, (4, "Solid asphalt patch job; traffic flow is much smoother now.")),
            ("CFX-2026-1013", "Public drinking water tap broken", "Brass tap head is missing at the roadside kiosk, causing non-stop water wastage day and night.", "Ondipudur Main Road", "Near Fish Market", "water-leakage", "W-05", 4, "Closed", 110, 5, "bala.worker@civicfix.demo", "demo_water_before.png", "demo_water_after.png", False, (5, "Fixed quickly within a day. Appreciate the water conservation response!")),
            ("CFX-2026-1014", "Uncollected organic waste pile", "Leaf litter and vegetable waste piled near the corner junction has started blocking pedestrian access.", "Sathy Road, Bus Depot Lane", "Opp. Cooperative Bank", "garbage-accumulation", "W-02", 1, "Closed", 160, 4, "lakshmi.worker@civicfix.demo", "demo_garbage_before.png", "demo_garbage_after.png", False, (4, "Area was swept and disinfected properly.")),
            ("CFX-2026-1015", "Damaged manhole cover missing slab", "Stormwater manhole cover is cracked on one side; pedestrians could easily trip in low light.", "Fun Mall Approach Road", "Beside Service Gate 2", "drainage-blockage", "W-03", 2, "Submitted", 14, 6, None, "demo_drain_before.png", None, False, None),
            ("CFX-2026-1016", "Dark pedestrian crossing stretch", "Overhead streetlight at the zebra crossing has been completely off for ten days.", "Race Course Outer Ring", "South Entrance Gate", "streetlight-failure", "W-02", 1, "Resolved", 66, 7, "naveen.worker@civicfix.demo", "demo_light_before.png", "demo_light_after.png", False, None),
            ("CFX-2026-1017", "Road surface edge erosion after rains", "Left shoulder near the curve has washed away creating a drop-off dangerous for cyclists.", "Kamarajar Road", "Near ESI Hospital Stop", "road-damage", "W-05", 4, "Verified", 30, 3, None, None, None, False, None),
            ("CFX-2026-1018", "Dustbin lid broken and overflowing", "Community blue bin lid is torn off and wet waste spills onto the footpath every afternoon.", "Bharathiyar Road", "Near Bakery Corner", "garbage-accumulation", "W-04", 3, "In Progress", 22, 3, "senthil.worker@civicfix.demo", "demo_garbage_before.png", None, False, None),
            ("CFX-2026-1019", "Minor pipeline seepage at apartment wall", "Slow water seepage from the feeder pipe junction has made the concrete slab slippery.", "TV Samy Road West", "Adjacent to Post Office", "water-leakage", "W-01", 0, "Verified", 19, 2, None, "demo_water_before.png", None, False, None),
            ("CFX-2026-1020", "Stormwater culvert clogged with branches", "Tree branches and plastic sacks trapped inside the culvert pipe prevent rainwater drainage.", "Velankanni Nagar Main", "East Culvert Bridge", "drainage-blockage", "W-05", 4, "Closed", 190, 8, "aravind.worker@civicfix.demo", "demo_drain_before.png", None, False, (5, "Cleared before the rain started—excellent preventive maintenance.")),
            ("CFX-2026-1021", "Exposed loose wire on streetlight pole", "Inspection panel door on pole #22 is missing with low-hanging insulated cables visible.", "Hopes College Junction", "Opp. Metro Plaza", "streetlight-failure", "W-03", 2, "Submitted", 6, 9, None, "demo_light_before.png", None, False, None),
            ("CFX-2026-1022", "Speed breaker paint faded completely", "Unmarked hump on the main avenue causes sudden jolts and near-misses at night.", "Cowley Brown Road", "Near Science College", "road-damage", "W-01", 0, "Submitted", 11, 1, None, None, None, False, None),
            ("CFX-2026-1023", "Blocked side gutter outside clinic", "Stagnant water in the roadside gutter is breeding mosquitoes near the outpatient entrance.", "100 Feet Road, Extension", "Beside Sunrise Clinic", "drainage-blockage", "W-02", 1, "Resolved", 84, 6, "aravind.worker@civicfix.demo", "demo_drain_before.png", "demo_garbage_after.png", False, None),
            ("CFX-2026-1024", "Community park garbage not cleared", "Weekend park waste bags remain stacked near the exit gate and need urgent pickup.", "Venkatasamy Road East", "Near Children Park", "garbage-accumulation", "W-01", 0, "Closed", 150, 5, "lakshmi.worker@civicfix.demo", "demo_garbage_before.png", "demo_garbage_after.png", False, (4, "Cleared cleanly and new bin liners placed.")),
        ]

        created_complaints = []
        for row in samples:
            (ref, title, desc, addr, landmark, cat_slug, wcode, r_idx, status, age_hrs, votes, w_email, b_img, a_img, force_overdue, fb_data) = row
            if Complaint.query.filter_by(reference_code=ref).first():
                continue

            cat = cats[cat_slug]
            created_at = now - timedelta(hours=age_hrs)
            prio = calculate_priority(cat, upvote_count=votes, created_at=created_at)
            due_at = (now - timedelta(hours=18)) if force_overdue else compute_due_at(prio["priority"], created_at)
            worker = workers[w_email] if w_email else None
            reporter = citizens[r_idx]
            dept = cat.department
            officer = officers[dept.code]

            resolved_at = (created_at + timedelta(hours=max(10, age_hrs * 0.55))) if status in {"Resolved", "Closed"} else None
            closed_at = (created_at + timedelta(hours=max(14, age_hrs * 0.72))) if status == "Closed" else None

            c = Complaint(
                reference_code=ref,
                title=title,
                description=desc,
                address=addr,
                landmark=landmark,
                status=status,
                priority=prio["priority"],
                priority_score=prio["score"],
                priority_explanation=prio["explanation"],
                auto_categorized=True,
                upvote_count=votes,
                category_id=cat.id,
                department_id=dept.id,
                ward_id=wards[wcode].id,
                reporter_id=reporter.id,
                assigned_worker_id=worker.id if worker else None,
                due_at=due_at,
                resolved_at=resolved_at,
                closed_at=closed_at,
                created_at=created_at,
                updated_at=closed_at or resolved_at or now,
            )
            db.session.add(c)
            db.session.flush()
            created_complaints.append(c)

            if b_img:
                db.session.add(ComplaintImage(complaint_id=c.id, image_type="before", filename=b_img, original_name=b_img, uploaded_by_id=reporter.id, uploaded_at=created_at))
            if a_img and worker:
                db.session.add(ComplaintImage(complaint_id=c.id, image_type="after", filename=a_img, original_name=a_img, uploaded_by_id=worker.user_id, uploaded_at=resolved_at or now))

            # Populate upvotes from distinct sample citizens (up to 5 real rows + seeded community count)
            for idx in range(min(votes, len(citizens))):
                db.session.add(Upvote(complaint_id=c.id, user_id=citizens[idx].id, created_at=created_at + timedelta(hours=idx + 1)))

            # Build realistic lifecycle history timeline
            steps = ["Submitted"]
            if status in {"Verified", "Assigned", "In Progress", "Resolved", "Closed"}:
                steps.append("Verified")
            if status in {"Assigned", "In Progress", "Resolved", "Closed"}:
                steps.append("Assigned")
            if status in {"In Progress", "Resolved", "Closed"}:
                steps.append("In Progress")
            if status in {"Resolved", "Closed"}:
                steps.append("Resolved")
            if status == "Closed":
                steps.append("Closed")

            prev = None
            for i, st in enumerate(steps):
                ts = created_at + timedelta(hours=min(age_hrs - 0.5, i * 6))
                actor = reporter if st in {"Submitted", "Closed"} else (admin if st == "Verified" else (officer if st == "Assigned" else (worker.user if worker else officer)))
                note_text = {
                    "Submitted": f"Submitted under {cat.name} (auto-categorized).",
                    "Verified": f"Verified by admin and routed to {dept.name}.",
                    "Assigned": f"Assigned to {worker.user.full_name}." if worker else "Assigned to field team.",
                    "In Progress": "Field worker arrived on site and started repair work.",
                    "Resolved": "Resolution completed with photographic verification proof.",
                    "Closed": "Citizen verified the work and closed the complaint.",
                }[st]
                db.session.add(StatusHistory(complaint_id=c.id, from_status=prev, to_status=st, changed_by_id=actor.id, note=note_text, created_at=ts))
                prev = st

            if worker and status in {"Assigned", "In Progress", "Resolved", "Closed"}:
                db.session.add(Assignment(complaint_id=c.id, worker_id=worker.id, assigned_by_id=officer.id, recommendation_score=86.5, is_override=False, notes="Recommended based on department, skill match, and low workload.", is_active=status in {"Assigned", "In Progress"}, assigned_at=created_at + timedelta(hours=8)))

            if force_overdue and status not in {"Resolved", "Closed"}:
                db.session.add(Escalation(complaint_id=c.id, reason=f"SLA breach: unresolved past {prio['priority']} priority deadline.", escalation_level=1, is_active=True, escalated_at=now - timedelta(hours=4)))

            if fb_data and status == "Closed":
                rating, comment = fb_data
                db.session.add(Feedback(complaint_id=c.id, user_id=reporter.id, rating=rating, comment=comment, created_at=closed_at + timedelta(hours=2)))

        # Seed a couple of resource allocations for realism
        asphalt = Resource.query.filter_by(name="Cold Mix Asphalt Bags").first()
        compactor = Resource.query.filter_by(name="Vibratory Plate Compactor").first()
        c_pothole = Complaint.query.filter_by(reference_code="CFX-2026-1001").first()
        if asphalt and c_pothole and ResourceAllocation.query.count() == 0:
            db.session.add(ResourceAllocation(resource_id=asphalt.id, complaint_id=c_pothole.id, allocated_by_id=officers["ROADS"].id, quantity=6, status="allocated"))
        if compactor and c_pothole and ResourceAllocation.query.count() == 1:
            db.session.add(ResourceAllocation(resource_id=compactor.id, complaint_id=c_pothole.id, allocated_by_id=officers["ROADS"].id, quantity=1, status="allocated"))

        # Seed welcome & status notifications for demo roles
        if Notification.query.count() == 0:
            c1 = Complaint.query.filter_by(reference_code="CFX-2026-1001").first()
            c2 = Complaint.query.filter_by(reference_code="CFX-2026-1002").first()
            c7 = Complaint.query.filter_by(reference_code="CFX-2026-1007").first()
            db.session.add_all([
                Notification(user_id=citizens[0].id, complaint_id=c7.id if c7 else None, title="Action Needed: Verify CFX-2026-1007", message="Broken footpath slabs repair is marked Resolved. Confirm & rate or reopen if unresolved.", level="success"),
                Notification(user_id=citizens[0].id, complaint_id=c1.id if c1 else None, title="Work In Progress: CFX-2026-1001", message="Karthik Raja has started asphalt patching at DB Road.", level="info"),
                Notification(user_id=admin.id, complaint_id=c2.id if c2 else None, title="Overdue Escalation: CFX-2026-1002", message="Water pipe burst at Avinashi Road has breached its Critical SLA deadline.", level="danger"),
                Notification(user_id=officers["ROADS"].id, complaint_id=c1.id if c1 else None, title="Department Active Task: CFX-2026-1001", message="High-priority pothole repair is currently In Progress in RS Puram.", level="warning"),
                Notification(user_id=workers["karthik.worker@civicfix.demo"].user_id, complaint_id=c1.id if c1 else None, title="Active Assignment: CFX-2026-1001", message="Upload an after-resolution photo once patching is completed.", level="info"),
            ])

        db.session.commit()
        print(f"CivicFix demo database seeded successfully ({Complaint.query.count()} complaints, {User.query.count()} users, {Ward.query.count()} wards).")


if __name__ == "__main__":
    seed_database()
