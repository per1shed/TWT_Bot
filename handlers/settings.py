from aiogram import Router, types
from aiogram.filters import Command, BaseFilter, StateFilter
from aiogram.fsm.context import FSMContext
from aiogram.fsm.state import State, StatesGroup
from aiogram.types import InlineKeyboardMarkup
from premium_emoji import btn, pack_html
from models import SessionLocal, User, Subject, Task
from keyboards.inline import get_settings_keyboard
from handlers.input_feedback import wrong_input_use_inline_buttons
from handlers.subjects import send_subjects_hub
from main_menu_tracking import (
    replace_main_menu_message,
    set_active_ui_message,
    track_edited_ui_message,
)

router = Router()

class ResetStates(StatesGroup):
    waiting_confirmation = State()


class NotSlashCommandText(BaseFilter):
    """Сообщения без текстовой команды /... — чтобы /cancel и др. обрабатывались отдельно."""

    async def __call__(self, message: types.Message) -> bool:
        if message.text is None:
            return True
        return not message.text.startswith("/")


def settings_home_text() -> str:
    return pack_html(
        "⚙️ <b>Настройки</b>\n\n"
        "Выберите действие:"
    )


def reset_confirm_text() -> str:
    return pack_html(
        "⚠️ <b>Сбросить все данные?</b>\n\n"
        "Будут удалены все предметы и работы.\n"
        "Восстановить их нельзя."
    )


def reset_done_text() -> str:
    return pack_html(
        "✅ <b>Данные удалены</b>\n\n"
        "Можно начать заново — нажмите /start."
    )


def get_reset_confirmation_keyboard():
    return InlineKeyboardMarkup(inline_keyboard=[
        [btn(text="✅ Да, сбросить", callback_data="reset_confirm")],
        [btn(text="❌ Отмена", callback_data="reset_cancel")],
    ])


@router.callback_query(lambda c: c.data == "settings_menu")
async def settings_menu_callback(callback: types.CallbackQuery, state: FSMContext):
    """Показать меню настроек (из кнопок)."""
    await state.clear()
    await callback.message.edit_text(
        settings_home_text(),
        parse_mode="HTML",
        reply_markup=get_settings_keyboard(),
    )
    await track_edited_ui_message(
        callback.from_user.id,
        callback.message.chat.id,
        callback.message.message_id,
    )
    await callback.answer()


@router.message(Command("settings"))
async def settings_command(message: types.Message, state: FSMContext):
    """/settings — настройки."""
    await state.clear()
    sent = await message.answer(
        settings_home_text(),
        parse_mode="HTML",
        reply_markup=get_settings_keyboard(),
    )
    await set_active_ui_message(
        message.from_user.id,
        sent.chat.id,
        sent.message_id,
        old_mode="strip",
    )


@router.callback_query(lambda c: c.data == "reset_data")
async def reset_data_start(callback: types.CallbackQuery, state: FSMContext):
    """Подтверждение сброса."""
    await callback.message.edit_text(
        reset_confirm_text(),
        parse_mode="HTML",
        reply_markup=get_reset_confirmation_keyboard(),
    )
    await track_edited_ui_message(
        callback.from_user.id,
        callback.message.chat.id,
        callback.message.message_id,
    )
    await state.set_state(ResetStates.waiting_confirmation)
    await callback.answer()


@router.message(ResetStates.waiting_confirmation, NotSlashCommandText())
async def reset_confirmation_wrong_input(message: types.Message, state: FSMContext):
    """Ввод текста вместо кнопок — повтор экрана подтверждения."""
    await message.answer(wrong_input_use_inline_buttons())
    sent = await message.answer(
        reset_confirm_text(),
        parse_mode="HTML",
        reply_markup=get_reset_confirmation_keyboard(),
    )
    await set_active_ui_message(
        message.from_user.id,
        sent.chat.id,
        sent.message_id,
        old_mode="strip",
    )


@router.callback_query(lambda c: c.data == "reset_confirm")
async def reset_data_confirm(callback: types.CallbackQuery, state: FSMContext):
    """Подтверждение сброса — удаление предметов и работ пользователя."""
    await callback.message.edit_text(pack_html("🔄 Удаляю данные…"))

    session = SessionLocal()
    user = session.query(User).filter_by(telegram_id=callback.from_user.id).first()

    if not user:
        await callback.message.edit_text(
            pack_html("❌ Пользователь не найден. Нажмите /start.")
        )
        session.close()
        await state.clear()
        return

    subjects = session.query(Subject).filter_by(user_id=user.id).all()
    subjects_n = len(subjects)
    tasks_n = 0
    for subject in subjects:
        tasks_n += session.query(Task).filter_by(subject_id=subject.id).count()
        session.delete(subject)

    # Работы без предмета (на всякий случай)
    orphan_tasks = session.query(Task).filter_by(user_id=user.id).all()
    for task in orphan_tasks:
        tasks_n += 1
        session.delete(task)

    session.commit()
    session.close()

    result_text = pack_html(
        f"✅ <b>Данные удалены</b>\n\n"
        f"Предметов: {subjects_n}\n"
        f"Работ: {tasks_n}\n\n"
        f"Нажмите /start, чтобы начать заново."
    )

    await callback.message.edit_text(
        result_text,
        parse_mode="HTML",
        reply_markup=InlineKeyboardMarkup(inline_keyboard=[
            [btn(text="🔙 К предметам", callback_data="my_subjects")]
        ])
    )
    await track_edited_ui_message(
        callback.from_user.id,
        callback.message.chat.id,
        callback.message.message_id,
    )

    await state.clear()
    await callback.answer()


@router.callback_query(lambda c: c.data == "reset_cancel")
async def reset_data_cancel(callback: types.CallbackQuery, state: FSMContext):
    """Отмена сброса."""
    await state.clear()
    await callback.message.edit_text(
        settings_home_text(),
        parse_mode="HTML",
        reply_markup=get_settings_keyboard(),
    )
    await track_edited_ui_message(
        callback.from_user.id,
        callback.message.chat.id,
        callback.message.message_id,
    )
    await callback.answer("Сброс отменён")


@router.message(Command("reset"))
async def reset_command(message: types.Message, state: FSMContext):
    """/reset — сразу экран подтверждения сброса."""
    await state.set_state(ResetStates.waiting_confirmation)
    sent = await message.answer(
        reset_confirm_text(),
        parse_mode="HTML",
        reply_markup=get_reset_confirmation_keyboard(),
    )
    await set_active_ui_message(
        message.from_user.id,
        sent.chat.id,
        sent.message_id,
        old_mode="strip",
    )


@router.message(Command("cancel"), StateFilter(ResetStates.waiting_confirmation))
async def reset_cancel_command(message: types.Message, state: FSMContext):
    await state.clear()
    await message.answer(pack_html("❌ Сброс отменён."))
    sent = await send_subjects_hub(message, message.from_user.id)
    if sent:
        await replace_main_menu_message(message.from_user.id, sent.chat.id, sent.message_id)
