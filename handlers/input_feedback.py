"""
Единые сообщения при неверном вводе имени/категории: уведомление + повтор подсказки.
"""

from html import escape as html_escape

from aiogram import types
from aiogram.types import InlineKeyboardMarkup

from main_menu_tracking import answer_with_active_ui
from premium_emoji import pack_html


def subject_name_prompt() -> str:
    return pack_html("📝 Введите название предмета:")


def rename_subject_prompt() -> str:
    return pack_html("✏️ Введите новое название предмета:")


def rename_task_prompt(task_name: str) -> str:
    """Подсказка переименования работы с премиум-✏️ и текущим названием."""
    safe = html_escape((task_name or "").strip() or "работы")
    return pack_html(f"✏️ Введите новое название работы вместо {safe}:")


def format_error() -> str:
    return pack_html(
        "❌ Такой формат данных не подходит. "
        "Отправьте обычный текст в сообщении или стикер с emoji. "
        "Подписи к фото, видео и файлам не учитываются."
    )


def save_error_generic() -> str:
    return pack_html("❌ Не удалось сохранить. Попробуйте ввести данные ещё раз.")


def subject_duplicate_name_error() -> str:
    return pack_html(
        "❌ Предмет с таким названием уже есть. Введите другое название:"
    )


def wrong_input_use_inline_buttons() -> str:
    return pack_html(
        "⚠️ Сейчас нужно нажать одну из кнопок под сообщением бота, "
        "а не отправлять такой ввод."
    )


# Plain strings for note= in send_input_flow_failure (pack_html applied there)
FORMAT_ERROR = (
    "❌ Такой формат данных не подходит. "
    "Отправьте обычный текст в сообщении или стикер с emoji. "
    "Подписи к фото, видео и файлам не учитываются."
)
SAVE_ERROR_GENERIC = "❌ Не удалось сохранить. Попробуйте ввести данные ещё раз."
SUBJECT_DUPLICATE_NAME_ERROR = (
    "❌ Предмет с таким названием уже есть. Введите другое название:"
)
WRONG_INPUT_USE_INLINE_BUTTONS = (
    "⚠️ Сейчас нужно нажать одну из кнопок под сообщением бота, а не отправлять такой ввод."
)
RENAME_SUBJECT_PROMPT = "✏️ Введите новое название предмета:"


async def send_input_flow_failure(
    message: types.Message,
    prompt: str,
    reply_markup: InlineKeyboardMarkup | None = None,
    *,
    note: str | None = None,
    parse_mode: str | None = "HTML",
) -> None:
    """Сообщение об ошибке + тот же запрос (премиум-эмодзи через pack_html)."""
    header = note if note is not None else FORMAT_ERROR
    text = pack_html(f"{header}\n\n{prompt}")
    kwargs: dict = {"parse_mode": parse_mode or "HTML"}
    if reply_markup is not None:
        kwargs["reply_markup"] = reply_markup
    await answer_with_active_ui(message, text, **kwargs)
