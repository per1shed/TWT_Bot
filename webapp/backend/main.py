from fastapi import FastAPI, HTTPException, UploadFile, File as FastAPIFile, Form, Body
from fastapi.middleware.cors import CORSMiddleware
from starlette.middleware.base import BaseHTTPMiddleware
from starlette.requests import Request
from fastapi.responses import StreamingResponse
from datetime import datetime
import sqlite3
import os
import random
import string
import httpx
import io
from urllib.parse import quote
from dotenv import load_dotenv

load_dotenv()

app = FastAPI(title="TWT Bot API", version="1.0.0")


class WebappActivityMiddleware(BaseHTTPMiddleware):
    """Фиксирует обращение к API веб-приложения для пользователя (та же БД, что у бота)."""

    async def dispatch(self, request: Request, call_next):
        response = await call_next(request)
        if response.status_code < 200 or response.status_code >= 300:
            return response
        path = request.url.path
        if not path.startswith("/api/users/"):
            return response
        parts = [p for p in path.split("/") if p]
        if len(parts) < 3 or parts[0] != "api" or parts[1] != "users":
            return response
        tid_s = parts[2]
        if not tid_s.isdigit():
            return response
        try:
            db = sqlite3.connect(DB_PATH)
            try:
                cur = db.cursor()
                cur.execute(
                    "UPDATE users SET webapp_last_seen_at = ? WHERE telegram_id = ?",
                    (datetime.utcnow(), int(tid_s)),
                )
                db.commit()
            finally:
                db.close()
        except Exception:
            pass
        return response


app.add_middleware(WebappActivityMiddleware)

