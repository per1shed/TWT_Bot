from aiogram import Router, types
from aiogram.types import InlineKeyboardMarkup, InlineKeyboardButton
from aiogram.filters import Command
from aiogram.fsm.context import FSMContext
from aiogram.fsm.state import State, StatesGroup

router = Router()

class SupportReplyStates(StatesGroup):
    waiting_for_reply = State()

@router.callback_query(lambda c: c.data and c.data.startswith("reply_to_user_"))
async def support_reply_start(callback: types.CallbackQuery, state: FSMContext):
    user_id = int(callback.data.split("_")[3])
    await state.update_data(reply_user_id=user_id)
    await state.set_state(SupportReplyStates.waiting_for_reply)
    await callback.message.answer(
        f"✍️ Введите ответ для пользователя (ID: {user_id}):\n\n"
        f"Отправьте сообщение, и оно будет переслано пользователю.\n"
        f"Для отмены нажмите /cancel",
        reply_markup=InlineKeyboardMarkup(inline_keyboard=[
            [InlineKeyboardButton(text="❌ Отмена", callback_data="cancel_reply")]
        ])
    )
    await callback.answer()

@router.callback_query(lambda c: c.data == "cancel_reply")
async def cancel_reply(callback: types.CallbackQuery, state: FSMContext):
    await state.clear()
    await callback.message.edit_text("❌ Отправка ответа отменена")
    await callback.answer()

@router.message(SupportReplyStates.waiting_for_reply)
async def send_reply_to_user(message: types.Message, state: FSMContext):
    from bot import bot
    
    data = await state.get_data()
    user_id = data.get("reply_user_id")
    
    if not user_id:
        await message.answer("❌ Ошибка: пользователь не найден")
        await state.clear()
        return
    
    # Отправляем ответ пользователю
    try:
        await bot.copy_message(
            chat_id=user_id,
            from_chat_id=message.chat.id,
            message_id=message.message_id
        )
        await message.answer(f"✅ Ответ успешно отправлен пользователю (ID: {user_id})")
    except Exception as e:
        await message.answer(f"❌ Ошибка при отправке: {e}")
    
    await state.clear()

@router.message(Command("cancel"))
async def cancel_command(message: types.Message, state: FSMContext):
    await state.clear()
    await message.answer("❌ Операция отменена")
