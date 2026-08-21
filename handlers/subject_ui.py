"""Subjects hub + subject tasks screen."""

from __future__ import annotations

from html import escape as html_escape

from aiogram.types import InlineKeyboardButton, InlineKeyboardMarkup

from premium_emoji import btn, labeled_status_button, pack_html, status_char


STATUS_CYCLE = ("not_done", "not_submitted", "submitted")


def subjects_hub_header(display_name: str | None = None, *, empty: bool = False) -> str:
    """Приветствие + заголовок списка предметов (только first_name, без username)."""
    name = html_escape((display_name or "").strip())
    if name:
        greet = f"👋 <b>{name}</b>, приветствуем в StatusPro"
    else:
        greet = "👋 <b>Приветствуем в StatusPro</b>"
    text = f"{greet}\n\n👇 <b>Твои предметы</b>"
    if empty:
        text += "\nПока пусто — добавь первую дисциплину."
    return text


def subject_progress_status(tasks) -> str:
    """Иконка предмета по доле сданных работ: 100% → 🟢, 0% → 🔴, иначе 🟡."""
    total = len(tasks)
    submitted = sum(1 for t in tasks if getattr(t, "status", None) == "submitted")
    return subject_hub_icon(submitted, total)


def subject_hub_icon(submitted: int, total: int) -> str:
    """Статус-ключ для кружка на кнопке предмета в хабе."""
    if total <= 0 or submitted <= 0:
        return "not_done"  # 0%
    if submitted >= total:
        return "submitted"  # 100%
    return "not_submitted"  # между 0% и 100%


def next_status(current: str) -> str:
    cur = current if current in STATUS_CYCLE else "not_done"
    i = STATUS_CYCLE.index(cur)
    return STATUS_CYCLE[(i + 1) % len(STATUS_CYCLE)]


def build_subjects_hub(
    subjects,
    tasks_by_subject: dict,
    display_name: str | None = None,
) -> tuple[str, InlineKeyboardMarkup]:
    """Список предметов с прогрессом — стартовый экран /start."""
    if not subjects:
        keyboard = InlineKeyboardMarkup(inline_keyboard=[
            [btn("➕ Добавить предмет", callback_data="add_subject")],
        ])
        return pack_html(subjects_hub_header(display_name, empty=True)), keyboard

    rows: list[list[InlineKeyboardButton]] = []
    for subject in subjects:
        tasks = list(tasks_by_subject.get(subject.id, []) or [])
        total = len(tasks)
        submitted = sum(1 for t in tasks if getattr(t, "status", None) == "submitted")
        label = f"{subject.name} ({submitted}/{total})"
        rows.append([
            btn(
                label,
                icon=status_char(subject_hub_icon(submitted, total)),
                callback_data=f"subject_{subject.id}",
            )
        ])

    rows.append([btn("➕ Добавить предмет", callback_data="add_subject")])
    return (
        pack_html(subjects_hub_header(display_name)),
        InlineKeyboardMarkup(inline_keyboard=rows),
    )


def build_subject_tasks_view(subject, tasks) -> tuple[str, InlineKeyboardMarkup]:
    """Экран предмета: прогресс + работы + управление."""
    subject_id = subject.id
    safe_name = html_escape(subject.name)
    total = len(tasks)
    submitted = sum(1 for t in tasks if t.status == "submitted")
    pct = int(round(100 * submitted / total)) if total else 0

    text = f"📖 <b>{safe_name}</b>\n"
    if total:
        text += f"Прогресс: <b>{submitted}</b> из <b>{total}</b> сдано ({pct}%)\n"
    else:
        text += "Пока нет работ — добавь первую.\n"

    buttons: list[list[InlineKeyboardButton]] = []
    for task in tasks:
        # Одна кнопка: меню работы (статус / переименовать / удалить)
        buttons.append([
            labeled_status_button(
                task.name,
                task.status,
                f"select_task_{task.id}_{subject_id}",
            ),
        ])

    buttons.append([
        btn("➕ Добавить работу", callback_data=f"add_task_to_subject_{subject_id}"),
    ])
    buttons.append([
        btn("✏️ Переименовать", callback_data=f"rename_subject_{subject_id}"),
        btn("🗑 Удалить", callback_data=f"ask_del_subj_{subject_id}"),
    ])
    buttons.append([
        btn("🔙 К списку предметов", callback_data="my_subjects"),
    ])

    return pack_html(text), InlineKeyboardMarkup(inline_keyboard=buttons)
