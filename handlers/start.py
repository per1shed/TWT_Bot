from aiogram import Router, types
from aiogram.filters import Command, StateFilter
from aiogram.fsm.context import FSMContext
from aiogram.fsm.state import State, StatesGroup
from aiogram.types import InlineKeyboardMarkup, InlineKeyboardButton
from models import SessionLocal, User
from keyboards.inline import get_main_keyboard
from datetime import datetime
from bot import bot
from config import ADMIN_IDS, SUPPORT_GROUP_ID, WELCOME_STICKER

router = Router()

# Состояния для поддержки
class SupportStates(StatesGroup):
    waiting_for_message = State()

# ID стикера приветствия (замените на ваш)
WELCOME_STICKER = WELCOME_STICKER


@router.message(Command("start"))
async def cmd_start(message: types.Message, state: FSMContext):
    """Обработчик команды /start"""
    await state.clear()
    
    # Отправляем стикер из config
    if WELCOME_STICKER:
        try:
            await message.answer_sticker(WELCOME_STICKER)
        except:
            pass
    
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
    
    await message.answer(
        f"👋 Привет, {message.from_user.first_name}!\n\n"
        f"📚 Я TWT Bot - твой помощник в учёбе!\n\n"
        f"⬇️ Выберите действие:",
        reply_markup=get_main_keyboard(message.from_user.id)
    )


@router.callback_query(lambda c: c.data == "back_to_main")
async def back_to_main(callback: types.CallbackQuery, state: FSMContext):
    """Возврат в главное меню (редактируем текущее сообщение)"""
    await state.clear()
    
    # Редактируем ТЕКУЩЕЕ сообщение, а не отправляем новое
    await callback.message.edit_text(
        "📋 Главное меню:",
        reply_markup=get_main_keyboard(callback.from_user.id)
    )
    await callback.answer()


# ==================== ПОДДЕРЖКА ====================

@router.callback_query(lambda c: c.data == "support_menu")
async def support_menu(callback: types.CallbackQuery):
    """Меню поддержки"""
    await callback.message.edit_text(
        "🆘 ПОДДЕРЖКА\n\n"
        "Если у вас возникли проблемы с ботом, "
        "вы можете обратиться к администратору.\n\n"
        "Выберите способ связи:",
        reply_markup=InlineKeyboardMarkup(inline_keyboard=[
            [InlineKeyboardButton(text="📨 Написать сообщение", callback_data="support_send_message")],
            [InlineKeyboardButton(text="📞 Контакты поддержки", callback_data="support_contacts")],
            [InlineKeyboardButton(text="❓ Частые вопросы", callback_data="support_faq")],
            [InlineKeyboardButton(text="🏠 Главное меню", callback_data="back_to_main")]
        ])
    )
    await callback.answer()


@router.callback_query(lambda c: c.data == "support_send_message")
async def support_send_message(callback: types.CallbackQuery, state: FSMContext):
    """Начать отправку сообщения в поддержку"""
    await state.set_state(SupportStates.waiting_for_message)
    await callback.message.edit_text(
        "📝 НАПИСАТЬ В ПОДДЕРЖКУ\n\n"
        "Напишите ваше сообщение. Я передам его администратору.\n\n"
        "Постарайтесь описать проблему подробно, чтобы мы могли быстрее вам помочь.",
        reply_markup=InlineKeyboardMarkup(inline_keyboard=[
            [InlineKeyboardButton(text="❌ Отмена", callback_data="back_to_main")]
        ])
    )
    await callback.answer()


