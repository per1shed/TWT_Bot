"""
Единые сообщения при неверном вводе имени/категории/кода: уведомление + повтор предыдущей подсказки.
"""

from aiogram import types
from aiogram.types import InlineKeyboardMarkup

# Подсказки должны совпадать с тем, что пользователь видел до ввода
SUBJECT_NAME_PROMPT = "📝 Введите название предмета:"
TEAM_NAME_PROMPT = "Введите название бригады:"
INVITE_CODE_PROMPT = (
    "🔑 Введите код приглашения для вступления в бригаду:\n\n"
    "Код должен быть скопирован полностью, включая все буквы и цифры."
)
CUSTOM_CATEGORY_PROMPT = (
    "📝 Введите название своей категории:\n\n"
    "Например: 'Презентация', 'Тест', 'Экзамен' и т.д."
)
TEAM_TASK_NAME_PROMPT = "Введите название командной работы:"
TASK_NAME_PROMPT = "Введите название работы:"

FORMAT_ERROR = (
    "❌ Такой формат данных не подходит. "
    "Отправьте обычный текст в сообщении или стикер с emoji. "
    "Подписи к фото, видео и файлам не учитываются."
)

CATEGORY_LENGTH_ERROR = "❌ Название категории не должно превышать 30 символов."

INVITE_CODE_FORMAT_ERROR = (
    "❌ Введите код одной строкой текстом (буквы и цифры), как в сообщении с приглашением."
)

INVITE_CODE_WRONG_ERROR = "❌ Код не найден. Проверьте и введите снова."

SAVE_ERROR_GENERIC = "❌ Не удалось сохранить. Попробуйте ввести данные ещё раз."

SUBJECT_DUPLICATE_NAME_ERROR = (
    "❌ Предмет с таким названием уже есть. Введите другое название:"
)

WRONG_INPUT_USE_INLINE_BUTTONS = (
    "⚠️ Сейчас нужно нажать одну из кнопок под сообщением бота, а не отправлять такой ввод."
)


async def send_input_flow_failure(
    message: types.Message,
    prompt: str,
    reply_markup: InlineKeyboardMarkup | None = None,
    *,
    note: str | None = None,
    parse_mode: str | None = None,
) -> None:
    """Сообщение об ошибке + тот же запрос, что был до ввода (одним сообщением)."""
    header = note if note is not None else FORMAT_ERROR
    text = f"{header}\n\n{prompt}"
    await message.answer(text, reply_markup=reply_markup, parse_mode=parse_mode)
