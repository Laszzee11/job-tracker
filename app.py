import sqlite3
from pathlib import Path

from flask import Flask, render_template

app = Flask(__name__)
DB_PATH = Path(__file__).with_name("hakemukset.db")


def get_db():
    con = sqlite3.connect(DB_PATH)
    con.row_factory = sqlite3.Row  # sarakkeisiin voi viitata nimellä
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
                status TEXT NOT NULL DEFAULT 'Odottaa'
            )
        """)
    con.close()


@app.route("/")
def index():
    con = get_db()
    rows = con.execute(
        "SELECT * FROM applications ORDER BY applied_on DESC"
    ).fetchall()
    con.close()
    return render_template("index.html", rows=rows)


if __name__ == "__main__":
    init_db()
    app.run(host="127.0.0.1", port=5000, debug=True)