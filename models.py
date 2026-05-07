from sqlalchemy import create_engine, Column, Integer, String, ForeignKey, DateTime, Table, Boolean, text
from sqlalchemy.ext.declarative import declarative_base
from sqlalchemy.orm import relationship, sessionmaker
from datetime import datetime
from config import DATABASE_PATH
from contextlib import contextmanager

DATABASE_URL = f"sqlite:///{DATABASE_PATH}"
Base = declarative_base()

# Таблица связи многие-ко-многим
user_team_association = Table(
    'user_team_association',
    Base.metadata,
    Column('user_id', Integer, ForeignKey('users.id')),
    Column('team_id', Integer, ForeignKey('teams.id'))
)


class User(Base):
    __tablename__ = 'users'
    id = Column(Integer, primary_key=True)
    telegram_id = Column(Integer, unique=True, nullable=False)
    username = Column(String, nullable=True)
    is_blocked = Column(Boolean, default=False)
    
    subjects = relationship("Subject", back_populates="user", cascade="all, delete-orphan")
    tasks = relationship("Task", back_populates="user", cascade="all, delete-orphan")
    teams = relationship("Team", secondary=user_team_association, back_populates="members")
    created_team_tasks = relationship("TeamTask", back_populates="creator", foreign_keys="TeamTask.created_by")
    files = relationship("File", back_populates="uploader", cascade="all, delete-orphan")


class Team(Base):
    __tablename__ = 'teams'
    id = Column(Integer, primary_key=True)
    name = Column(String, nullable=False)
    invite_code = Column(String, unique=True, nullable=False, index=True)
    created_at = Column(DateTime, default=datetime.utcnow)
    created_by = Column(Integer, ForeignKey('users.id'), nullable=False)
    
    members = relationship("User", secondary=user_team_association, back_populates="teams")
    team_tasks = relationship("TeamTask", back_populates="team", cascade="all, delete-orphan")
    creator = relationship("User", foreign_keys=[created_by])
    files = relationship("File", back_populates="team", cascade="all, delete-orphan")


class Subject(Base):
    __tablename__ = 'subjects'
    id = Column(Integer, primary_key=True)
    name = Column(String, nullable=False)
    user_id = Column(Integer, ForeignKey('users.id'), nullable=False)
    
    user = relationship("User", back_populates="subjects")
    tasks = relationship("Task", back_populates="subject", cascade="all, delete-orphan")
    team_tasks = relationship("TeamTask", back_populates="subject", cascade="all, delete-orphan")
    files = relationship("File", back_populates="subject", cascade="all, delete-orphan")


class Task(Base):
    __tablename__ = 'tasks'
    id = Column(Integer, primary_key=True)
    name = Column(String, nullable=False)
    category = Column(String, default="Упражнение")
    task_type = Column(String, default="classwork")
    status = Column(String, default="not_done")
    user_id = Column(Integer, ForeignKey('users.id'), nullable=False)
    subject_id = Column(Integer, ForeignKey('subjects.id'), nullable=True)
    created_at = Column(DateTime, default=datetime.utcnow)
    
    user = relationship("User", back_populates="tasks")
    subject = relationship("Subject", back_populates="tasks")


class TeamTask(Base):
    __tablename__ = 'team_tasks'
    id = Column(Integer, primary_key=True)
    name = Column(String, nullable=False)
    category = Column(String, default="Командная работа")
    task_type = Column(String, default="classwork")
    status = Column(String, default="not_done")
    team_id = Column(Integer, ForeignKey('teams.id'), nullable=False)
    subject_id = Column(Integer, ForeignKey('subjects.id'), nullable=True)
    created_at = Column(DateTime, default=datetime.utcnow)
    created_by = Column(Integer, ForeignKey('users.id'), nullable=False)
    
    team = relationship("Team", back_populates="team_tasks")
    subject = relationship("Subject", back_populates="team_tasks")
    creator = relationship("User", foreign_keys=[created_by], back_populates="created_team_tasks")


class File(Base):
    __tablename__ = 'files'
    id = Column(Integer, primary_key=True)
    file_id = Column(String, nullable=False)
    file_name = Column(String, nullable=False)
    file_size = Column(Integer, nullable=True)
    mime_type = Column(String, nullable=True)
    uploaded_by = Column(Integer, ForeignKey('users.id'), nullable=False)
    uploaded_at = Column(DateTime, default=datetime.utcnow)
    
    subject_id = Column(Integer, ForeignKey('subjects.id'), nullable=True)
    team_id = Column(Integer, ForeignKey('teams.id'), nullable=True)
    
    uploader = relationship("User", back_populates="files")
    subject = relationship("Subject", back_populates="files")
    team = relationship("Team", back_populates="files")


# Создаём базу данных
engine = create_engine(DATABASE_URL, connect_args={"check_same_thread": False})

# Включаем WAL-режим для лучшей производительности
with engine.connect() as conn:
    conn.execute(text("PRAGMA journal_mode=WAL;"))
    conn.execute(text("PRAGMA cache_size=-20000;"))  # 20MB кэш
    conn.execute(text("PRAGMA synchronous=NORMAL;"))
    conn.execute(text("PRAGMA temp_store=MEMORY;"))
    conn.commit()

Base.metadata.create_all(engine)

# Лёгкая авто-миграция для старых БД без users.is_blocked
with engine.connect() as conn:
    cols = conn.execute(text("PRAGMA table_info(users)")).fetchall()
    col_names = {row[1] for row in cols}
    if "is_blocked" not in col_names:
        conn.execute(text("ALTER TABLE users ADD COLUMN is_blocked BOOLEAN DEFAULT 0"))
        conn.commit()

    # Миграция старых 4 статусов в новую модель из 3 статусов:
    # done_not_submitted + need_redo -> not_submitted
    conn.execute(text(
        "UPDATE tasks SET status = 'not_submitted' WHERE status IN ('done_not_submitted', 'need_redo')"
    ))
    conn.execute(text(
        "UPDATE team_tasks SET status = 'not_submitted' WHERE status IN ('done_not_submitted', 'need_redo')"
    ))
    conn.commit()

SessionLocal = sessionmaker(bind=engine)

print("✅ База данных готова (WAL режим включён)")


@contextmanager
def get_db():
    """Контекстный менеджер для работы с БД"""
    session = SessionLocal()
    try:
        yield session
        session.commit()
    except Exception:
        session.rollback()
        raise
    finally:
        session.close()
