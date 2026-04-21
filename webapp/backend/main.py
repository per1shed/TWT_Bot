from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware
import sqlite3
import os

app = FastAPI(title="TWT Bot API")

# CORS настройки
app.add_middleware(
    CORSMiddleware,
    allow_origins=["http://localhost:3000"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

DB_PATH = os.path.join(os.path.dirname(os.path.dirname(os.path.dirname(__file__))), "TWT_Bot.db")

def get_db():
    conn = sqlite3.connect(DB_PATH)
    conn.row_factory = sqlite3.Row
    return conn

@app.get("/")
async def root():
    return {"message": "TWT Bot API", "version": "1.0.0"}

@app.get("/api/health")
async def health():
    return {"status": "ok"}

@app.get("/api/users")
async def get_users():
    """Получить всех пользователей"""
    conn = get_db()
    cursor = conn.cursor()
    cursor.execute("SELECT id, telegram_id, username, is_blocked FROM users")
    users = cursor.fetchall()
    conn.close()
    
    return [
        {
            "id": u["id"],
            "telegram_id": u["telegram_id"],
            "username": u["username"],
            "is_blocked": bool(u["is_blocked"]) if u["is_blocked"] else False
        }
        for u in users
    ]

@app.get("/api/users/{telegram_id}")
async def get_user(telegram_id: int):
    """Получить пользователя по Telegram ID"""
    conn = get_db()
    cursor = conn.cursor()
    cursor.execute("SELECT id, telegram_id, username, is_blocked FROM users WHERE telegram_id = ?", (telegram_id,))
    user = cursor.fetchone()
    conn.close()
    
    if not user:
        return {"error": "User not found"}
    
    return {
        "id": user["id"],
        "telegram_id": user["telegram_id"],
        "username": user["username"],
        "is_blocked": bool(user["is_blocked"]) if user["is_blocked"] else False
    }

@app.get("/api/users/{telegram_id}/subjects")
async def get_user_subjects(telegram_id: int):
    """Получить предметы пользователя"""
    conn = get_db()
    cursor = conn.cursor()
    
    # Найдем user_id
    cursor.execute("SELECT id FROM users WHERE telegram_id = ?", (telegram_id,))
    user = cursor.fetchone()
    
    if not user:
        conn.close()
        return {"error": "User not found", "subjects": []}
    
    # Получаем предметы
    cursor.execute("SELECT id, name FROM subjects WHERE user_id = ?", (user["id"],))
    subjects = cursor.fetchall()
    conn.close()
    
    return {
        "subjects": [
            {"id": s["id"], "name": s["name"]}
            for s in subjects
        ]
    }

@app.get("/api/users/{telegram_id}/tasks")
async def get_user_tasks(telegram_id: int, task_type: str = None, status: str = None):
    """Получить задачи пользователя с фильтрацией"""
    conn = get_db()
    cursor = conn.cursor()
    
    # Найдем user_id
    cursor.execute("SELECT id FROM users WHERE telegram_id = ?", (telegram_id,))
    user = cursor.fetchone()
    
    if not user:
        conn.close()
        return {"error": "User not found", "tasks": []}
    
    # Базовый запрос
    query = """
        SELECT t.id, t.name, t.category, t.task_type, t.status, t.created_at, s.name as subject_name
        FROM tasks t
        JOIN subjects s ON t.subject_id = s.id
        WHERE s.user_id = ?
    """
    params = [user["id"]]
    
    if task_type:
        query += " AND t.task_type = ?"
        params.append(task_type)
    
    if status:
        query += " AND t.status = ?"
        params.append(status)
    
    cursor.execute(query, params)
    tasks = cursor.fetchall()
    conn.close()
    
    return {
        "tasks": [
            {
                "id": t["id"],
                "name": t["name"],
                "category": t["category"],
                "task_type": t["task_type"],
                "status": t["status"],
                "created_at": t["created_at"],
                "subject_name": t["subject_name"]
            }
            for t in tasks
        ]
    }

@app.post("/api/tasks/{task_id}/status")
async def update_task_status(task_id: int, status: str):
    """Обновить статус задачи"""
    conn = get_db()
    cursor = conn.cursor()
    
    # Проверяем существование задачи
    cursor.execute("SELECT id FROM tasks WHERE id = ?", (task_id,))
    task = cursor.fetchone()
    
    if not task:
        conn.close()
        return {"error": "Task not found"}
    
    # Обновляем статус
    cursor.execute("UPDATE tasks SET status = ? WHERE id = ?", (status, task_id))
    conn.commit()
    conn.close()
    
    return {"id": task_id, "status": status, "message": "Status updated"}

if __name__ == "__main__":
    import uvicorn
    uvicorn.run(app, host="0.0.0.0", port=8001)