@router.callback_query(lambda c: c.data == "support_contacts")
async def support_contacts(callback: types.CallbackQuery):
    """Показать контакты поддержки"""
    await callback.message.edit_text(
        "📞 КОНТАКТЫ ПОДДЕРЖКИ\n\n"
        "Вы можете связаться с администратором напрямую:\n\n"
        "📱 Telegram: @codernonetype\n\n"
        "Или воспользуйтесь кнопкой «Написать сообщение» — "
        "ваше сообщение придёт администратору прямо в бот.",
        reply_markup=InlineKeyboardMarkup(inline_keyboard=[
            [InlineKeyboardButton(text="📨 Написать сообщение", callback_data="support_send_message")],
            [InlineKeyboardButton(text="◀️ Назад", callback_data="support_menu")],
            [InlineKeyboardButton(text="🏠 Главное меню", callback_data="back_to_main")]
        ])
    )
    await callback.answer()


@router.callback_query(lambda c: c.data == "support_faq")
async def support_faq(callback: types.CallbackQuery):
    """Показать частые вопросы"""
    await callback.message.edit_text(
        "❓ ЧАСТЫЕ ВОПРОСЫ\n\n"
        "1️⃣ <b>Как добавить предмет?</b>\n"
        "Главное меню → Мои предметы → Добавить предмет\n\n"
        "2️⃣ <b>Как добавить задачу?</b>\n"
        "Выберите предмет → Добавить задачу\n\n"
        "3️⃣ <b>Как создать бригаду?</b>\n"
        "Главное меню → Бригады → Создать бригаду\n\n"
        "4️⃣ <b>Как изменить статус задачи?</b>\n"
        "Выберите предмет → Изменить статус → выберите задачу\n\n"
        "5️⃣ <b>Как загрузить файл?</b>\n"
        "Главное меню → Мои файлы и задачи → Загрузить файл\n\n"
        "6️⃣ <b>Что делать, если бот не отвечает?</b>\n"
        "Напишите в поддержку через кнопку «Написать сообщение»\n\n"
        "❓ <i>Остались вопросы? Напишите в поддержку!</i>",
        parse_mode="HTML",
        reply_markup=InlineKeyboardMarkup(inline_keyboard=[
            [InlineKeyboardButton(text="📨 Написать сообщение", callback_data="support_send_message")],
            [InlineKeyboardButton(text="◀️ Назад", callback_data="support_menu")],
            [InlineKeyboardButton(text="🏠 Главное меню", callback_data="back_to_main")]
        ])
    )
    await callback.answer()


@router.message(StateFilter(SupportStates.waiting_for_message))
async def support_receive_message(message: types.Message, state: FSMContext):
    """Получить сообщение от пользователя и переслать в группу поддержки"""
    
    user = message.from_user
    username = f"@{user.username}" if user.username else f"ID: {user.id}"
    user_link = f"tg://user?id={user.id}"
    
    # Формируем сообщение для группы поддержки
    support_message = (
        f"🆘 <b>НОВОЕ ОБРАЩЕНИЕ</b>\n\n"
        f"👤 От: <a href='{user_link}'>{username}</a>\n"
        f"🆔 ID: <code>{user.id}</code>\n"
        f"📅 Время: {datetime.now().strftime('%d.%m.%Y %H:%M:%S')}\n\n"
        f"📝 <b>Сообщение:</b>\n"
        f"{message.text or '📎 (файл/фото)'}"
    )
    
    # Клавиатура с кнопкой для ответа
    reply_keyboard = InlineKeyboardMarkup(inline_keyboard=[
        [InlineKeyboardButton(
            text="📨 Ответить пользователю", 
            callback_data=f"support_reply_{user.id}_{message.message_id}"
        )]
    ])
    
    # Отправляем в группу поддержки
    try:
        if message.document:
            support_message += f"\n\n📎 Файл: {message.document.file_name}"
            await bot.send_document(
                SUPPORT_GROUP_ID,
                message.document.file_id,
                caption=support_message,
                parse_mode="HTML",
                reply_markup=reply_keyboard
            )
        elif message.photo:
            support_message += f"\n\n🖼 Фото отправлено"
            await bot.send_photo(
                SUPPORT_GROUP_ID,
                message.photo[-1].file_id,
                caption=support_message,
                parse_mode="HTML",
                reply_markup=reply_keyboard
            )
        elif message.video:
            support_message += f"\n\n🎬 Видео отправлено"
            await bot.send_video(
                SUPPORT_GROUP_ID,
                message.video.file_id,
                caption=support_message,
                parse_mode="HTML",
                reply_markup=reply_keyboard
            )
        else:
            support_message += f"\n\n💡 <i>Нажмите на кнопку ниже, чтобы ответить</i>"
            await bot.send_message(
                SUPPORT_GROUP_ID, 
                support_message, 
                parse_mode="HTML",
                reply_markup=reply_keyboard,
                disable_web_page_preview=True
            )
        
        # Клавиатура для пользователя
        user_keyboard = InlineKeyboardMarkup(inline_keyboard=[
            [InlineKeyboardButton(text="📨 Написать снова", callback_data="support_send_message")],
            [InlineKeyboardButton(text="🏠 Главное меню", callback_data="back_to_main")]
        ])
        
        await message.answer(
            "✅ <b>Сообщение отправлено!</b>\n\n"
            "Администратор получил ваше сообщение и свяжется с вами в ближайшее время.",
            parse_mode="HTML",
            reply_markup=user_keyboard
        )
    except Exception as e:
        print(f"Ошибка при отправке в группу поддержки: {e}")
        await message.answer(
            "❌ <b>Ошибка при отправке</b>\n\n"
            "Не удалось отправить сообщение. Попробуйте позже.\n\n"
            "Или свяжитесь напрямую: @codernonetype",
            parse_mode="HTML",
            reply_markup=get_main_keyboard(message.from_user.id)
        )
    
    await state.clear()


