from sqlalchemy import (
    create_engine,
    Column,
    Integer,
    BigInteger,
    String,
    ForeignKey,
    DateTime,
    Table,
    Boolean,
    Text,
    UniqueConstraint,
    text,
    func,
)
from sqlalchemy.ext.declarative import declarative_base
from sqlalchemy.orm import relationship, sessionmaker
from datetime import datetime
from config import DATABASE_PATH, DATABASE_URL as CONFIG_DATABASE_URL
from contextlib import contextmanager

DATABASE_URL = (CONFIG_DATABASE_URL or "").strip() or f"sqlite:///{DATABASE_PATH}"
_IS_SQLITE = DATABASE_URL.startswith("sqlite")
Base = declarative_base()

# Таблица связи многие-ко-многим
user_team_association = Table(
    "user_team_association",
    Base.metadata,
    Column("user_id", Integer, ForeignKey("users.id"), primary_key=True),
    Column("team_id", Integer, ForeignKey("teams.id"), primary_key=True),
)


class User(Base):
    __tablename__ = 'users'
    id = Column(Integer, primary_key=True)
    telegram_id = Column(BigInteger, unique=True, nullable=False)
    username = Column(String, nullable=True)
    is_blocked = Column(Boolean, default=False)
    # Регистрация в боте (для статистики; при миграции заполняется по первым работам/файлам)
    created_at = Column(DateTime, nullable=True)
    # Последнее сообщение с корневым главным меню (для снятия дубля после рассылки)
    main_menu_message_id = Column(BigInteger, nullable=True)
    # Последний успешный запрос к веб-API (путь /api/users/<telegram_id>/…)
    webapp_last_seen_at = Column(DateTime, nullable=True)
    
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


class BroadcastCampaign(Base):
    """Журнал рассылок администратора (текст/медиа/опрос)."""
    __tablename__ = "broadcast_campaigns"

    id = Column(Integer, primary_key=True)
    created_at = Column(DateTime, default=datetime.utcnow)
    admin_telegram_id = Column(BigInteger, nullable=False)
    kind = Column(String(16), nullable=False)  # regular | poll
    target = Column(String(16), nullable=False)  # all | single
    target_user_telegram_id = Column(BigInteger, nullable=True)
    content_summary = Column(String(1000), nullable=True)
    poll_question = Column(String(512), nullable=True)
    poll_options_json = Column(Text, nullable=True)
    poll_type = Column(String(16), nullable=True)  # quiz | regular
    sent_ok = Column(Integer, default=0)
    sent_fail = Column(Integer, default=0)


class BroadcastPollInstance(Base):
    """Экземпляр опроса у одного получателя (связь poll_id из Telegram ↔ кампания)."""
    __tablename__ = "broadcast_poll_instances"

    id = Column(Integer, primary_key=True)
    campaign_id = Column(Integer, ForeignKey("broadcast_campaigns.id"), nullable=False, index=True)
    poll_id = Column(String(128), unique=True, nullable=False, index=True)
    user_telegram_id = Column(BigInteger, nullable=False)
    message_id = Column(BigInteger, nullable=True)

    campaign = relationship("BroadcastCampaign", backref="poll_instances")


class PollVote(Base):
    """Голос в рассылочном опросе (Telegram присылает только для неанонимных опросов)."""
    __tablename__ = "poll_votes"

    __table_args__ = (
        UniqueConstraint("campaign_id", "voter_telegram_id", name="uq_poll_vote_campaign_voter"),
    )

    id = Column(Integer, primary_key=True)
    campaign_id = Column(Integer, ForeignKey("broadcast_campaigns.id"), nullable=False, index=True)
    poll_id = Column(String(128), nullable=False, index=True)
    voter_telegram_id = Column(BigInteger, nullable=False)
    option_ids_json = Column(String(64), nullable=False)
    updated_at = Column(DateTime, default=datetime.utcnow, onupdate=datetime.utcnow)

    campaign = relationship("BroadcastCampaign", backref="poll_votes")