app.add_middleware(
    CORSMiddleware,
    allow_origins=["http://localhost:3000", "http://localhost:3001", "http://localhost:3002"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

DB_PATH = os.path.join(os.path.dirname(os.path.dirname(os.path.dirname(__file__))), "TWT_Bot.db")


def get_db():
    conn = sqlite3.connect(DB_PATH)
    conn.row_factory = sqlite3.Row
    return conn

def generate_invite_code():
    return ''.join(random.choices(string.ascii_uppercase + string.digits, k=10))


def normalize_name(value: str | None) -> str | None:
    if value is None:
        return None
    cleaned = value.strip()
    return cleaned or None

BOT_TOKEN = os.getenv("BOT_TOKEN")
TELEGRAM_API_URL = f"https://api.telegram.org/bot{BOT_TOKEN}"

UPLOAD_OK_TEXT = "✅ Файл успешно загружен"


def _main_menu_keyboard_inline() -> dict:
    return {"inline_keyboard": [[{"text": "🏠 Главное меню", "callback_data": "back_to_main"}]]}


async def _telegram_send_file_then_success_note(
    client: httpx.AsyncClient,
    telegram_id: int,
    filename: str,
    content: bytes,
) -> str:
    """Сначала документ без подписи, затем текст с кнопкой «Главное меню». Возвращает file_id."""
    doc_res = await client.post(
        f"{TELEGRAM_API_URL}/sendDocument",
        files={"document": (filename, content)},
        data={"chat_id": str(telegram_id)},
    )
    dj = doc_res.json()
    if not dj.get("ok"):
        raise HTTPException(500, f"Telegram sendDocument: {dj}")
    file_id = dj["result"]["document"]["file_id"]
    sm = await client.post(
        f"{TELEGRAM_API_URL}/sendMessage",
        json={
            "chat_id": telegram_id,
            "text": UPLOAD_OK_TEXT,
            "reply_markup": _main_menu_keyboard_inline(),
        },
    )
    sm.json()
    return file_id


VALID_STATUSES = ["not_done", "not_submitted", "submitted"]

# ---------- HEALTH ----------
@app.get("/api/health")
async def health():
    return {"status": "ok"}

# ---------- USERS ----------
@app.get("/api/users/{telegram_id}")
async def get_user(telegram_id: int):
    db = get_db()
    cur = db.cursor()
    cur.execute("SELECT id, telegram_id, username, is_blocked FROM users WHERE telegram_id = ?", (telegram_id,))
    user = cur.fetchone()
    db.close()
    if not user:
        raise HTTPException(404, "User not found")
    return {"id": user["id"], "telegram_id": user["telegram_id"], "username": user["username"], "is_blocked": bool(user["is_blocked"])}

# ---------- SUBJECTS ----------
@app.get("/api/users/{telegram_id}/subjects")
async def get_subjects(telegram_id: int):
    db = get_db()
    cur = db.cursor()
    cur.execute("SELECT id FROM users WHERE telegram_id = ?", (telegram_id,))
    user = cur.fetchone()
    if not user:
        db.close()
        return {"subjects": []}
    cur.execute("""
        SELECT
            s.id,
            s.name,
            COUNT(t.id) as tasks_count
        FROM subjects s
        LEFT JOIN tasks t ON t.subject_id = s.id
        WHERE s.user_id = ?
        GROUP BY s.id, s.name
        ORDER BY s.id DESC
    """, (user["id"],))
    subjects = cur.fetchall()
    db.close()
    return {
        "subjects": [
            {"id": s["id"], "name": s["name"], "tasks_count": s["tasks_count"]}
            for s in subjects
        ]
    }

@app.post("/api/users/{telegram_id}/subjects")
async def create_subject(telegram_id: int, name: str):
    name = normalize_name(name)
    if not name:
        raise HTTPException(400, "Subject name is required")

    db = get_db()
    cur = db.cursor()
    cur.execute("SELECT id FROM users WHERE telegram_id = ?", (telegram_id,))
    user = cur.fetchone()
    if not user:
        db.close()
        raise HTTPException(404, "User not found")
    cur.execute("INSERT INTO subjects (name, user_id) VALUES (?, ?)", (name, user["id"]))
    db.commit()
    subject_id = cur.lastrowid
    db.close()
    return {"id": subject_id, "name": name}

@app.delete("/api/subjects/{subject_id}")
async def delete_subject(subject_id: int, telegram_id: int):
    db = get_db()
    cur = db.cursor()
    cur.execute("SELECT id, user_id FROM subjects WHERE id = ?", (subject_id,))
    subject = cur.fetchone()
    if not subject:
        db.close()
        raise HTTPException(404, "Subject not found")
    cur.execute("SELECT id FROM users WHERE telegram_id = ?", (telegram_id,))
    user = cur.fetchone()
    if not user or subject["user_id"] != user["id"]:
        db.close()
        raise HTTPException(403, "No permission")
    cur.execute("DELETE FROM files WHERE subject_id = ?", (subject_id,))
    cur.execute("DELETE FROM tasks WHERE subject_id = ?", (subject_id,))
    cur.execute("DELETE FROM subjects WHERE id = ?", (subject_id,))
    db.commit()
    db.close()
    return {"message": "Subject deleted"}

# ---------- USER TASKS ----------
@app.get("/api/users/{telegram_id}/tasks")
async def get_user_tasks(telegram_id: int):
    db = get_db()
    cur = db.cursor()
    cur.execute("SELECT id FROM users WHERE telegram_id = ?", (telegram_id,))
    user = cur.fetchone()
    if not user:
        db.close()
        return {"tasks": []}
    cur.execute("""
        SELECT t.id, t.name, t.category, t.status, s.name as subject_name
        FROM tasks t
        JOIN subjects s ON t.subject_id = s.id
        WHERE s.user_id = ?
    """, (user["id"],))
    tasks = cur.fetchall()
    db.close()
    return {"tasks": [{"id": t["id"], "name": t["name"], "category": t["category"], "status": t["status"], "subject_name": t["subject_name"]} for t in tasks]}

@app.post("/api/users/{telegram_id}/tasks")
async def create_user_task(telegram_id: int, data: dict = Body(...)):
    db = get_db()
    cur = db.cursor()
    cur.execute("SELECT id FROM users WHERE telegram_id = ?", (telegram_id,))
    user = cur.fetchone()
    if not user:
        db.close()
        raise HTTPException(404, "User not found")
    name = normalize_name(data.get("name"))
    category = normalize_name(data.get("category"))
    subject_id = data.get("subject_id")
    if not name or not category or not subject_id:
        db.close()
        raise HTTPException(400, "Missing fields")
    cur.execute(
        "INSERT INTO tasks (name, category, task_type, status, user_id, subject_id, created_at) VALUES (?, ?, ?, ?, ?, ?, ?)",
        (name, category, 'homework', 'not_done', user["id"], subject_id, datetime.now().isoformat()),
    )
    db.commit()
    task_id = cur.lastrowid
    db.close()
    return {"id": task_id, "name": name, "status": "not_done"}

@app.post("/api/tasks/{task_id}/status")
async def update_user_task_status(task_id: int, status: str):
    if status not in VALID_STATUSES:
        raise HTTPException(400, f"Invalid status")
    db = get_db()
    cur = db.cursor()
    cur.execute("UPDATE tasks SET status = ? WHERE id = ?", (status, task_id))
    db.commit()
    db.close()
    return {"id": task_id, "status": status}

# ---------- TEAMS ----------
@app.get("/api/users/{telegram_id}/teams")
async def get_user_teams(telegram_id: int):
    db = get_db()
    cur = db.cursor()
    cur.execute("SELECT id FROM users WHERE telegram_id = ?", (telegram_id,))
    user = cur.fetchone()
    if not user:
        db.close()
        return {"teams": []}
    cur.execute("""
        SELECT t.id, t.name, t.invite_code as code, t.created_at
        FROM teams t
        JOIN user_team_association uta ON t.id = uta.team_id
        WHERE uta.user_id = ?
    """, (user["id"],))
    teams = cur.fetchall()
    result = []
    for team in teams:
        count_cur = db.cursor()
        count_cur.execute("SELECT COUNT(*) as cnt FROM user_team_association WHERE team_id = ?", (team["id"],))
        count = count_cur.fetchone()["cnt"]
        result.append({"id": team["id"], "name": team["name"], "code": team["code"], "member_count": count, "created_at": team["created_at"]})
    db.close()
    return {"teams": result}

@app.post("/api/teams")
async def create_team(name: str, telegram_id: int):
    name = normalize_name(name)
    if not name:
        raise HTTPException(400, "Team name is required")

    db = get_db()
    cur = db.cursor()
    cur.execute("SELECT id FROM users WHERE telegram_id = ?", (telegram_id,))
    user = cur.fetchone()
    if not user:
        db.close()
        raise HTTPException(404, "User not found")
    code = generate_invite_code()
    cur.execute("INSERT INTO teams (name, invite_code, created_at, created_by) VALUES (?, ?, ?, ?)",
                (name, code, datetime.now().isoformat(), user["id"]))
    team_id = cur.lastrowid
    cur.execute("INSERT INTO user_team_association (user_id, team_id) VALUES (?, ?)", (user["id"], team_id))
    db.commit()
    db.close()
    return {"id": team_id, "name": name, "code": code}

@app.post("/api/teams/join")
async def join_team(code: str, telegram_id: int):
    db = get_db()
    cur = db.cursor()
    cur.execute("SELECT id FROM users WHERE telegram_id = ?", (telegram_id,))
    user = cur.fetchone()
    if not user:
        db.close()
        raise HTTPException(404, "User not found")
    cur.execute("SELECT id, name FROM teams WHERE invite_code = ?", (code,))
    team = cur.fetchone()
    if not team:
        db.close()
        raise HTTPException(404, "Team not found")
    cur.execute("INSERT OR IGNORE INTO user_team_association (user_id, team_id) VALUES (?, ?)", (user["id"], team["id"]))
    db.commit()
    db.close()
    return {"message": "Joined", "team_name": team["name"]}

@app.post("/api/teams/{team_id}/leave")
async def leave_team(team_id: int, data: dict = Body(...)):
    tg_id = data.get("telegram_id")
    if not tg_id:
        raise HTTPException(400, "telegram_id required")
    db = get_db()
    cur = db.cursor()
    cur.execute("SELECT id FROM users WHERE telegram_id = ?", (tg_id,))
    user = cur.fetchone()
    if not user:
        db.close()
        raise HTTPException(404, "User not found")
    cur.execute("DELETE FROM user_team_association WHERE user_id = ? AND team_id = ?", (user["id"], team_id))
    cur.execute("SELECT COUNT(*) as cnt FROM user_team_association WHERE team_id = ?", (team_id,))
    cnt = cur.fetchone()["cnt"]
    if cnt == 0:
        cur.execute("DELETE FROM files WHERE team_id = ?", (team_id,))
        cur.execute("DELETE FROM team_tasks WHERE team_id = ?", (team_id,))
        cur.execute("DELETE FROM team_activities WHERE team_id = ?", (team_id,))
        cur.execute("DELETE FROM teams WHERE id = ?", (team_id,))
    db.commit()
    db.close()
    return {"message": "Left", "team_deleted": cnt == 0, "members_left": cnt}

@app.get("/api/teams/{team_id}/members")
async def get_team_members(team_id: int):
    db = get_db()
    cur = db.cursor()
    cur.execute("""
        SELECT u.id, u.telegram_id, u.username
        FROM users u
        JOIN user_team_association uta ON u.id = uta.user_id
        WHERE uta.team_id = ?
    """, (team_id,))
    members = cur.fetchall()
    db.close()
    return {"members": [{"id": m["id"], "telegram_id": m["telegram_id"], "username": m["username"]} for m in members]}

@app.get("/api/teams/{team_id}/files")
async def get_team_files(team_id: int):
    db = get_db()
    cur = db.cursor()
    cur.execute("""
        SELECT f.id, f.file_name, f.file_size, f.uploaded_at, u.username as uploaded_by
        FROM files f
        JOIN users u ON f.uploaded_by = u.id
        WHERE f.team_id = ?
        ORDER BY f.uploaded_at DESC
    """, (team_id,))
    files = cur.fetchall()
    db.close()
    return {"files": [{"id": f["id"], "file_name": f["file_name"], "file_size": f["file_size"], "uploaded_at": f["uploaded_at"], "uploaded_by": f"@{f['uploaded_by']}" if f['uploaded_by'] else "Unknown"} for f in files]}

@app.post("/api/teams/{team_id}/upload")
async def upload_file_to_team(team_id: int, file: UploadFile = FastAPIFile(...), telegram_id: int = Form(...)):
    db = get_db()
    cur = db.cursor()
    cur.execute("SELECT id FROM users WHERE telegram_id = ?", (telegram_id,))
    user = cur.fetchone()
    if not user:
        db.close()
        raise HTTPException(404, "User not found")
    cur.execute("SELECT * FROM user_team_association WHERE user_id = ? AND team_id = ?", (user["id"], team_id))
    if not cur.fetchone():
        db.close()
        raise HTTPException(403, "Not a member")
    content = await file.read()
    try:
        async with httpx.AsyncClient() as client:
            file_id = await _telegram_send_file_then_success_note(
                client, telegram_id, file.filename, content
            )
    except HTTPException:
        db.close()
        raise
    cur.execute("INSERT INTO files (file_id, file_name, file_size, uploaded_by, team_id, uploaded_at) VALUES (?, ?, ?, ?, ?, ?)",
                (file_id, file.filename, len(content), user["id"], team_id, datetime.now().isoformat()))
    db.commit()
    file_db_id = cur.lastrowid
    db.close()
    return {"id": file_db_id, "file_name": file.filename, "file_size": len(content)}

@app.delete("/api/files/{file_id}")
async def delete_file(file_id: int, telegram_id: int):
    db = get_db()
    cur = db.cursor()
    cur.execute("SELECT uploaded_by FROM files WHERE id = ?", (file_id,))
    file = cur.fetchone()
    if not file:
        db.close()
        raise HTTPException(404, "File not found")
    cur.execute("SELECT id FROM users WHERE telegram_id = ?", (telegram_id,))
    user = cur.fetchone()
    if not user or file["uploaded_by"] != user["id"]:
        db.close()
        raise HTTPException(403, "No permission")
    cur.execute("DELETE FROM files WHERE id = ?", (file_id,))
    db.commit()
    db.close()
    return {"message": "File deleted"}

@app.get("/api/teams/{team_id}/tasks")
async def get_team_tasks(team_id: int):
    db = get_db()
    cur = db.cursor()
    cur.execute("""
        SELECT tt.id, tt.name, tt.category, tt.status, tt.created_at
        FROM team_tasks tt
        WHERE tt.team_id = ?
        ORDER BY tt.created_at DESC
    """, (team_id,))
    tasks = cur.fetchall()
    db.close()
    return {"tasks": [{"id": t["id"], "name": t["name"], "category": t["category"], "status": t["status"], "created_at": t["created_at"]} for t in tasks]}

@app.post("/api/teams/{team_id}/tasks")
async def create_team_task(team_id: int, data: dict = Body(...)):
    db = get_db()
    cur = db.cursor()
    name = normalize_name(data.get("name"))
    category = normalize_name(data.get("category"))
    telegram_id = data.get("telegram_id")
    if not name or not category or not telegram_id:
        db.close()
        raise HTTPException(400, "Missing fields")
    cur.execute("SELECT id FROM users WHERE telegram_id = ?", (telegram_id,))
    user = cur.fetchone()
    if not user:
        db.close()
        raise HTTPException(404, "User not found")

    # Командные работы не привязаны к предмету (как в Telegram-боте: subject_id=None)
    cur.execute(
        "INSERT INTO team_tasks (name, category, status, team_id, subject_id, created_by, created_at) VALUES (?, ?, ?, ?, ?, ?, ?)",
        (name, category, 'not_done', team_id, None, user["id"], datetime.now().isoformat())
    )
    db.commit()
    task_id = cur.lastrowid
    db.close()
    return {"id": task_id, "name": name, "status": "not_done"}

@app.post("/api/team-tasks/{task_id}/status")
async def update_team_task_status(task_id: int, status: str):
    if status not in VALID_STATUSES:
        raise HTTPException(400, "Invalid status")
    db = get_db()
    cur = db.cursor()
    cur.execute("UPDATE team_tasks SET status = ? WHERE id = ?", (status, task_id))
    db.commit()
    db.close()
    return {"id": task_id, "status": status}

@app.get("/api/teams/{team_id}/activities")
async def get_team_activities(team_id: int):
    return {"activities": []}

# ---------- SUBJECT FILES ----------
@app.get("/api/subjects/{subject_id}/files")
async def get_subject_files(subject_id: int):
    db = get_db()
    cur = db.cursor()
    cur.execute("""
        SELECT f.id, f.file_name, f.file_size, f.uploaded_at, u.username as uploaded_by
        FROM files f
        JOIN users u ON f.uploaded_by = u.id
        WHERE f.subject_id = ?
        ORDER BY f.uploaded_at DESC
    """, (subject_id,))
    files = cur.fetchall()
    db.close()
    return {"files": [{"id": f["id"], "file_name": f["file_name"], "file_size": f["file_size"], "uploaded_at": f["uploaded_at"], "uploaded_by": f"@{f['uploaded_by']}" if f['uploaded_by'] else "Unknown"} for f in files]}

@app.post("/api/subjects/{subject_id}/upload")
async def upload_file_to_subject(subject_id: int, file: UploadFile = FastAPIFile(...), telegram_id: int = Form(...)):
    db = get_db()
    cur = db.cursor()
    cur.execute("SELECT id FROM users WHERE telegram_id = ?", (telegram_id,))
    user = cur.fetchone()
    if not user:
        db.close()
        raise HTTPException(404, "User not found")
    cur.execute("SELECT id, user_id FROM subjects WHERE id = ?", (subject_id,))
    subject = cur.fetchone()
    if not subject or subject["user_id"] != user["id"]:
        db.close()
        raise HTTPException(403, "No permission")
    content = await file.read()
    try:
        async with httpx.AsyncClient() as client:
            file_id = await _telegram_send_file_then_success_note(
                client, telegram_id, file.filename, content
            )
    except HTTPException:
        db.close()
        raise
    cur.execute("INSERT INTO files (file_id, file_name, file_size, uploaded_by, subject_id, uploaded_at) VALUES (?, ?, ?, ?, ?, ?)",
                (file_id, file.filename, len(content), user["id"], subject_id, datetime.now().isoformat()))
    db.commit()
    file_db_id = cur.lastrowid
    db.close()
    return {"id": file_db_id, "file_name": file.filename, "file_size": len(content)}

@app.get("/api/files/{file_id}/download")
async def download_file(file_id: int, telegram_id: int):
    db = get_db()
    cur = db.cursor()
    cur.execute("SELECT file_id, file_name FROM files WHERE id = ?", (file_id,))
    file = cur.fetchone()
    db.close()
    if not file:
        raise HTTPException(404, "File not found")
    try:
        async with httpx.AsyncClient(timeout=20.0) as client:
            res = await client.post(f"{TELEGRAM_API_URL}/getFile", json={"file_id": file["file_id"]})
            result = res.json()
    except httpx.TimeoutException:
        raise HTTPException(504, "Telegram API timeout while getting file metadata")
    except httpx.RequestError:
        raise HTTPException(502, "Telegram API request failed while getting file metadata")
    if not result.get("ok"):
        raise HTTPException(500, "Telegram error")
    file_url = f"https://api.telegram.org/file/bot{BOT_TOKEN}/{result['result']['file_path']}"
    try:
        async with httpx.AsyncClient(timeout=20.0) as client:
            resp = await client.get(file_url)
            content = resp.content
    except httpx.TimeoutException:
        raise HTTPException(504, "Telegram API timeout while downloading file")
    except httpx.RequestError:
        raise HTTPException(502, "Telegram API request failed while downloading file")
    encoded_name = quote(file["file_name"])
    return StreamingResponse(io.BytesIO(content), media_type="application/octet-stream",
                             headers={"Content-Disposition": f"attachment; filename*=UTF-8''{encoded_name}"})

# ---------- SUPPORT ----------
@app.post("/api/support/message")
async def send_support_message(data: dict = Body(...)):
    msg = data.get("message")
    tg_id = data.get("telegram_id")
    username = data.get("username", "Unknown")
    support_chat = os.getenv("SUPPORT_GROUP_ID")
    if not support_chat:
        raise HTTPException(500, "Support chat not configured")
    text = f"📨 Новое сообщение от @{username} (ID: {tg_id})\n\n{msg}"
    async with httpx.AsyncClient() as client:
        await client.post(f"{TELEGRAM_API_URL}/sendMessage", json={"chat_id": int(support_chat), "text": text})
    return {"message": "Sent"}

# ---------- RESET ----------
@app.post("/api/users/{telegram_id}/reset")
async def reset_user_data(telegram_id: int):
    db = get_db()
    cur = db.cursor()
    cur.execute("SELECT id FROM users WHERE telegram_id = ?", (telegram_id,))
    user = cur.fetchone()
    if not user:
        db.close()
        raise HTTPException(404, "User not found")
    cur.execute("DELETE FROM files WHERE uploaded_by = ?", (user["id"],))
    cur.execute("DELETE FROM tasks WHERE user_id = ?", (user["id"],))
    cur.execute("DELETE FROM subjects WHERE user_id = ?", (user["id"],))
    cur.execute("DELETE FROM user_team_association WHERE user_id = ?", (user["id"],))
    db.commit()
    db.close()
    return {"message": "Data reset"}


# ---------- ПОДСЧЁТ ФАЙЛОВ ПОЛЬЗОВАТЕЛЯ ----------
@app.get("/api/users/{telegram_id}/files/count")
async def count_user_files(telegram_id: int):
    db = get_db()
    cur = db.cursor()
    cur.execute("SELECT id FROM users WHERE telegram_id = ?", (telegram_id,))
    user = cur.fetchone()
    if not user:
        db.close()
        return {"count": 0}
    cur.execute("SELECT COUNT(*) as cnt FROM files WHERE uploaded_by = ?", (user["id"],))
    count = cur.fetchone()["cnt"]
    db.close()
    return {"count": count}


if __name__ == "__main__":
    import uvicorn

    uvicorn.run(app, host="0.0.0.0", port=8001)
