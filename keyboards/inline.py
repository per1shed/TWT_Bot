from aiogram.types import InlineKeyboardMarkup
from premium_emoji import btn, status_button


def get_task_status_keyboard(task_id: int, subject_id: int, current_status: str = "not_done"):
    """Клавиатура: два альтернативных статуса (без текущего) + действия."""
    statuses = ("not_done", "not_submitted", "submitted")
    status_rows = [
        [status_button(s, f"status_{task_id}_{subject_id}_{s}")]
        for s in statuses
        if s != current_status
    ]
    return InlineKeyboardMarkup(inline_keyboard=[
        *status_rows,
        [
            btn("✏️ Переименовать", callback_data=f"rename_task_{task_id}_{subject_id}"),
            btn("🗑 Удалить", callback_data=f"ask_del_task_{task_id}_{subject_id}"),
        ],
        [btn("🔙 К списку работ", callback_data=f"subject_{subject_id}")],
    ])


def get_settings_keyboard():
    """Меню /settings — короткие действия без лишних подменю."""
    return InlineKeyboardMarkup(inline_keyboard=[
        [btn("❓ Как пользоваться", callback_data="support_faq")],
        [btn("💬 Написать в поддержку", callback_data="support_send_message")],
        [btn("👤 Контакт", callback_data="support_contacts")],
        [btn("🗑 Сбросить данные", callback_data="reset_data")],
        [btn("🔙 К предметам", callback_data="my_subjects")],
    ])
