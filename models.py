from sqlalchemy import create_engine, Column, Integer, String, ForeignKey, DateTime, Table, Boolean
from sqlalchemy.ext.declarative import declarative_base
from sqlalchemy.orm import relationship, sessionmaker
from datetime import datetime
from config import DATABASE_PATH
from contextlib import contextmanager
from typing import Generator
from sqlalchemy.orm import Session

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
    
    subjects = relationship("Subject", back_populates="user", cascade="all, delete-orphan")
    tasks = relationship("Task", back_populates="user", cascade="all, delete-orphan")
    teams = relationship("Team", secondary=user_team_association, back_populates="members")
    created_team_tasks = relationship("TeamTask", back_populates="creator", foreign_keys="TeamTask.created_by")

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

class Subject(Base):
    __tablename__ = 'subjects'
    id = Column(Integer, primary_key=True)
    name = Column(String, nullable=False)
    user_id = Column(Integer, ForeignKey('users.id'), nullable=False)
    
    user = relationship("User", back_populates="subjects")
    tasks = relationship("Task", back_populates="subject", cascade="all, delete-orphan")
    team_tasks = relationship("TeamTask", back_populates="subject", cascade="all, delete-orphan")

class Task(Base):
    __tablename__ = 'tasks'
    id = Column(Integer, primary_key=True)
    name = Column(String, nullable=False)
    category = Column(String, default="Упражнение")
    task_type = Column(String, default="classwork")  # classwork - классная, homework - домашняя
    status = Column(String, default="not_done")
    user_id = Column(Integer, ForeignKey('users.id'), nullable=False)
    subject_id = Column(Integer, ForeignKey('subjects.id'), nullable=False)
    created_at = Column(DateTime, default=datetime.utcnow)
    deadline = Column(DateTime, nullable=True)
    remind_minutes = Column(Integer, nullable=True)
    reminder_sent = Column(Boolean, default=False)
    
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
    subject_id = Column(Integer, ForeignKey('subjects.id'), nullable=False)
    created_at = Column(DateTime, default=datetime.utcnow)
    created_by = Column(Integer, ForeignKey('users.id'), nullable=False)
    # deadline и remind_minutes удалены - в командных работах нет дедлайнов
    
    team = relationship("Team", back_populates="team_tasks")
    subject = relationship("Subject", back_populates="team_tasks")
    creator = relationship("User", foreign_keys=[created_by], back_populates="created_team_tasks")

# Создаем базу данных
engine = create_engine(DATABASE_URL, connect_args={"check_same_thread": False})
Base.metadata.create_all(engine)
SessionLocal = sessionmaker(bind=engine)

print("✅ База данных готова")

def get_db() -> Generator[Session, None, None]:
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
# Таблица для хранения файлов
class File(Base):
    __tablename__ = 'files'
    id = Column(Integer, primary_key=True)
    file_id = Column(String, nullable=False)  # Telegram file_id
    file_name = Column(String, nullable=False)  # Оригинальное имя файла
    file_size = Column(Integer, nullable=True)  # Размер в байтах
    mime_type = Column(String, nullable=True)  # Тип файла
    uploaded_by = Column(Integer, ForeignKey('users.id'), nullable=False)
    uploaded_at = Column(DateTime, default=datetime.utcnow)
    
    # К какой сущности привязан файл
    subject_id = Column(Integer, ForeignKey('subjects.id'), nullable=True)
    team_id = Column(Integer, ForeignKey('teams.id'), nullable=True)
    
    # Связи
    uploader = relationship("User", foreign_keys=[uploaded_by])
    subject = relationship("Subject", back_populates="files")
    team = relationship("Team", back_populates="files")

# Добавляем связь в Subject
Subject.files = relationship("File", back_populates="subject", cascade="all, delete-orphan")

# Добавляем связь в Team
Team.files = relationship("File", back_populates="team", cascade="all, delete-orphan")

from contextlib import contextmanager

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
