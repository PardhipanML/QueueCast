import re
import socket
import segno
from markupsafe import escape
from markupsafe import escape
from datetime import timedelta
from flask import Flask, jsonify, request, session, send_from_directory
from werkzeug.security import generate_password_hash, check_password_hash

from .import config, db, estimation as est
from .seed import seed_if_empty

CATEGORIES = ["RTO", "Hospital", "Bank", "Passport office", "Other"]
DEFAULT_RATES = {"RTO": 0.6, "Hospital": 0.35, "Bank": 0.5, "Passport office": 0.45, "Other": 0.4}
EMAIL_RE = re.compile(r"^[^@\s]+@[^@\s]+\.[^@\s]+$")

def lan_ip():
    """This computer's address on the Wi-Fi network."""
    with socket.socket(socket.AF_INET, socket.SOCK_DGRAM) as s:
        try:
            s.connect(("10.255.255.255", 1))
            return s.getsockname()[0]
        except OSError:
            return "127.0.0.1"

        
def create_app():
    app = Flask(__name__, static_folder=str(config.BASE_DIR / "frontend"), static_url_path="")
    app.secret_key = config.SECRET_KEY
    app.config.update(SESSION_COOKIE_SAMESITE="Lax", SESSION_COOKIE_HTTPONLY=True,
                      PERMANENT_SESSION_LIFETIME=timedelta(days=14))
    db.init_db()
    seed_if_empty()

    # ------------------------------------------------------------ helpers
    def err(message, code=400):
        return jsonify({"error": message}), code

    def current_user():
        uid = session.get("user_id")
        if not uid:
            return None
        return db.query("SELECT user_id, name, email FROM Users WHERE user_id = ?", (uid,), one=True)

    def need_login():
        return err("Please log in to do this.", 401)

    def int_field(data, key, lo, hi, label):
        try:
            value = int(data.get(key))
        except (TypeError, ValueError):
            raise ValueError(f"{label} must be a whole number.")
        if not lo <= value <= hi:
            raise ValueError(f"{label} must be between {lo} and {hi}.")
        return value

    def get_location(location_id):
        return db.query("SELECT * FROM Locations WHERE location_id = ?", (location_id,), one=True)

    def public_location(row):
        return {"id": row["location_id"], "name": row["location_name"],
                "category": row["category"], "address": row["address"]}

    # ------------------------------------------------------------ pages
    @app.get("/")
    def index():
        return send_from_directory(app.static_folder, "index.html")

    @app.get("/qr")
    def qr_page():
        url = config.PUBLIC_URL or request.host_url
        host = request.host.split(":")[0]
        if not config.PUBLIC_URL and host in ("127.0.0.1", "localhost"):
            url = url.replace(host, lan_ip(), 1)
        image = segno.make(url, error="m").svg_data_uri(scale=10, border=4, light="white")
        return f"""<!doctype html>
<html lang="en">
<head>
  <meta charset="utf-8">
  <meta name="viewport" content="width=device-width, initial-scale=1">
  <title>QueueCast QR code</title>
</head>
<body style="font-family:sans-serif;text-align:center;padding:24px;background:white;color:black">
  <h1>QueueCast</h1>
  <p>Scan to see the wait before you go</p>
  <img src="{image}" alt="QR code for QueueCast" style="width:100%;max-width:360px">
  <p>{escape(url)}</p>
</body>
</html>"""

    # ------------------------------------------------------------ auth
    @app.post("/api/auth/register")
    def register():
        d = request.get_json(silent=True) or {}
        name = (d.get("name") or "").strip()
        email = (d.get("email") or "").strip().lower()
        password = d.get("password") or ""
        if len(name) < 2:
            return err("Please enter your name.")
        if not EMAIL_RE.match(email):
            return err("Please enter a valid email address.")
        if len(password) < 6:
            return err("Password needs at least 6 characters.")
        if db.query("SELECT 1 AS x FROM Users WHERE email = ?", (email,), one=True):
            return err("An account with this email already exists. Try logging in.", 409)
        uid = db.execute(
            "INSERT INTO Users (name, email, password_hash, created_at) VALUES (?, ?, ?, ?)",
            (name, email, generate_password_hash(password), est.ts(est.now())))
        session.permanent = True
        session["user_id"] = uid
        return jsonify({"user": {"user_id": uid, "name": name, "email": email}}), 201

    @app.post("/api/auth/login")
    def login():
        d = request.get_json(silent=True) or {}
        email = (d.get("email") or "").strip().lower()
        user = db.query("SELECT * FROM Users WHERE email = ?", (email,), one=True)
        if not user or not check_password_hash(user["password_hash"], d.get("password") or ""):
            return err("Email or password is incorrect.", 401)
        session.permanent = True
        session["user_id"] = user["user_id"]
        return jsonify({"user": {"user_id": user["user_id"], "name": user["name"], "email": user["email"]}})

    @app.post("/api/auth/logout")
    def logout():
        session.clear()
        return jsonify({"ok": True})

    @app.get("/api/auth/me")
    def me():
        return jsonify({"user": current_user()})

    # ------------------------------------------------------------ locations
    @app.get("/api/categories")
    def categories():
        return jsonify({"categories": CATEGORIES})

    @app.get("/api/locations")
    def list_locations():
        q = (request.args.get("q") or "").strip().lower()
        cat = (request.args.get("category") or "").strip()
        sql, args = "SELECT * FROM Locations WHERE 1=1", []
        if q:
            sql += " AND (LOWER(location_name) LIKE ? OR LOWER(address) LIKE ?)"
            args += [f"%{q}%", f"%{q}%"]
        if cat and cat != "All":
            sql += " AND category = ?"
            args.append(cat)
        sql += " ORDER BY location_name"
        out = []
        for row in db.query(sql, args):
            item = public_location(row)
            item["estimate"] = est.compute_estimate(row["location_id"])
            typical = est.history_summary(row["location_id"])["typical_now"]
            item["typical_now"] = typical["avg"] if typical else None
            out.append(item)
        return jsonify({"locations": out})

    @app.post("/api/locations")
    def add_location():
        if not current_user():
            return need_login()
        d = request.get_json(silent=True) or {}
        name = (d.get("name") or "").strip()
        address = (d.get("address") or "").strip()
        category = d.get("category") if d.get("category") in CATEGORIES else "Other"
        if len(name) < 3:
            return err("Please enter the name of the place.")
        if len(address) < 3:
            return err("Please enter the address or area.")
        if db.query("SELECT 1 AS x FROM Locations WHERE LOWER(location_name) = ? AND LOWER(address) = ?",
                    (name.lower(), address.lower()), one=True):
            return err("This place is already listed. Search for it on the home page.", 409)
        lid = db.execute(
            "INSERT INTO Locations (location_name, category, address, default_rate) VALUES (?, ?, ?, ?)",
            (name, category, address, DEFAULT_RATES[category]))
        return jsonify({"location": public_location(get_location(lid))}), 201

    @app.get("/api/locations/<int:location_id>")
    def location_detail(location_id):
        row = get_location(location_id)
        if not row:
            return err("We couldn't find that place.", 404)
        user = current_user()
        cooldown = None
        if user:
            since = est.ts(est.now() - timedelta(minutes=config.CHECKIN_COOLDOWN_MIN))
            last = db.query(
                "SELECT created_at FROM Queue_Checkins WHERE location_id = ? AND user_id = ? "
                "AND created_at >= ? ORDER BY created_at DESC",
                (location_id, user["user_id"], since), one=True)
            if last:
                wait = config.CHECKIN_COOLDOWN_MIN - (est.now() - est.parse(last["created_at"])).total_seconds() / 60
                cooldown = max(1, int(round(wait)))
        return jsonify({
            "location": public_location(row),
            "estimate": est.compute_estimate(location_id),
            "history": est.history_summary(location_id),
            "checkin_cooldown": cooldown,
        })

    # ------------------------------------------------------------ check-in
    @app.post("/api/locations/<int:location_id>/checkins")
    def checkin(location_id):
        user = current_user()
        if not user:
            return need_login()
        if not get_location(location_id):
            return err("We couldn't find that place.", 404)
        d = request.get_json(silent=True) or {}
        try:
            ahead = int_field(d, "people_ahead", 0, 500, "People ahead")
            waited = int_field(d, "wait_so_far", 0, 600, "Time waited")
        except ValueError as e:
            return err(str(e))
        since = est.ts(est.now() - timedelta(minutes=config.CHECKIN_COOLDOWN_MIN))
        if db.query("SELECT 1 AS x FROM Queue_Checkins WHERE location_id = ? AND user_id = ? AND created_at >= ?",
                    (location_id, user["user_id"], since), one=True):
            return err(f"You just checked in here. You can update again in a few minutes.", 429)
        # created_at is written by the server, never by the client
        db.execute(
            "INSERT INTO Queue_Checkins (location_id, user_id, people_ahead, wait_so_far, created_at) "
            "VALUES (?, ?, ?, ?, ?)",
            (location_id, user["user_id"], ahead, waited, est.ts(est.now())))
        est.rebuild_history(location_id)
        return jsonify({"estimate": est.compute_estimate(location_id),
                        "history": est.history_summary(location_id)}), 201

    # ------------------------------------------------------------ feedback
    @app.post("/api/locations/<int:location_id>/feedback")
    def feedback(location_id):
        user = current_user()
        if not user:
            return need_login()
        if not get_location(location_id):
            return err("We couldn't find that place.", 404)
        kind = (request.get_json(silent=True) or {}).get("type")
        if kind not in ("confirm", "dispute"):
            return err("Choose confirm or dispute.")
        if not est.compute_estimate(location_id)["has_live"]:
            return err("There is no recent estimate to confirm or dispute yet.")
        since = est.ts(est.now() - timedelta(minutes=config.FEEDBACK_COOLDOWN_MIN))
        if db.query("SELECT 1 AS x FROM Reports WHERE location_id = ? AND user_id = ? AND created_at >= ?",
                    (location_id, user["user_id"], since), one=True):
            return err("Thanks, you already gave feedback here a moment ago.", 429)
        db.execute("INSERT INTO Reports (location_id, user_id, report_type, created_at) VALUES (?, ?, ?, ?)",
                   (location_id, user["user_id"], kind, est.ts(est.now())))
        return jsonify({"estimate": est.compute_estimate(location_id)}), 201

    @app.errorhandler(404)
    def not_found(_):
        if request.path.startswith("/api/"):
            return err("Not found.", 404)
        return send_from_directory(app.static_folder, "index.html")

    return app
