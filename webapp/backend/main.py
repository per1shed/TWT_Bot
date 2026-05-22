"""REST API веб-приложения — та же PostgreSQL/SQLAlchemy, что и у бота."""

from __future__ import annotations

import io
import os
import random
import string
import sys
from datetime import datetime
from typing import Generator
from urllib.parse import quote

import httpx
from dotenv import load_dotenv
from fastapi import Body, Depends, FastAPI, File as FastAPIFile, Form, HTTPException, UploadFile
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import StreamingResponse
from sqlalchemy import func
from sqlalchemy.orm import Session
from starlette.middleware.base import BaseHTTPMiddleware
from starlette.requests import Request

# Корень репозитория (локально и в Docker: /app)
PROJECT_ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
if PROJECT_ROOT not in sys.path:
    sys.path.insert(0, PROJECT_ROOT)

load_dotenv()

from models import (  # noqa: E402
    File,
    SessionLocal,
    Subject,
    Task,
    Team,
    TeamTask,
    User,
    user_team_association,
)

_local_cors = "http://localhost:3000,http://localhost:3001,http://localhost:3002"
_cors_raw = (os.getenv("CORS_ORIGINS") or _local_cors).strip()
CORS_ORIGINS = [o.strip() for o in _cors_raw.split(",") if o.strip()]

app = FastAPI(title="TWT Bot API", version="1.0.0")

BOT_TOKEN = os.getenv("BOT_TOKEN")
TELEGRAM_API_URL = f"https://api.telegram.org/bot{BOT_TOKEN}"
UPLOAD_OK_TEXT = "✅ Файл успешно загружен"
VALID_STATUSES = ["not_done", "not_submitted", "submitted"]


def get_session() -> Generator[Session, None, None]:
    session = SessionLocal()
    try:
        yield session
    finally:
        session.close()


def _user_by_telegram(session: Session, telegram_id: int) -> User | None:
    return session.query(User).filter(User.telegram_id == telegram_id).first()


def generate_invite_code() -> str:
    return "".join(random.choices(string.ascii_uppercase + string.digits, k=10))


def normalize_name(value: str | None) -> str | None:
    if value is None:
        return None
    cleaned = value.strip()
    return cleaned or None


def _main_menu_keyboard_inline() -> dict:
    return {"inline_keyboard": [[{"text": "🏠 Главное меню", "callback_data": "back_to_main"}]]}


async def _telegram_send_file_then_success_note(
    client: httpx.AsyncClient,
    telegram_id: int,
    filename: str,
    content: bytes,
) -> str:
    doc_res = await client.post(
        f"{TELEGRAM_API_URL}/sendDocument",
        files={"document": (filename, content)},
        data={"chat_id": str(telegram_id)},
    )
    dj = doc_res.json()
    if not dj.get("ok"):
        raise HTTPException(500, f"Telegram sendDocument: {dj}")
    file_id = dj["result"]["document"]["file_id"]
    await client.post(
        f"{TELEGRAM_API_URL}/sendMessage",
        json={
            "chat_id": telegram_id,
            "text": UPLOAD_OK_TEXT,
            "reply_markup": _main_menu_keyboard_inline(),
        },
    )
    return file_id


class WebappActivityMiddleware(BaseHTTPMiddleware):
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
        session = SessionLocal()
        try:
            user = session.query(User).filter(User.telegram_id == int(tid_s)).first()
            if user:
                user.webapp_last_seen_at = datetime.utcnow()
                session.commit()
        except Exception:
            session.rollback()
        finally:
            session.close()
        return response


app.add_middleware(WebappActivityMiddleware)
app.add_middleware(
    CORSMiddleware,
    allow_origins=CORS_ORIGINS,
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)


@app.get("/api/health")
async def health():
    return {"status": "ok"}


@app.get("/api/users/{telegram_id}")
async def get_user(telegram_id: int, session: Session = Depends(get_session)):
    user = _user_by_telegram(session, telegram_id)
    if not user:
        raise HTTPException(404, "User not found")
    return {
        "id": user.id,
        "telegram_id": user.telegram_id,
        "username": user.username,
        "is_blocked": bool(user.is_blocked),
    }


@app.get("/api/users/{telegram_id}/subjects")
async def get_subjects(telegram_id: int, session: Session = Depends(get_session)):
    user = _user_by_telegram(session, telegram_id)
    if not user:
        return {"subjects": []}
    rows = (
        session.query(
            Subject.id,
            Subject.name,
            func.count(Task.id).label("tasks_count"),
        )
        .outerjoin(Task, Task.subject_id == Subject.id)
        .filter(Subject.user_id == user.id)
        .group_by(Subject.id, Subject.name)
        .order_by(Subject.id.desc())
        .all()
    )
    return {
        "subjects": [
            {"id": r.id, "name": r.name, "tasks_count": r.tasks_count}
            for r in rows
        ]
    }


