import sqlite3
from pathlib import Path
from datetime import date, datetime, timedelta
from statistics import median

from flask import (
    Flask,
    render_template,
    request,
    redirect,
    url_for,
    abort
)

app = Flask(__name__)

DB_PATH = Path(__file__).with_name("hakemukset.db")

STATUSES = [
    "Odottaa",
    "Haastattelu",
    "Hylätty",
    "Tarjous"
]

# TIETOKANTAYHTEYS

def get_db():
    con = sqlite3.connect(DB_PATH)
    con.row_factory = sqlite3.Row
    return con

# TIETOKANNAN ALUSTUS

def init_db():
    con = get_db()

    with con:
        con.execute("""
            CREATE TABLE IF NOT EXISTS applications (
                id INTEGER PRIMARY KEY,
                company TEXT NOT NULL,
                role TEXT NOT NULL,
                applied_on TEXT NOT NULL,
                status TEXT NOT NULL DEFAULT 'Odottaa',
                job_url TEXT,
                notes TEXT
            )
        """)

        con.execute("""
            CREATE TABLE IF NOT EXISTS events (
                id INTEGER PRIMARY KEY,
                application_id INTEGER NOT NULL,
                description TEXT NOT NULL,
                created_at TEXT NOT NULL,
                FOREIGN KEY (application_id)
                    REFERENCES applications(id)
                    ON DELETE CASCADE
            )
        """)

        # Tarkistetaan, löytyykö vastauspäivän sarake.
        cols = [
            r["name"]
            for r in con.execute(
                "PRAGMA table_info(applications)"
            ).fetchall()
        ]

        # Lisätään sarake olemassa olevaan tietokantaan tarvittaessa.
        if "responded_on" not in cols:
            con.execute("""
                ALTER TABLE applications
                ADD COLUMN responded_on TEXT
            """)

    con.close()

# TAPAHTUMAN LISÄÄMINEN

def add_event(con, application_id, description):
    created_at = datetime.now().strftime("%Y-%m-%d %H:%M")

    con.execute("""
        INSERT INTO events
        (application_id, description, created_at)
        VALUES (?, ?, ?)
    """, (application_id, description, created_at))

# YLEISKATSAUS

@app.route("/")
def index():
    con = get_db()

    rows = con.execute("""
        SELECT * FROM applications
        ORDER BY applied_on DESC, id DESC
    """).fetchall()

    con.close()

    return render_template(
        "index.html",
        rows=rows,
        today=date.today().isoformat()
    )

# UUDEN HAKEMUKSEN LISÄÄMINEN

@app.route("/add", methods=["POST"])
def add_application():
    company = request.form.get("company", "").strip()
    role = request.form.get("role", "").strip()
    applied_on = request.form.get("applied_on", "").strip()
    status = request.form.get("status", "Odottaa")
    job_url = request.form.get("job_url", "").strip()
    notes = request.form.get("notes", "").strip()

    if not company or not role or not applied_on:
        abort(400, "Yritys, tehtävä ja hakupäivä ovat pakollisia.")

    if status not in STATUSES:
        abort(400, "Virheellinen hakemuksen tila.")

    con = get_db()

    with con:
        # Jos hakemus lisätään suoraan muuhun kuin Odottaa-tilaan,
        # vastauspäiväksi asetetaan nykyinen päivä.
        responded_on = (
            None if status == "Odottaa"
            else date.today().isoformat()
        )

        cursor = con.execute("""
            INSERT INTO applications
            (company, role, applied_on, status, job_url, notes, responded_on)
            VALUES (?, ?, ?, ?, ?, ?, ?)
        """, (
            company,
            role,
            applied_on,
            status,
            job_url,
            notes,
            responded_on
        ))

        application_id = cursor.lastrowid

        add_event(
            con,
            application_id,
            "Hakemus lisätty työnhakuseurantaan"
        )

    con.close()

    return redirect(url_for("index"))

# HAKEMUKSEN TARKASTELU

@app.route("/application/<int:application_id>")
def application_detail(application_id):
    con = get_db()

    application = con.execute("""
        SELECT * FROM applications WHERE id = ?
    """, (application_id,)).fetchone()

    if application is None:
        con.close()
        abort(404)

    events = con.execute("""
        SELECT * FROM events
        WHERE application_id = ?
        ORDER BY created_at DESC, id DESC
    """, (application_id,)).fetchall()

    con.close()

    return render_template(
        "detail.html",
        application=application,
        events=events,
        statuses=STATUSES
    )

# ANALYTIIKKA

