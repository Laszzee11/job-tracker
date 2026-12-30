
import sqlite3
from pathlib import Path
from datetime import date

from flask import (
    Flask,
    render_template,
    request,
    redirect,
    url_for
)

app = Flask(__name__)

DB_PATH = Path(__file__).with_name("hakemukset.db")


def get_db():
    con = sqlite3.connect(DB_PATH)
    con.row_factory = sqlite3.Row
    return con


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

    con.close()


@app.route("/")
def index():
    con = get_db()

    rows = con.execute(
        "SELECT * FROM applications ORDER BY applied_on DESC, id DESC"
    ).fetchall()

    con.close()

    return render_template("index.html", rows=rows)


@app.route("/add", methods=["POST"])
def add_application():
    company = request.form.get("company", "").strip()
    role = request.form.get("role", "").strip()
    applied_on = request.form.get("applied_on", "").strip()
    status = request.form.get("status", "Odottaa")
    job_url = request.form.get("job_url", "").strip()
    notes = request.form.get("notes", "").strip()

    if not company or not role or not applied_on:
        return "Yritys, tehtävä ja hakupäivä ovat pakollisia.", 400

    allowed_statuses = {
        "Odottaa",
        "Haastattelu",
        "Hylätty",
        "Tarjous"
    }

    if status not in allowed_statuses:
        return "Virheellinen hakemuksen tila.", 400

    con = get_db()

    with con:
        con.execute("""
            INSERT INTO applications
            (company, role, applied_on, status, job_url, notes)
            VALUES (?, ?, ?, ?, ?, ?)
        """, (company, role, applied_on, status, job_url, notes))

    con.close()

    return redirect(url_for("index"))


if __name__ == "__main__":
    init_db()
    app.run(host="127.0.0.1", port=5000, debug=True)
