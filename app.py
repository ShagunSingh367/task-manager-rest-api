"""Task Manager REST API — Python standard library only.

Built with http.server + sqlite3, so it runs anywhere Python 3 does:
no pip installs, no frameworks. It demonstrates the core ideas behind
REST APIs (resources, HTTP methods, status codes, JSON, validation)
that frameworks like Flask/Django automate.

Run:  python3 app.py            (listens on http://localhost:8000)
Env:  PORT=8080  TASK_DB=tasks.db  python3 app.py
"""
import json
import os
import re
import sqlite3
from datetime import datetime, timezone
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from urllib.parse import urlparse, parse_qs

STATUSES = ("todo", "in_progress", "done")
PRIORITIES = ("low", "medium", "high")
DB_PATH = os.environ.get("TASK_DB", os.path.join(os.path.dirname(__file__), "tasks.db"))


def get_db(path=None):
    conn = sqlite3.connect(path or DB_PATH)
    conn.row_factory = sqlite3.Row
    conn.execute("""
        CREATE TABLE IF NOT EXISTS tasks (
            id          INTEGER PRIMARY KEY AUTOINCREMENT,
            title       TEXT NOT NULL,
            description TEXT NOT NULL DEFAULT '',
            status      TEXT NOT NULL DEFAULT 'todo',
            priority    TEXT NOT NULL DEFAULT 'medium',
            due_date    TEXT,
            created_at  TEXT NOT NULL,
            updated_at  TEXT NOT NULL
        )""")
    return conn


def row_to_task(row):
    return dict(row)


def validate_task(data, partial=False):
    """Return (cleaned_dict, error_message). error_message is None if valid."""
    if not isinstance(data, dict):
        return None, "Request body must be a JSON object."
    cleaned = {}
    if not partial or "title" in data:
        title = str(data.get("title") or "").strip()
        if not title:
            return None, "Field 'title' is required and cannot be empty."
        if len(title) > 200:
            return None, "Field 'title' must be 200 characters or fewer."
        cleaned["title"] = title
    if "description" in data:
        cleaned["description"] = str(data["description"] or "").strip()
    if "status" in data:
        if data["status"] not in STATUSES:
            return None, f"Field 'status' must be one of {list(STATUSES)}."
        cleaned["status"] = data["status"]
    if "priority" in data:
        if data["priority"] not in PRIORITIES:
            return None, f"Field 'priority' must be one of {list(PRIORITIES)}."
        cleaned["priority"] = data["priority"]
    if "due_date" in data and data["due_date"]:
        try:
            datetime.strptime(data["due_date"], "%Y-%m-%d")
        except (ValueError, TypeError):
            return None, "Field 'due_date' must be a date like YYYY-MM-DD."
        cleaned["due_date"] = data["due_date"]
    elif "due_date" in data:
        cleaned["due_date"] = None
    unknown = set(data) - {"title", "description", "status", "priority", "due_date"}
    if unknown:
        return None, f"Unknown field(s): {', '.join(sorted(unknown))}."
    return cleaned, None


def now_iso():
    return datetime.now(timezone.utc).isoformat(timespec="seconds")


