from aiogram import Router, types
from aiogram.filters import Command
from aiogram.fsm.context import FSMContext
from models import SessionLocal, User
from keyboards.inline import get_main_keyboard
from config import WELCOME_STICKER

router = Router()

WELCOME_STICKER = WELCOME_STICKER


@router.message(Command("start"))
async def cmd_start(message: types.Message, state: FSMContext):
    await state.clear()

    # Отправляем стикер
    try:
        await message.answer_sticker(WELCOME_STICKER)
    except:
        pass  # Если стикера нет, просто пропускаем

    session = SessionLocal()
    user = session.query(User).filter_by(telegram_id=message.from_user.id).first()

    if not user:
        user = User(
            telegram_id=message.from_user.id, username=message.from_user.username
        )
        session.add(user)
        session.commit()

    session.close()

    await message.answer(
        f"👋 Привет, {message.from_user.first_name}!\n\n"
        f"📚 Я TWT Bot - твой помощник в учёбе!\n\n"
        f"⬇️ Выберите действие:",
        reply_markup=get_main_keyboard(message.from_user.id),
    )


@router.callback_query(lambda c: c.data == "back_to_main")
async def back_to_main(callback: types.CallbackQuery, state: FSMContext):
    await state.clear()
    await callback.message.edit_text(
        "📋 Главное меню:", reply_markup=get_main_keyboard(callback.from_user.id)
    )
    await callback.answer()