@app.post("/api/users/{telegram_id}/subjects")
async def create_subject(telegram_id: int, name: str, session: Session = Depends(get_session)):
    name = normalize_name(name)
    if not name:
        raise HTTPException(400, "Subject name is required")
    user = _user_by_telegram(session, telegram_id)
    if not user:
        raise HTTPException(404, "User not found")
    subject = Subject(name=name, user_id=user.id)
    session.add(subject)
    session.commit()
    session.refresh(subject)
    return {"id": subject.id, "name": subject.name}


@app.delete("/api/subjects/{subject_id}")
async def delete_subject(
    subject_id: int, telegram_id: int, session: Session = Depends(get_session)
):
    subject = session.query(Subject).filter(Subject.id == subject_id).first()
    if not subject:
        raise HTTPException(404, "Subject not found")
    user = _user_by_telegram(session, telegram_id)
    if not user or subject.user_id != user.id:
        raise HTTPException(403, "No permission")
    session.query(File).filter(File.subject_id == subject_id).delete(synchronize_session=False)
    session.query(Task).filter(Task.subject_id == subject_id).delete(synchronize_session=False)
    session.delete(subject)
    session.commit()
    return {"message": "Subject deleted"}


@app.get("/api/users/{telegram_id}/tasks")
async def get_user_tasks(telegram_id: int, session: Session = Depends(get_session)):
    user = _user_by_telegram(session, telegram_id)
    if not user:
        return {"tasks": []}
    rows = (
        session.query(
            Task.id,
            Task.name,
            Task.category,
            Task.status,
            Subject.name.label("subject_name"),
        )
        .join(Subject, Task.subject_id == Subject.id)
        .filter(Subject.user_id == user.id)
        .all()
    )
    return {
        "tasks": [
            {
                "id": r.id,
                "name": r.name,
                "category": r.category,
                "status": r.status,
                "subject_name": r.subject_name,
            }
            for r in rows
        ]
    }


@app.post("/api/users/{telegram_id}/tasks")
async def create_user_task(
    telegram_id: int, data: dict = Body(...), session: Session = Depends(get_session)
):
    user = _user_by_telegram(session, telegram_id)
    if not user:
        raise HTTPException(404, "User not found")
    name = normalize_name(data.get("name"))
    category = normalize_name(data.get("category"))
    subject_id = data.get("subject_id")
    if not name or not category or not subject_id:
        raise HTTPException(400, "Missing fields")
    task = Task(
        name=name,
        category=category,
        task_type="homework",
        status="not_done",
        user_id=user.id,
        subject_id=subject_id,
    )
    session.add(task)
    session.commit()
    session.refresh(task)
    return {"id": task.id, "name": name, "status": "not_done"}


@app.post("/api/tasks/{task_id}/status")
async def update_user_task_status(task_id: int, status: str, session: Session = Depends(get_session)):
    if status not in VALID_STATUSES:
        raise HTTPException(400, "Invalid status")
    task = session.query(Task).filter(Task.id == task_id).first()
    if not task:
        raise HTTPException(404, "Task not found")
    task.status = status
    session.commit()
    return {"id": task_id, "status": status}


@app.get("/api/users/{telegram_id}/teams")
async def get_user_teams(telegram_id: int, session: Session = Depends(get_session)):
    user = _user_by_telegram(session, telegram_id)
    if not user:
        return {"teams": []}
    teams = user.teams
    result = []
    for team in teams:
        member_count = (
            session.query(func.count())
            .select_from(user_team_association)
            .filter(user_team_association.c.team_id == team.id)
            .scalar()
        )
        result.append(
            {
                "id": team.id,
                "name": team.name,
                "code": team.invite_code,
                "member_count": member_count,
                "created_at": team.created_at.isoformat() if team.created_at else None,
            }
        )
    return {"teams": result}


@app.post("/api/teams")
async def create_team(name: str, telegram_id: int, session: Session = Depends(get_session)):
    name = normalize_name(name)
    if not name:
        raise HTTPException(400, "Team name is required")
    user = _user_by_telegram(session, telegram_id)
    if not user:
        raise HTTPException(404, "User not found")
    code = generate_invite_code()
    team = Team(name=name, invite_code=code, created_by=user.id)
    session.add(team)
    session.flush()
    session.execute(
        user_team_association.insert().values(user_id=user.id, team_id=team.id)
    )
    session.commit()
    session.refresh(team)
    return {"id": team.id, "name": name, "code": code}


@app.post("/api/teams/join")
async def join_team(code: str, telegram_id: int, session: Session = Depends(get_session)):
    user = _user_by_telegram(session, telegram_id)
    if not user:
        raise HTTPException(404, "User not found")
    team = session.query(Team).filter(Team.invite_code == code).first()
    if not team:
        raise HTTPException(404, "Team not found")
    if team not in user.teams:
        user.teams.append(team)
        session.commit()
    return {"message": "Joined", "team_name": team.name}