class BroadcastPinSettings(Base):
    """Текущие настройки закрепа (одна строка id=1), чтобы переживали /start и state.clear()."""
    __tablename__ = "broadcast_pin_settings"

    id = Column(Integer, primary_key=True)
    enabled = Column(Boolean, nullable=False, default=False)
    pin_text = Column(Text, nullable=True)
    ttl_sec = Column(Integer, nullable=False, default=0)
    updated_at = Column(DateTime, nullable=True)


class BroadcastPinLog(Base):
    """История рассылок закрепа пользователям."""
    __tablename__ = "broadcast_pin_log"

    id = Column(Integer, primary_key=True)
    created_at = Column(DateTime, default=datetime.utcnow)
    pin_text_preview = Column(String(600), nullable=True)
    ttl_sec = Column(Integer, nullable=False, default=0)
    recipients_ok = Column(Integer, nullable=False, default=0)
    recipients_fail = Column(Integer, nullable=False, default=0)


# Создаём базу данных
_engine_kwargs: dict = {}
if _IS_SQLITE:
    _engine_kwargs["connect_args"] = {"check_same_thread": False}
else:
    _engine_kwargs["pool_pre_ping"] = True

engine = create_engine(DATABASE_URL, **_engine_kwargs)

if _IS_SQLITE:
    with engine.connect() as conn:
        conn.execute(text("PRAGMA journal_mode=WAL;"))
        conn.execute(text("PRAGMA cache_size=-20000;"))  # 20MB кэш
        conn.execute(text("PRAGMA synchronous=NORMAL;"))
        conn.execute(text("PRAGMA temp_store=MEMORY;"))
        conn.commit()

Base.metadata.create_all(engine)

if _IS_SQLITE:
    with engine.connect() as conn:
        cols = conn.execute(text("PRAGMA table_info(users)")).fetchall()
        col_names = {row[1] for row in cols}
        if "is_blocked" not in col_names:
            conn.execute(text("ALTER TABLE users ADD COLUMN is_blocked BOOLEAN DEFAULT 0"))
            conn.commit()

        if "main_menu_message_id" not in col_names:
            conn.execute(text("ALTER TABLE users ADD COLUMN main_menu_message_id INTEGER"))
            conn.commit()

        if "webapp_last_seen_at" not in col_names:
            conn.execute(text("ALTER TABLE users ADD COLUMN webapp_last_seen_at DATETIME"))
            conn.commit()

        if "created_at" not in col_names:
            conn.execute(text("ALTER TABLE users ADD COLUMN created_at DATETIME"))
            conn.commit()

        conn.execute(
            text(
                "UPDATE tasks SET status = 'not_submitted' "
                "WHERE status IN ('done_not_submitted', 'need_redo')"
            )
        )
        conn.execute(
            text(
                "UPDATE team_tasks SET status = 'not_submitted' "
                "WHERE status IN ('done_not_submitted', 'need_redo')"
            )
        )
        conn.commit()

SessionLocal = sessionmaker(bind=engine)

# Бэкапол users.created_at по первой активности (работы / файлы)
def _backfill_user_created_at():
    s = SessionLocal()
    try:
        need = s.query(User).filter(User.created_at.is_(None)).all()
        if not need:
            return
        task_first = dict(
            s.query(Task.user_id, func.min(Task.created_at)).group_by(Task.user_id).all()
        )
        file_first = dict(
            s.query(File.uploaded_by, func.min(File.uploaded_at)).group_by(File.uploaded_by).all()
        )
        from datetime import datetime as dt

        for u in need:
            candidates = []
            if u.id in task_first and task_first[u.id]:
                candidates.append(task_first[u.id])
            if u.id in file_first and file_first[u.id]:
                candidates.append(file_first[u.id])
            u.created_at = min(candidates) if candidates else dt.utcnow()
        s.commit()
    except Exception:
        s.rollback()
        raise
    finally:
        s.close()


_backfill_user_created_at()

