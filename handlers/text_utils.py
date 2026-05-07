from aiogram import types


def get_message_name_input(message: types.Message) -> str | None:
    """
    Возвращает валидное имя из сообщения.
    Поддерживает обычный текст и стикеры (берет emoji стикера).
    """
    if message.text and message.text.strip():
        return message.text.strip()

    if message.sticker and message.sticker.emoji:
        return message.sticker.emoji.strip() or None

    return None


def escape_markdown(text: str) -> str:
    """Экранирование символов для parse_mode='Markdown'."""
    if not text:
        return ""
    escaped = text
    for char in ("\\", "_", "*", "`", "["):
        escaped = escaped.replace(char, f"\\{char}")
    return escaped