@app.route("/analytics")
def analytics():
    con = get_db()

    rows = con.execute("""
        SELECT * FROM applications
        ORDER BY applied_on DESC
    """).fetchall()

    con.close()

    total = len(rows)

    # Hakemusten tilajakauma
    shares = {}

    for status in STATUSES:
        n = sum(r["status"] == status for r in rows)
        pct = round(100 * n / total) if total else 0
        shares[status] = (n, pct)

    # Vastausaikojen laskeminen
    days = [
        (
            date.fromisoformat(r["responded_on"])
            - date.fromisoformat(r["applied_on"])
        ).days
        for r in rows
        if r["responded_on"]
    ]
    
     # Viimeisen 8 viikon hakemusmäärät
    today = date.today()

    current_monday = today - timedelta(days=today.weekday())

    weeks = [
        current_monday - timedelta(weeks=i)
        for i in reversed(range(6))
    ]

    weekly_counts = {week: 0 for week in weeks}

    for application in rows:
        applied_date = date.fromisoformat(application["applied_on"])
        week_start = applied_date - timedelta(days=applied_date.weekday())

        if week_start in weekly_counts:
            weekly_counts[week_start] += 1

    weekly_data = [
    {
        "week": (
            f"{week.strftime('%d.%m.')}-"
            f"{(week + timedelta(days=6)).strftime('%d.%m.')}"
        ),
        "count": weekly_counts[week]
    }
    for week in weeks
    ]

    return render_template(
        "analytics.html",
        total=total,
        shares=shares,
        answered=len(days),
        avg=round(sum(days) / len(days), 1) if days else None,
        med=median(days) if days else None,
        applications=rows,
        weekly_data=weekly_data
    )

# HAKEMUKSEN MUOKKAAMINEN

@app.route("/application/<int:application_id>/edit", methods=["POST"])
def edit_application(application_id):
    company = request.form.get("company", "").strip()
    role = request.form.get("role", "").strip()
    applied_on = request.form.get("applied_on", "").strip()
    status = request.form.get("status", "")
    job_url = request.form.get("job_url", "").strip()
    notes = request.form.get("notes", "").strip()

    if not company or not role or not applied_on:
        abort(400, "Yritys, tehtävä ja hakupäivä ovat pakollisia.")

    if status not in STATUSES:
        abort(400, "Virheellinen hakemuksen tila.")

    con = get_db()

    with con:
        old_application = con.execute("""
            SELECT status, responded_on
            FROM applications
            WHERE id = ?
        """, (application_id,)).fetchone()

        if old_application is None:
            abort(404)

        old_status = old_application["status"]
        old_responded_on = old_application["responded_on"]

        # Määritetään vastauspäivä uuden tilan perusteella.
        if status == "Odottaa":
            responded_on = None

        elif old_status == "Odottaa":
            responded_on = date.today().isoformat()

        else:
            responded_on = old_responded_on

        con.execute("""
            UPDATE applications
            SET company = ?,
                role = ?,
                applied_on = ?,
                status = ?,
                job_url = ?,
                notes = ?,
                responded_on = ?
            WHERE id = ?
        """, (
            company,
            role,
            applied_on,
            status,
            job_url,
            notes,
            responded_on,
            application_id
        ))

        # Tallennetaan tilanmuutos tapahtumahistoriaan.
        if old_status != status:
            add_event(
                con,
                application_id,
                f"Hakemuksen tila muutettu: {old_status} → {status}"
            )

    con.close()

    return redirect(
        url_for("application_detail", application_id=application_id)
    )

# TAPAHTUMAN LISÄÄMINEN HAKEMUKSELLE

@app.route("/application/<int:application_id>/event", methods=["POST"])
def add_application_event(application_id):
    description = request.form.get("description", "").strip()

    if not description:
        abort(400, "Tapahtuman kuvaus ei voi olla tyhjä.")

    con = get_db()

    with con:
        application = con.execute("""
            SELECT id FROM applications WHERE id = ?
        """, (application_id,)).fetchone()

        if application is None:
            abort(404)

        add_event(con, application_id, description)

    con.close()

    return redirect(
        url_for("application_detail", application_id=application_id)
    )

# HAKEMUKSEN POISTAMINEN

@app.route("/application/<int:application_id>/delete", methods=["POST"])
def delete_application(application_id):
    con = get_db()

    with con:
        application = con.execute("""
            SELECT id FROM applications WHERE id = ?
        """, (application_id,)).fetchone()

        if application is None:
            abort(404)

        # Poistetaan hakemukseen liittyvät tapahtumat.
        con.execute("""
            DELETE FROM events
            WHERE application_id = ?
        """, (application_id,))

        # Poistetaan itse hakemus.
        con.execute("""
            DELETE FROM applications
            WHERE id = ?
        """, (application_id,))

    con.close()

    return redirect(url_for("index"))

# PÄIVÄMÄÄRÄN MUOTOILU TEMPLATEISSA

@app.template_filter("fi_date")
def fi_date(value):
    if not value:
        return ""

    d = date.fromisoformat(value)

    return f"{d.day}.{d.month}.{d.year}"

# SOVELLUKSEN KÄYNNISTYS

if __name__ == "__main__":
    init_db()

    app.run(
        host="127.0.0.1",
        port=5000,
        debug=True
    )