@app.post("/api/teams/{team_id}/leave")
async def leave_team(team_id: int, data: dict = Body(...), session: Session = Depends(get_session)):
    tg_id = data.get("telegram_id")
    if not tg_id:
        raise HTTPException(400, "telegram_id required")
    user = _user_by_telegram(session, tg_id)
    if not user:
        raise HTTPException(404, "User not found")
    team = session.query(Team).filter(Team.id == team_id).first()
    if not team:
        raise HTTPException(404, "Team not found")
    if team in user.teams:
        user.teams.remove(team)
        session.flush()
    members_left = (
        session.query(func.count())
        .select_from(user_team_association)
        .filter(user_team_association.c.team_id == team_id)
        .scalar()
    )
    team_deleted = False
    if members_left == 0:
        session.query(File).filter(File.team_id == team_id).delete(synchronize_session=False)
        session.query(TeamTask).filter(TeamTask.team_id == team_id).delete(synchronize_session=False)
        session.delete(team)
        team_deleted = True
    session.commit()
    return {
        "message": "Left",
        "team_deleted": team_deleted,
        "members_left": members_left,
    }


@app.get("/api/teams/{team_id}/members")
async def get_team_members(team_id: int, session: Session = Depends(get_session)):
    team = session.query(Team).filter(Team.id == team_id).first()
    if not team:
        raise HTTPException(404, "Team not found")
    return {
        "members": [
            {
                "id": m.id,
                "telegram_id": m.telegram_id,
                "username": m.username,
            }
            for m in team.members
        ]
    }


@app.get("/api/teams/{team_id}/files")
async def get_team_files(team_id: int, session: Session = Depends(get_session)):
    rows = (
        session.query(File, User.username)
        .join(User, File.uploaded_by == User.id)
        .filter(File.team_id == team_id)
        .order_by(File.uploaded_at.desc())
        .all()
    )
    return {
        "files": [
            {
                "id": f.id,
                "file_name": f.file_name,
                "file_size": f.file_size,
                "uploaded_at": f.uploaded_at.isoformat() if f.uploaded_at else None,
                "uploaded_by": f"@{username}" if username else "Unknown",
            }
            for f, username in rows
        ]
    }


@app.post("/api/teams/{team_id}/upload")
async def upload_file_to_team(
    team_id: int,
    file: UploadFile = FastAPIFile(...),
    telegram_id: int = Form(...),
    session: Session = Depends(get_session),
):
    user = _user_by_telegram(session, telegram_id)
    if not user:
        raise HTTPException(404, "User not found")
    team = session.query(Team).filter(Team.id == team_id).first()
    if not team or user not in team.members:
        raise HTTPException(403, "Not a member")
    content = await file.read()
    try:
        async with httpx.AsyncClient() as client:
            tg_file_id = await _telegram_send_file_then_success_note(
                client, telegram_id, file.filename or "file", content
            )
    except HTTPException:
        raise
    db_file = File(
        file_id=tg_file_id,
        file_name=file.filename or "file",
        file_size=len(content),
        uploaded_by=user.id,
        team_id=team_id,
    )
    session.add(db_file)
    session.commit()
    session.refresh(db_file)
    return {"id": db_file.id, "file_name": db_file.file_name, "file_size": db_file.file_size}


@app.delete("/api/files/{file_id}")
async def delete_file(file_id: int, telegram_id: int, session: Session = Depends(get_session)):
    db_file = session.query(File).filter(File.id == file_id).first()
    if not db_file:
        raise HTTPException(404, "File not found")
    user = _user_by_telegram(session, telegram_id)
    if not user or db_file.uploaded_by != user.id:
        raise HTTPException(403, "No permission")
    session.delete(db_file)
    session.commit()
    return {"message": "File deleted"}


@app.get("/api/teams/{team_id}/tasks")
async def get_team_tasks(team_id: int, session: Session = Depends(get_session)):
    tasks = (
        session.query(TeamTask)
        .filter(TeamTask.team_id == team_id)
        .order_by(TeamTask.created_at.desc())
        .all()
    )
    return {
        "tasks": [
            {
                "id": t.id,
                "name": t.name,
                "category": t.category,
                "status": t.status,
                "created_at": t.created_at.isoformat() if t.created_at else None,
            }
            for t in tasks
        ]
    }