@router.callback_query(lambda c: c.data and c.data.startswith("support_reply_"))
async def support_reply_button(callback: types.CallbackQuery, state: FSMContext):
    """Обработчик кнопки 'Ответить пользователю' из группы поддержки"""
    
    # Проверяем, что callback из группы поддержки
    if callback.message.chat.id != SUPPORT_GROUP_ID:
        await callback.answer("❌ Эта кнопка работает только в группе поддержки", show_alert=True)
        return
    
    parts = callback.data.split("_")
    user_id = int(parts[2])
    original_message_id = int(parts[3]) if len(parts) > 3 else None
    
    # Получаем информацию о пользователе
    session = SessionLocal()
    user = session.query(User).filter_by(telegram_id=user_id).first()
    username = f"@{user.username}" if user and user.username else f"ID: {user_id}"
    session.close()
    
    # Сохраняем данные в состояние
    await state.update_data(reply_user_id=user_id)
    await state.update_data(original_message_id=original_message_id)
    await state.set_state("waiting_for_reply_text")
    
    # Получаем текст исходного сообщения (если есть)
    original_text = ""
    if original_message_id:
        try:
            original_msg = await callback.bot.get_messages(
                chat_id=SUPPORT_GROUP_ID,
                message_ids=original_message_id
            )
            if original_msg and original_msg[0].text:
                original_text = original_msg[0].text
                # Извлекаем только текст сообщения пользователя
                if "📝 <b>Сообщение:</b>" in original_text:
                    original_text = original_text.split("📝 <b>Сообщение:</b>")[1].strip()
                    if "💡" in original_text:
                        original_text = original_text.split("💡")[0].strip()
        except:
            pass
    
    # Ссылка на пользователя
    user_link = f"tg://user?id={user_id}"
    
    # Клавиатура с кнопкой отмены
    cancel_keyboard = InlineKeyboardMarkup(inline_keyboard=[
        [InlineKeyboardButton(text="❌ Отмена", callback_data="cancel_reply")]
    ])
    
    # Формируем сообщение с цитатой
    reply_prompt = (
        f"✏️ <b>Ответ пользователю</b>\n\n"
        f"👤 Пользователь: <a href='{user_link}'>{username}</a>\n"
        f"🆔 ID: <code>{user_id}</code>\n\n"
    )
    
    if original_text:
        reply_prompt += (
            f"📝 <b>Сообщение пользователя:</b>\n"
            f"<blockquote>{original_text[:300]}</blockquote>\n\n"
        )
    
    reply_prompt += (
        f"✏️ <b>Введите текст ответа:</b>\n"
        f"Сообщение будет отправлено пользователю."
    )
    
    # Меняем кнопку на "✅ Отвечено" в исходном сообщении
    if original_message_id:
        try:
            # Получаем исходное сообщение
            original_msg = await callback.bot.get_messages(
                chat_id=SUPPORT_GROUP_ID,
                message_ids=original_message_id
            )
            if original_msg and original_msg[0].reply_markup:
                # Создаём новую клавиатуру с пометкой "✅ Отвечено"
                new_keyboard = InlineKeyboardMarkup(inline_keyboard=[
                    [InlineKeyboardButton(
                        text="✅ Отвечено", 
                        callback_data="already_replied"
                    )]
                ])
                await callback.bot.edit_message_reply_markup(
                    chat_id=SUPPORT_GROUP_ID,
                    message_id=original_message_id,
                    reply_markup=new_keyboard
                )
        except:
            pass
    
    await callback.message.reply(
        reply_prompt,
        parse_mode="HTML",
        reply_markup=cancel_keyboard,
        disable_web_page_preview=True
    )
    await callback.answer()


