# QueueCast

A community-powered web app that shows how long the queue is at RTOs, hospitals, banks and
passport offices. People standing in the queue share a quick check-in; QueueCast combines
recent reports into a live estimate and builds a weekday/time-slot history.

**Stack:** HTML + CSS + JavaScript (frontend) · Python Flask REST API (backend) · SQLite (default) or MySQL (database)

## Run it in VS Code (3 minutes)

1. Extract the ZIP and open the `queuecast` folder in VS Code (**File → Open Folder**).
2. Open a terminal (**Terminal → New Terminal**) and create a virtual environment:

   ```bash
   python -m venv .venv
   # Windows:
   .venv\Scripts\activate
   # macOS / Linux:
   source .venv/bin/activate
   ```
3. Install the requirements:

   ```bash
   pip install -r requirements.txt
   ```
4. Start the app:

   ```bash
   python run.py
   ```
5. Open **http://127.0.0.1:5000** in your browser.

The first run creates the database and fills it with demo places and a few weeks of sample
check-ins, so every screen has something to show.

**Demo login:** `demo@queuecast.test` / `demo1234` (or create your own account).
To start with an empty database, delete `queuecast.db` and edit/skip the seeding in `backend/seed.py`.

## Using MySQL instead of SQLite (optional)

1. Run `pip install mysql-connector-python`.
2. Run `database/schema.sql` in MySQL Workbench (it creates the `queuecast` database and tables).
3. Copy `.env.example` to `.env` and set:
   `DATABASE_URL=mysql://root:yourpassword@localhost:3306/queuecast`
4. Run `python run.py` again. Demo data is added automatically if the tables are empty.

## Project structure

```
queuecast/
├── run.py                  # starts the server
├── requirements.txt
├── .env.example            # optional settings (secret key, database)
├── backend/
│   ├── app.py              # Flask app + all REST endpoints
│   ├── estimation.py       # live estimate + historical analysis (synopsis section 9)
│   ├── db.py               # database layer (SQLite / MySQL)
│   ├── config.py           # freshness window, +/-20% band, cooldowns, time slots
│   └── seed.py             # demo data
├── database/
│   └── schema.sql          # MySQL schema (Users, Locations, Queue_Checkins, Reports, Historical_Data)
└── frontend/
    ├── index.html
    ├── css/styles.css
    └── js/ (api.js, app.js)
```

## How the estimate works

For one location, the backend:

1. **Filters** check-ins from the last `W = 45` minutes (shorter if people dispute the estimate).
2. **Weights** each report: `w = 1 - age / W`, so newer reports count more.
3. Takes the weighted mean of `people_ahead` as the queue length **Q**.
4. Finds the service rate **r** from the drop in `people_ahead` between the oldest and newest report
   (`r = (p1 - p2) / (t2 - t1)`). With fewer than two usable reports it uses the location's typical rate.
5. Publishes `E = Q / r` as a range of about ±20% (rounded to 5 minutes), plus the report count and the age of the newest report.

The worked example from the synopsis (25, 20 and 15 people ahead, 20, 8 and 3 minutes ago) is
included as demo data for the first place and gives about 33 minutes.

**Historical view:** every check-in is converted to an estimated total wait
(`wait_so_far + people_ahead / rate`) and averaged per weekday and time slot
(Morning / Afternoon / Evening) into the `Historical_Data` table.

**Confirm / dispute:** "Looks right" and "Looks outdated" are stored in `Reports`.
Repeated disputes shorten the freshness window and mark the estimate as unreliable.

## REST API

| Method | Endpoint | Purpose |
|---|---|---|
| POST | `/api/auth/register`, `/api/auth/login`, `/api/auth/logout` | Account and session |
| GET | `/api/auth/me` | Current user |
| GET | `/api/locations?q=&category=` | Search and browse places with live estimates |
| POST | `/api/locations` | Add a place (login required) |
| GET | `/api/locations/<id>` | Estimate + history for one place |
| POST | `/api/locations/<id>/checkins` | Share a queue update (login required) |
| POST | `/api/locations/<id>/feedback` | `{"type": "confirm" \| "dispute"}` (login required) |

## Notes

- Anyone can view estimates; an account is needed to check in or give feedback.
- Check-in time is recorded by the server, so freshness can't be faked from the browser.
- Limits: one check-in per user per place every 5 minutes; one confirm/dispute every 10 minutes.
- Demo places are fictional examples. Add real ones from the app with **Add a place**.
- Before deploying anywhere public, set a strong `SECRET_KEY` in `.env`.
