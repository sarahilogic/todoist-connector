import os
import sys
import json
from datetime import datetime, timezone

import requests

API_BASE = "https://api.todoist.com/api/v1"


class TodoistError(Exception):
    pass


def get_token() -> str:
    token = os.getenv("TODOIST_API_TOKEN")
    if not token:
        # Fallback: read from local file in workspace
        token_path = os.path.join(os.path.dirname(__file__), "todoist_token.txt")
        if os.path.exists(token_path):
            with open(token_path, "r", encoding="utf-8") as f:
                token = f.read().strip()
    if not token:
        raise TodoistError(
            "TODOIST_API_TOKEN environment variable is not set and todoist_token.txt not found."
        )
    return token


def api_get(path: str, params: dict | None = None):
    token = get_token()
    resp = requests.get(
        f"{API_BASE}{path}",
        headers={"Authorization": f"Bearer {token}"},
        params=params or {},
        timeout=15,
    )
    if not resp.ok:
        raise TodoistError(f"GET {path} failed: {resp.status_code} {resp.text}")
    return resp.json()


def api_post(path: str, data: dict):
    token = get_token()
    resp = requests.post(
        f"{API_BASE}{path}",
        headers={
            "Authorization": f"Bearer {token}",
            "Content-Type": "application/json",
        },
        data=json.dumps(data),
        timeout=15,
    )
    if resp.status_code not in (200, 201):
        raise TodoistError(f"POST {path} failed: {resp.status_code} {resp.text}")
    return resp.json()


def list_today_tasks():
    """List tasks due today (or overdue).

    Uses the new /api/v1/tasks endpoint. If the response shape is unexpected,
    this will just return the raw data so we can inspect it.
    """
    tasks = api_get("/tasks")

    # If the API returns something other than a list of dicts, just return it
    # so callers can see what Todoist is actually sending back.
    if not isinstance(tasks, list) or not tasks or not isinstance(tasks[0], dict):
        return tasks

    today = datetime.now(timezone.utc).date()
    today_tasks: list[dict] = []

    for t in tasks:
        due = t.get("due")
        if not due:
            continue

        # v1 may use a string or an object; handle both
        if isinstance(due, str):
            date_str = due.split("T")[0]
        elif isinstance(due, dict):
            date_str = due.get("date") or (
                due.get("datetime").split("T")[0] if due.get("datetime") else None
            )
        else:
            continue

        if not date_str:
            continue

        try:
            d = datetime.strptime(date_str, "%Y-%m-%d").date()
        except ValueError:
            continue

        if d <= today:
            today_tasks.append(t)

    return today_tasks


def create_task(content: str, project_id: str | None = None, due_string: str | None = None):
    payload: dict[str, object] = {"content": content}
    if project_id:
        payload["project_id"] = project_id
    if due_string:
        payload["due_string"] = due_string
    return api_post("/tasks", payload)


def main(argv: list[str]):
    if len(argv) < 2:
        print("Usage: todoist_connector.py [list_today|add] ...", file=sys.stderr)
        raise SystemExit(1)

    cmd = argv[1]
    try:
        if cmd == "list_today":
            tasks = list_today_tasks()
            print(json.dumps(tasks, indent=2))
        elif cmd == "add":
            if len(argv) < 3:
                print("Usage: todoist_connector.py add ""TASK CONTENT"" [DUE_STRING]", file=sys.stderr)
                raise SystemExit(1)
            content = argv[2]
            due_string = argv[3] if len(argv) >= 4 else None
            task = create_task(content=content, due_string=due_string)
            print(json.dumps(task, indent=2))
        else:
            print(f"Unknown command: {cmd}", file=sys.stderr)
            raise SystemExit(1)
    except TodoistError as e:
        print(f"Error: {e}", file=sys.stderr)
        raise SystemExit(1)


if __name__ == "__main__":  # pragma: no cover
    main(sys.argv)
