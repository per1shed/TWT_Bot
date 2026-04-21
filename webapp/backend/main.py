from fastapi import FastAPI, HTTPException, Depends
from fastapi.middleware.cors import CORSMiddleware
from pydantic import BaseModel
from typing import List, Optional
from datetime import datetime
import sys
from pathlib import Path

# Добавляем корневую папку проекта в путь
root_path = Path(__file__).parent.parent.parent
sys.path.append(str(root_path))

from models import SessionLocal, User, Subject, Task, Team, TeamTask
from sqlalchemy.orm import Session

app = FastAPI(title="TWT Bot API", version="1.0.0")

# CORS для разработки
app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

# ==================== DEPENDENCIES ====================

def get_db():
    db = SessionLocal()
    try:
        yield db
    finally:
        db.close()


def get_current_user(telegram_id: int, db: Session = Depends(get_db)):
    user = db.query(User).filter_by(telegram_id=telegram_id).first()
    if not user:
        raise HTTPException(status_code=404, detail="User not found")
    return user


# ==================== MODELS FOR API ====================

class SubjectCreate(BaseModel):
    name: str


class SubjectResponse(BaseModel):
    id: int
    name: str
    user_id: int
    tasks_count: int = 0
    files_count: int = 0


class TaskCreate(BaseModel):
    name: str
    category: str
    task_type: str


class TaskResponse(BaseModel):
    id: int
    name: str
    category: str
    task_type: str
    status: str
    subject_id: int
    created_at: datetime


class TaskUpdate(BaseModel):
    status: str


class TeamResponse(BaseModel):
    id: int
    name: str
    invite_code: str
    members_count: int
    tasks_count: int


# ==================== API ENDPOINTS ====================

@app.get("/api/health")
async def health_check():
    return {"status": "ok", "timestamp": datetime.now().isoformat()}


@app.get("/api/user/me")
async def get_me(telegram_id: int, db: Session = Depends(get_db)):
    user = get_current_user(telegram_id, db)
    return {
        "id": user.id,
        "telegram_id": user.telegram_id,
        "username": user.username,
        "is_blocked": user.is_blocked
    }


@app.get("/api/subjects", response_model=List[SubjectResponse])
async def get_subjects(telegram_id: int, db: Session = Depends(get_db)):
    user = get_current_user(telegram_id, db)
    subjects = db.query(Subject).filter_by(user_id=user.id).all()
    
    result = []
    for subject in subjects:
        tasks_count = db.query(Task).filter_by(subject_id=subject.id).count()
        # files_count пока заглушка
        files_count = 0
        result.append(SubjectResponse(
            id=subject.id,
            name=subject.name,
            user_id=subject.user_id,
            tasks_count=tasks_count,
            files_count=files_count
        ))
    return result


@app.post("/api/subjects")
async def create_subject(telegram_id: int, data: SubjectCreate, db: Session = Depends(get_db)):
    user = get_current_user(telegram_id, db)
    subject = Subject(name=data.name, user_id=user.id)
    db.add(subject)
    db.commit()
    db.refresh(subject)
    return {"id": subject.id, "name": subject.name}


@app.delete("/api/subjects/{subject_id}")
async def delete_subject(subject_id: int, telegram_id: int, db: Session = Depends(get_db)):
    user = get_current_user(telegram_id, db)
    subject = db.query(Subject).filter_by(id=subject_id, user_id=user.id).first()
    if not subject:
        raise HTTPException(status_code=404, detail="Subject not found")
    db.delete(subject)
    db.commit()
    return {"success": True}


@app.get("/api/tasks", response_model=List[TaskResponse])
async def get_tasks(telegram_id: int, subject_id: Optional[int] = None, db: Session = Depends(get_db)):
    user = get_current_user(telegram_id, db)
    query = db.query(Task).filter_by(user_id=user.id)
    if subject_id:
        query = query.filter_by(subject_id=subject_id)
    tasks = query.all()
    
    result = []
    for task in tasks:
        result.append(TaskResponse(
            id=task.id,
            name=task.name,
            category=task.category,
            task_type=task.task_type,
            status=task.status,
            subject_id=task.subject_id,
            created_at=task.created_at
        ))
    return result


@app.post("/api/tasks")
async def create_task(telegram_id: int, subject_id: int, data: TaskCreate, db: Session = Depends(get_db)):
    user = get_current_user(telegram_id, db)
    subject = db.query(Subject).filter_by(id=subject_id, user_id=user.id).first()
    if not subject:
        raise HTTPException(status_code=404, detail="Subject not found")
    
    task = Task(
        name=data.name,
        category=data.category,
        task_type=data.task_type,
        user_id=user.id,
        subject_id=subject_id,
        status="not_done"
    )
    db.add(task)
    db.commit()
    db.refresh(task)
    
    return TaskResponse(
        id=task.id,
        name=task.name,
        category=task.category,
        task_type=task.task_type,
        status=task.status,
        subject_id=task.subject_id,
        created_at=task.created_at
    )


@app.patch("/api/tasks/{task_id}")
async def update_task_status(task_id: int, telegram_id: int, data: TaskUpdate, db: Session = Depends(get_db)):
    user = get_current_user(telegram_id, db)
    task = db.query(Task).filter_by(id=task_id, user_id=user.id).first()
    if not task:
        raise HTTPException(status_code=404, detail="Task not found")
    task.status = data.status
    db.commit()
    return {"success": True, "status": task.status}


@app.delete("/api/tasks/{task_id}")
async def delete_task(task_id: int, telegram_id: int, db: Session = Depends(get_db)):
    user = get_current_user(telegram_id, db)
    task = db.query(Task).filter_by(id=task_id, user_id=user.id).first()
    if not task:
        raise HTTPException(status_code=404, detail="Task not found")
    db.delete(task)
    db.commit()
    return {"success": True}


@app.get("/api/teams", response_model=List[TeamResponse])
async def get_teams(telegram_id: int, db: Session = Depends(get_db)):
    user = get_current_user(telegram_id, db)
    teams = user.teams
    
    result = []
    for team in teams:
        members_count = len(team.members)
        tasks_count = db.query(TeamTask).filter_by(team_id=team.id).count()
        result.append(TeamResponse(
            id=team.id,
            name=team.name,
            invite_code=team.invite_code,
            members_count=members_count,
            tasks_count=tasks_count
        ))
    return result


if __name__ == "__main__":
    import uvicorn
    uvicorn.run(app, host="0.0.0.0", port=8001)