# Task Manager REST API

A small but complete **REST API** for managing tasks, built with the
**Python standard library only** (`http.server` + `sqlite3`) — no pip
installs, no frameworks. I built it this way to understand what frameworks
actually do under the hood: routing, HTTP methods, status codes, JSON
parsing, validation and SQL.

## Features

- Full **CRUD** for tasks stored in a SQLite database
- **Validation:** required title, allowed `status`/`priority` values,
  `YYYY-MM-DD` due dates, unknown fields rejected
- **Filters:** `?status=` and `?priority=` on the list endpoint
- Consistent **JSON responses and JSON errors** with correct HTTP status
  codes (`201` created, `400` bad input, `404` not found)
- Parameterised SQL queries (no string-built SQL with user input)
- Unit tests that run the real server against a temporary database

## How to run

```bash
python3 app.py                 # http://127.0.0.1:8000
PORT=8080 python3 app.py       # custom port
```

Tasks are saved in `tasks.db` (created automatically, git-ignored).

## Endpoints

| Method | Path | Description |
|---|---|---|
| GET | `/health` | Health check → `{"status": "ok"}` |
| GET | `/tasks` | List tasks (newest first) |
| GET | `/tasks?status=todo&priority=high` | Filtered list |
| GET | `/tasks/{id}` | Get one task |
| POST | `/tasks` | Create a task |
| PUT | `/tasks/{id}` | Replace a task (title required) |
| PATCH | `/tasks/{id}` | Update selected fields |
| DELETE | `/tasks/{id}` | Delete a task |

Task fields: `title` (required), `description`, `status`
(`todo` / `in_progress` / `done`), `priority` (`low` / `medium` / `high`),
`due_date` (`YYYY-MM-DD`, optional). Responses also include `id`,
`created_at` and `updated_at`.

## Examples

```bash
# Create a task
curl -X POST http://127.0.0.1:8000/tasks \
  -H "Content-Type: application/json" \
  -d '{"title": "Prepare for interview", "priority": "high", "due_date": "2027-01-10"}'

# List high-priority tasks still to do
curl "http://127.0.0.1:8000/tasks?status=todo&priority=high"

# Mark task 1 as done
curl -X PATCH http://127.0.0.1:8000/tasks/1 \
  -H "Content-Type: application/json" \
  -d '{"status": "done"}'

# Delete task 1
curl -X DELETE http://127.0.0.1:8000/tasks/1
```

Error responses look like: `{"error": "Field 'title' is required and cannot be empty."}`

## Tests

```bash
python3 -m unittest discover -s tests -v
```

Tests cover health, create/get, validation errors, filtering, PUT vs PATCH,
delete, and 404 handling.

## Interview talking points

- **PUT vs PATCH:** PUT replaces the resource (title required), PATCH updates
  only the fields sent.
- **Why parameterised queries:** user input is never pasted into SQL, which
  prevents SQL injection.
- **Status codes:** 201 for creation, 400 for invalid input, 404 for missing
  resources — clients can react without parsing message text.
- **Next steps:** rebuild the same API with a framework (I'm learning
  Django/Flask), add user authentication, pagination, and deploy it so a
  frontend can use it.