@router.callback_query(lambda c: c.data == "cancel_reply")
async def cancel_reply(callback: types.CallbackQuery, state: FSMContext):
    """Отмена ответа пользователю"""
    await state.clear()
    await callback.message.edit_text(
        "❌ Ответ отменён.",
        reply_markup=None
    )
    await callback.answer()




@router.message(StateFilter("waiting_for_reply_text"))
async def send_reply_to_user(message: types.Message, state: FSMContext):
    """Отправка ответа пользователю (через inline-кнопку)"""
    
    data = await state.get_data()
    user_id = data.get("reply_user_id")
    original_message_id = data.get("original_message_id")
    
    if not user_id:
        await message.answer("❌ Ошибка: пользователь не найден")
        await state.clear()
        return
    
    reply_text = message.text
    
    # Клавиатура для пользователя
    user_keyboard = InlineKeyboardMarkup(inline_keyboard=[
        [InlineKeyboardButton(text="📨 Написать снова", callback_data="support_send_message")],
        [InlineKeyboardButton(text="🏠 Главное меню", callback_data="back_to_main")]
    ])
    
    try:
        # Отправляем ответ пользователю
        await bot.send_message(
            user_id,
            f"📨 <b>Ответ поддержки:</b>\n\n{reply_text}\n\n"
            f"💡 Если остались вопросы, напишите снова.",
            parse_mode="HTML",
            reply_markup=user_keyboard
        )
        
        # Отмечаем в группе, что ответ отправлен
        if original_message_id:
            try:
                await message.reply(
                    f"✅ <b>Ответ отправлен пользователю {user_id}</b>\n\n"
                    f"📝 Текст ответа:\n{reply_text}"
                )
            except:
                pass
        
        await message.answer(
            f"✅ <b>Ответ отправлен пользователю {user_id}</b>"
        )
    except Exception as e:
        await message.answer(f"❌ Ошибка при отправке: {e}")
    
    await state.clear()


@router.message(Command("cancel"))
async def cancel_support(message: types.Message, state: FSMContext):
    """Отмена отправки сообщения в поддержку"""
    current_state = await state.get_state()
    if current_state == SupportStates.waiting_for_message.state:
        await state.clear()
        await message.answer(
            "❌ Отправка сообщения отменена.",
            reply_markup=get_main_keyboard(message.from_user.id)
        )
    else:
        await message.answer("Нет активной операции для отмены.")