def _pg_bigint_telegram_columns():
    """PostgreSQL INTEGER не вмещает Telegram user/chat id > 2^31-1."""
    alters = [
        "ALTER TABLE users ALTER COLUMN telegram_id TYPE BIGINT",
        "ALTER TABLE users ALTER COLUMN main_menu_message_id TYPE BIGINT",
        "ALTER TABLE broadcast_campaigns ALTER COLUMN admin_telegram_id TYPE BIGINT",
        "ALTER TABLE broadcast_campaigns ALTER COLUMN target_user_telegram_id TYPE BIGINT",
        "ALTER TABLE broadcast_poll_instances ALTER COLUMN user_telegram_id TYPE BIGINT",
        "ALTER TABLE broadcast_poll_instances ALTER COLUMN message_id TYPE BIGINT",
        "ALTER TABLE poll_votes ALTER COLUMN voter_telegram_id TYPE BIGINT",
    ]
    with engine.connect() as conn:
        for sql in alters:
            try:
                conn.execute(text(sql))
            except Exception:
                pass
        conn.commit()


_PG_ID_SEQUENCE_TABLES = (
    "users",
    "teams",
    "subjects",
    "tasks",
    "team_tasks",
    "files",
    "broadcast_campaigns",
    "broadcast_poll_instances",
    "poll_votes",
    "broadcast_pin_settings",
    "broadcast_pin_log",
)


def _resolve_pg_id_sequence(conn, table: str) -> str | None:
    """Имя sequence для id; fallback на public.{table}_id_seq если pg_get_serial_sequence пустой."""
    seq = conn.execute(
        text("SELECT pg_get_serial_sequence(:tbl, 'id')"),
        {"tbl": table},
    ).scalar()
    if seq:
        return seq
    candidate = f"public.{table}_id_seq"
    if conn.execute(text("SELECT to_regclass(:seq_name)"), {"seq_name": candidate}).scalar():
        return candidate
    return None


def _set_sequence_to_max_id(conn, table: str, seq: str) -> None:
    conn.execute(
        text(
            f"SELECT setval("
            f"CAST(:seq AS regclass), "
            f"GREATEST(COALESCE((SELECT MAX(id) FROM {table}), 0), 1), "
            f"(SELECT MAX(id) IS NOT NULL FROM {table}))"
        ),
        {"seq": seq},
    )


def sync_postgres_sequence(table: str, pg_engine=None) -> bool:
    """Синхронизировать sequence одной таблицы (для subjects — при сбое только у предметов)."""
    if _IS_SQLITE or table not in _PG_ID_SEQUENCE_TABLES:
        return False
    pg_engine = pg_engine or engine
    with pg_engine.begin() as conn:
        seq = _resolve_pg_id_sequence(conn, table)
        if not seq:
            return False
        _set_sequence_to_max_id(conn, table, seq)
    return True


def sync_postgres_sequences_for_engine(pg_engine) -> int:
    """
    Синхронизирует SERIAL/IDENTITY с MAX(id) на указанном PostgreSQL engine.
    Нужно после migrate_sqlite_to_postgres: INSERT с явными id не двигает sequence.
    """
    if str(pg_engine.url).drivername.startswith("sqlite"):
        return 0
    fixed = 0
    with pg_engine.begin() as conn:
        for table in _PG_ID_SEQUENCE_TABLES:
            seq = _resolve_pg_id_sequence(conn, table)
            if not seq:
                continue
            _set_sequence_to_max_id(conn, table, seq)
            fixed += 1
    return fixed


def sync_postgres_sequences() -> int:
    """Синхронизация sequence для engine из DATABASE_URL (бот / API)."""
    if _IS_SQLITE:
        return 0
    return sync_postgres_sequences_for_engine(engine)


if not _IS_SQLITE:
    _pg_bigint_telegram_columns()
    try:
        n = sync_postgres_sequences()
        if n:
            print(f"✅ PostgreSQL: синхронизированы последовательности id ({n} таблиц)")
    except Exception as exc:
        print(f"⚠️ Не удалось синхронизировать последовательности PostgreSQL: {exc}")

if _IS_SQLITE:
    print("✅ База данных готова (SQLite, WAL)")
else:
    print("✅ База данных готова (PostgreSQL)")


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
