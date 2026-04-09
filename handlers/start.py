from aiogram import Router, types
from aiogram.filters import Command
from aiogram.fsm.context import FSMContext
from models import SessionLocal, User
from keyboards.inline import get_main_keyboard

router = Router()

@router.message(Command("start"))
async def cmd_start(message: types.Message, state: FSMContext):
    await state.clear()
    
    session = SessionLocal()
    user = session.query(User).filter_by(telegram_id=message.from_user.id).first()
    
    if not user:
        user = User(
            telegram_id=message.from_user.id,
            username=message.from_user.username
        )
        session.add(user)
        session.commit()
    
    session.close()
    
    # ВАЖНО: передаем user_id в функцию!
    await message.answer(
        f"👋 Привет, {message.from_user.first_name}!\n\n"
        "📚 Я TWT Bot - твой помощник!\n\n"
        "⬇️ Выберите действие:",
        reply_markup=get_main_keyboard(message.from_user.id)  # ← Добавлен параметр
    )

@router.callback_query(lambda c: c.data == "back_to_main")
async def back_to_main(callback: types.CallbackQuery, state: FSMContext):
    await state.clear()
    await callback.message.edit_text(
        "📋 Главное меню:",
        reply_markup=get_main_keyboard(callback.from_user.id)  # ← Добавлен параметр
    )
    await callback.answer()