class TaskHandler(BaseHTTPRequestHandler):
    db_path = None  # tests override this with a temp database

    # -- helpers ---------------------------------------------------------
    def send_json(self, status, payload):
        body = json.dumps(payload).encode("utf-8")
        self.send_response(status)
        self.send_header("Content-Type", "application/json")
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)

    def send_error_json(self, status, message):
        self.send_json(status, {"error": message})

    def read_json_body(self):
        length = int(self.headers.get("Content-Length") or 0)
        raw = self.rfile.read(length) if length else b""
        if not raw:
            return {}, None
        try:
            return json.loads(raw.decode("utf-8")), None
        except (ValueError, UnicodeDecodeError):
            return None, "Request body is not valid JSON."

    def log_message(self, *args):  # keep console quiet
        pass

    # -- routing ---------------------------------------------------------
    def do_GET(self):
        parsed = urlparse(self.path)
        if parsed.path == "/health":
            return self.send_json(200, {"status": "ok"})
        if parsed.path == "/tasks":
            return self.list_tasks(parse_qs(parsed.query))
        match = re.fullmatch(r"/tasks/(\d+)", parsed.path)
        if match:
            return self.get_task(int(match.group(1)))
        return self.send_error_json(404, "Route not found.")

    def do_POST(self):
        if urlparse(self.path).path == "/tasks":
            return self.create_task()
        return self.send_error_json(404, "Route not found.")

    def do_PUT(self):
        match = re.fullmatch(r"/tasks/(\d+)", urlparse(self.path).path)
        if match:
            return self.update_task(int(match.group(1)), partial=False)
        return self.send_error_json(404, "Route not found.")

    def do_PATCH(self):
        match = re.fullmatch(r"/tasks/(\d+)", urlparse(self.path).path)
        if match:
            return self.update_task(int(match.group(1)), partial=True)
        return self.send_error_json(404, "Route not found.")

    def do_DELETE(self):
        match = re.fullmatch(r"/tasks/(\d+)", urlparse(self.path).path)
        if match:
            return self.delete_task(int(match.group(1)))
        return self.send_error_json(404, "Route not found.")

    # -- handlers --------------------------------------------------------
    def list_tasks(self, query):
        status = query.get("status", [None])[0]
        priority = query.get("priority", [None])[0]
        if status and status not in STATUSES:
            return self.send_error_json(400, f"Query 'status' must be one of {list(STATUSES)}.")
        if priority and priority not in PRIORITIES:
            return self.send_error_json(400, f"Query 'priority' must be one of {list(PRIORITIES)}.")
        sql, params = "SELECT * FROM tasks WHERE 1=1", []
        if status:
            sql += " AND status = ?"
            params.append(status)
        if priority:
            sql += " AND priority = ?"
            params.append(priority)
        sql += " ORDER BY id DESC"
        with get_db(self.db_path) as conn:
            rows = conn.execute(sql, params).fetchall()
        self.send_json(200, {"tasks": [row_to_task(r) for r in rows], "count": len(rows)})

    def get_task(self, task_id):
        with get_db(self.db_path) as conn:
            row = conn.execute("SELECT * FROM tasks WHERE id = ?", (task_id,)).fetchone()
        if row is None:
            return self.send_error_json(404, f"Task {task_id} not found.")
        self.send_json(200, row_to_task(row))

    def create_task(self):
        data, err = self.read_json_body()
        if err:
            return self.send_error_json(400, err)
        cleaned, err = validate_task(data)
        if err:
            return self.send_error_json(400, err)
        ts = now_iso()
        with get_db(self.db_path) as conn:
            cur = conn.execute(
                "INSERT INTO tasks (title, description, status, priority, due_date,"
                " created_at, updated_at) VALUES (?, ?, ?, ?, ?, ?, ?)",
                (cleaned["title"], cleaned.get("description", ""),
                 cleaned.get("status", "todo"), cleaned.get("priority", "medium"),
                 cleaned.get("due_date"), ts, ts))
            row = conn.execute("SELECT * FROM tasks WHERE id = ?", (cur.lastrowid,)).fetchone()
        self.send_json(201, row_to_task(row))

    def update_task(self, task_id, partial):
        data, err = self.read_json_body()
        if err:
            return self.send_error_json(400, err)
        cleaned, err = validate_task(data, partial=partial)
        if err:
            return self.send_error_json(400, err)
        if not cleaned:
            return self.send_error_json(400, "No fields to update.")
        cleaned["updated_at"] = now_iso()
        assignments = ", ".join(f"{k} = ?" for k in cleaned)
        with get_db(self.db_path) as conn:
            cur = conn.execute(f"UPDATE tasks SET {assignments} WHERE id = ?",
                               (*cleaned.values(), task_id))
            if cur.rowcount == 0:
                return self.send_error_json(404, f"Task {task_id} not found.")
            row = conn.execute("SELECT * FROM tasks WHERE id = ?", (task_id,)).fetchone()
        self.send_json(200, row_to_task(row))

    def delete_task(self, task_id):
        with get_db(self.db_path) as conn:
            cur = conn.execute("DELETE FROM tasks WHERE id = ?", (task_id,))
            if cur.rowcount == 0:
                return self.send_error_json(404, f"Task {task_id} not found.")
        self.send_json(200, {"deleted": task_id})


def run(port=None, db_path=None):
    if db_path:
        TaskHandler.db_path = db_path
    get_db(db_path).close()  # create table up front
    server = ThreadingHTTPServer(("127.0.0.1", port or int(os.environ.get("PORT", "8000"))),
                                 TaskHandler)
    print(f"Task Manager API listening on http://127.0.0.1:{server.server_address[1]}")
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        print("\nStopped.")


if __name__ == "__main__":
    run()
