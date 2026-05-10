"""Подписи времени по московскому часовому поясу (МСК, UTC+3)."""
from datetime import datetime, timezone
from typing import TYPE_CHECKING

from zoneinfo import ZoneInfo

if TYPE_CHECKING:
    from aiogram.types import Poll

MSK = ZoneInfo("Europe/Moscow")
# Лимит Telegram на текст вопроса опроса
POLL_QUESTION_MAX_LEN = 300


def _to_msk(dt: datetime) -> datetime:
    if dt.tzinfo is None:
        dt = dt.replace(tzinfo=timezone.utc)
    return dt.astimezone(MSK)


def format_datetime_msk(dt: datetime | None) -> str:
    """Для журналов и карточек рассылок."""
    if dt is None:
        return "—"
    return _to_msk(dt).strftime("%d.%m.%Y %H:%M МСК")


def poll_question_with_msk_note(question: str, poll: "Poll") -> str:
    """
    Вопрос опроса для рассылки + пояснение про МСК.
    Если задано окончание (close_date) — добавляем дату/время закрытия по МСК.
    Итог не длиннее POLL_QUESTION_MAX_LEN (требование Telegram).
    """
    q = (question or "").strip()

    suffix_lines: list[str] = []
    close_date = getattr(poll, "close_date", None)
    if close_date is not None:
        if isinstance(close_date, (int, float)):
            close_date = datetime.fromtimestamp(close_date, tz=timezone.utc)
        if isinstance(close_date, datetime):
            msk = _to_msk(close_date)
            suffix_lines.append(f"⏰ До {msk.strftime('%d.%m.%Y %H:%M')} МСК")

    open_period = getattr(poll, "open_period", None)
    if open_period and not suffix_lines:
        h, rem = divmod(int(open_period), 3600)
        m, s = divmod(rem, 60)
        if h:
            dur = f"{h} ч {m} мин"
        elif m:
            dur = f"{m} мин {s} с"
        else:
            dur = f"{s} с"
        suffix_lines.append(f"⌛ Срок после отправки: {dur}")

    suffix_lines.append("🕐 Время — по Москве (МСК, UTC+3)")

    suffix = "\n".join(suffix_lines)
    combined = f"{q}\n\n{suffix}"

    if len(combined) <= POLL_QUESTION_MAX_LEN:
        return combined

    overhead = len(suffix) + 2
    max_q = POLL_QUESTION_MAX_LEN - overhead
    if max_q < 12:
        return suffix[:POLL_QUESTION_MAX_LEN]

    truncated = q[: max_q - 1] + "…" if len(q) > max_q else q
    return f"{truncated}\n\n{suffix}"