@app.post("/api/teams/{team_id}/tasks")
async def create_team_task(
    team_id: int, data: dict = Body(...), session: Session = Depends(get_session)
):
    name = normalize_name(data.get("name"))
    category = normalize_name(data.get("category"))
    telegram_id = data.get("telegram_id")
    if not name or not category or not telegram_id:
        raise HTTPException(400, "Missing fields")
    user = _user_by_telegram(session, telegram_id)
    if not user:
        raise HTTPException(404, "User not found")
    task = TeamTask(
        name=name,
        category=category,
        status="not_done",
        team_id=team_id,
        subject_id=None,
        created_by=user.id,
    )
    session.add(task)
    session.commit()
    session.refresh(task)
    return {"id": task.id, "name": name, "status": "not_done"}


@app.post("/api/team-tasks/{task_id}/status")
async def update_team_task_status(
    task_id: int, status: str, session: Session = Depends(get_session)
):
    if status not in VALID_STATUSES:
        raise HTTPException(400, "Invalid status")
    task = session.query(TeamTask).filter(TeamTask.id == task_id).first()
    if not task:
        raise HTTPException(404, "Task not found")
    task.status = status
    session.commit()
    return {"id": task_id, "status": status}


@app.get("/api/teams/{team_id}/activities")
async def get_team_activities(team_id: int):
    return {"activities": []}


@app.get("/api/subjects/{subject_id}/files")
async def get_subject_files(subject_id: int, session: Session = Depends(get_session)):
    rows = (
        session.query(File, User.username)
        .join(User, File.uploaded_by == User.id)
        .filter(File.subject_id == subject_id)
        .order_by(File.uploaded_at.desc())
        .all()
    )
    return {
        "files": [
            {
                "id": f.id,
                "file_name": f.file_name,
                "file_size": f.file_size,
                "uploaded_at": f.uploaded_at.isoformat() if f.uploaded_at else None,
                "uploaded_by": f"@{username}" if username else "Unknown",
            }
            for f, username in rows
        ]
    }


@app.post("/api/subjects/{subject_id}/upload")
async def upload_file_to_subject(
    subject_id: int,
    file: UploadFile = FastAPIFile(...),
    telegram_id: int = Form(...),
    session: Session = Depends(get_session),
):
    user = _user_by_telegram(session, telegram_id)
    if not user:
        raise HTTPException(404, "User not found")
    subject = session.query(Subject).filter(Subject.id == subject_id).first()
    if not subject or subject.user_id != user.id:
        raise HTTPException(403, "No permission")
    content = await file.read()
    try:
        async with httpx.AsyncClient() as client:
            tg_file_id = await _telegram_send_file_then_success_note(
                client, telegram_id, file.filename or "file", content
            )
    except HTTPException:
        raise
    db_file = File(
        file_id=tg_file_id,
        file_name=file.filename or "file",
        file_size=len(content),
        uploaded_by=user.id,
        subject_id=subject_id,
    )
    session.add(db_file)
    session.commit()
    session.refresh(db_file)
    return {"id": db_file.id, "file_name": db_file.file_name, "file_size": db_file.file_size}


@app.get("/api/files/{file_id}/download")
async def download_file(file_id: int, telegram_id: int, session: Session = Depends(get_session)):
    db_file = session.query(File).filter(File.id == file_id).first()
    if not db_file:
        raise HTTPException(404, "File not found")
    try:
        async with httpx.AsyncClient(timeout=20.0) as client:
            res = await client.post(
                f"{TELEGRAM_API_URL}/getFile", json={"file_id": db_file.file_id}
            )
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
    encoded_name = quote(db_file.file_name)
    return StreamingResponse(
        io.BytesIO(content),
        media_type="application/octet-stream",
        headers={"Content-Disposition": f"attachment; filename*=UTF-8''{encoded_name}"},
    )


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
        await client.post(
            f"{TELEGRAM_API_URL}/sendMessage",
            json={"chat_id": int(support_chat), "text": text},
        )
    return {"message": "Sent"}


@app.post("/api/users/{telegram_id}/reset")
async def reset_user_data(telegram_id: int, session: Session = Depends(get_session)):
    user = _user_by_telegram(session, telegram_id)
    if not user:
        raise HTTPException(404, "User not found")
    session.query(File).filter(File.uploaded_by == user.id).delete(synchronize_session=False)
    session.query(Task).filter(Task.user_id == user.id).delete(synchronize_session=False)
    session.query(Subject).filter(Subject.user_id == user.id).delete(synchronize_session=False)
    user.teams.clear()
    session.commit()
    return {"message": "Data reset"}


@app.get("/api/users/{telegram_id}/files/count")
async def count_user_files(telegram_id: int, session: Session = Depends(get_session)):
    user = _user_by_telegram(session, telegram_id)
    if not user:
        return {"count": 0}
    count = session.query(File).filter(File.uploaded_by == user.id).count()
    return {"count": count}


if __name__ == "__main__":
    import uvicorn

    uvicorn.run("webapp.backend.main:app", host="0.0.0.0", port=8001, reload=False)
