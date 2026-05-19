from aiogram import Router, types
from aiogram.exceptions import TelegramBadRequest
from aiogram.filters import Command, StateFilter
from aiogram.fsm.context import FSMContext
from aiogram.fsm.state import State, StatesGroup
from aiogram.types import InlineKeyboardMarkup, InlineKeyboardButton
from models import SessionLocal, User
from keyboards.inline import get_main_keyboard
from main_menu_tracking import (
    MAIN_MENU_MESSAGE_TEXT,
    replace_main_menu_message,
    telegram_bad_request_is_not_modified,
)
from datetime import datetime
from typing import Optional

from bot import bot
from config import SUPPORT_GROUP_ID, WELCOME_STICKER


def _not_file_download_command(message: types.Message) -> bool:
    """Не считать /download_<id> «лишним вводом» — его обрабатывает handlers.tasks."""
    text = (message.text or "").strip()
    if not text:
        return True
    first = text.split()[0]
    return not first.lower().startswith("/download_")


router = Router()

# Одноразово при самом первом /start (пользователя ещё нет в БД)
FIRST_START_GUIDE = (
    "👋 <b>Добро пожаловать в TWT Bot</b>\n\n"
    "Кратко, как всё устроено:\n\n"
    "📋 <b>Главное меню</b> — четыре кнопки под следующим сообщением:\n"
    "· <b>Предметы</b> — ваши предметы, работы по ним и файлы.\n"
    "· <b>Работы и файлы</b> — сводка работ и список файлов.\n"
    "· <b>Бригады</b> — командная работа и файлы бригады.\n"
    "· <b>⚙️</b> — настройки, поддержка и сброс данных.\n\n"
    "Чаще всего нужно <b>нажимать кнопки</b> под сообщением бота; "
    "текстом вы вводите названия, когда бот явно просит.\n\n"
    "❓ Подробные шаги — в <b>⚙️</b> → «🆘 Поддержка» → «❓ Частые вопросы».\n"
    "\n"
    "<i>Ниже откроется главное меню — можно начинать.</i>"
)

# Доступ из: ⚙️ → 🆘 Поддержка → ❓ Частые вопросы (лимит Telegram ~4096 символов на страницу)
FAQ_PAGE_1 = (
    "❓ <b>ЧАСТЫЕ ВОПРОСЫ</b> <i>(стр. 1 из 2)</i>\n\n"
    "<b>Главное меню</b>\n"
    "Открывается после /start или по кнопке «🏠 Главное меню». "
    "Кнопки: «Предметы», «Работы и файлы», «Бригады», «⚙️» (это <b>Настройки</b>). "
    "\n\n"
    "<b>Как добавить предмет?</b>\n"
    "«Предметы» → «➕ Добавить новый предмет» → введите название <b>обычным сообщением</b> в чат.\n\n"
    "<b>Экран предмета — что есть?</b>\n"
    "«Добавить новую работу», «Изменить статус работы», «Файлы предмета», «Удалить этот предмет»; "
    "внизу «◀️ Назад» к списку предметов и «🏠 Главное меню».\n\n"
    "<b>Как добавить работу по предмету?</b>\n"
    "«Предметы» → выберите предмет по названию → «Добавить новую работу» (или «➕ Добавить работу» в списке работ). "
    "Затем введите название работы и выберите категорию: «Упражнение», «Лабораторная работа» или «➕ Своя категория».\n\n"
    "<b>Что означают статусы работ?</b>\n"
    "🔴 <b>Не выполнена</b> — работа ещё не сделана.\n"
    "🟡 <b>Не сдана</b> — сделана, но не сдана.\n"
    "🟢 <b>Сдана</b> — сдана.\n"
    "В разделе «Работы и файлы» вверху есть подсказка: "
    "🔴 — не выполнена | 🟡 — не сдана | 🟢 — сдана.\n\n"
    "<b>Как сменить статус работы?</b>\n"
    "«Предметы» → предмет → «Изменить статус работы» <i>или</i> в списке работ по предмету «✏️ Изменить статус» "
    "→ выберите работу → «🔴 Не выполнена» / «🟡 Не сдана» / «🟢 Сдана». "
    "Удалить одну работу: на том же экране «🗑 Удалить эту работу».\n\n"
    "<b>Раздел «Работы и файлы»</b>\n"
    "Показывает сводку <b>всех</b> ваших работ по предметам и бригадам и список файлов. "
    "Для скачивания из чата используйте ссылку-команду вида <code>/download_</code> с номером из списка.\n\n"
    "<b>Почему бот просит нажимать кнопки, а не писать текст?</b>\n"
    "Во многих шагах нужны именно inline-кнопки — так меньше ошибок. "
    "Текстом вводятся названия предметов, работ и т.п., когда бот этого ждёт."
)

FAQ_PAGE_2 = (
    "❓ <b>ЧАСТЫЕ ВОПРОСЫ</b> <i>(стр. 2 из 2)</i>\n\n"
    "<b>Файлы к предмету</b>\n"
    "«Предметы» → предмет → «Файлы предмета». Там «📎 Загрузить файл», список файлов; у файла: «📥 Скачать», «🗑 Удалить», «◀️ К файлам».\n\n"
    "<b>Файлы бригады</b>\n"
    "«Бригады» → «Список бригад» → выберите бригаду → «Файлы бригады» → «📎 Загрузить файл».\n\n"
    "<b>Бригады: создать или войти</b>\n"
    "«Бригады» → «Новая бригада» → «Создать бригаду» или «Вступить в бригаду» (по коду приглашения).\n\n"
    "<b>Внутри бригады</b>\n"
    "Участники, код приглашения и список работ на одном экране. Кнопки: «Добавить новую работу», "
    "«Изменить статус работы», «Файлы бригады», «🚪 Покинуть бригаду»; «◀️ Назад» / «🏠 Главное меню».\n\n"
    "<b>Статусы командных работ</b>\n"
    "Те же три: «🔴 Не выполнена», «🟡 Не сдана», «🟢 Сдана»; удаление в списке статусов — «🗑 Удалить».\n\n"
    "<b>Настройки («⚙️»)</b>\n"
    "«🆘 Поддержка» — «📨 Написать сообщение», «📞 Контакты поддержки», «❓ Частые вопросы».\n"
    "«⚠️ Сбросить все данные» — безвозвратное удаление предметов, работ, файлов и выхода из бригад; "
    "подтверждение только кнопками «✅ ДА, СБРОСИТЬ ВСЁ» / «❌ ОТМЕНА».\n\n"
    "<b>Команды в чате</b>\n"
    "<code>/start</code> — перезапуск и приветствие.\n"
    "<code>/cancel</code> — отмена: сброса данных, сообщения в поддержку и др., если бот в этом состоянии.\n"
    "<code>/reset</code> — быстрый переход к подтверждению сброса (как «Сбросить все данные»).\n\n"
    "<b>Обращение в поддержку</b>\n"
    "«📨 Написать сообщение» → опишите проблему одним или несколькими сообщениями. "
    "«📞 Контакты поддержки» — прямой контакт администратора.\n\n"
    "<b>Бот молчит или пишет об ошибке</b>\n"
    "Проверьте сеть и VPN. Если повторяется — «📨 Написать сообщение» или контакты поддержки; при сбое данные восстановить нельзя, кроме резервов у себя.\n\n"
    "<i>Нужна персональная помощь — нажмите «📨 Написать сообщение» ниже.</i>"
)


def _faq_reply_markup(page: int) -> InlineKeyboardMarkup:
    rows = []
    if page == 1:
        rows.append([InlineKeyboardButton(text="📄 Ещё…", callback_data="support_faq_2")])
    else:
        rows.append([InlineKeyboardButton(text="📄 К началу FAQ", callback_data="support_faq")])
    rows.append([InlineKeyboardButton(text="📨 Написать сообщение", callback_data="support_send_message")])
    rows.append(
        [
            InlineKeyboardButton(text="◀️ Назад", callback_data="support_menu"),
            InlineKeyboardButton(text="🏠 Главное меню", callback_data="back_to_main"),
        ]
    )
    return InlineKeyboardMarkup(inline_keyboard=rows)


# Состояния для поддержки
class SupportStates(StatesGroup):
    waiting_for_message = State()

@router.message(Command("start"))
async def cmd_start(message: types.Message, state: FSMContext):
    """Обработчик команды /start"""
    await state.clear()

    if WELCOME_STICKER:
        try:
            await message.answer_sticker(WELCOME_STICKER)
        except Exception:
            pass

    session = SessionLocal()
    user = session.query(User).filter_by(telegram_id=message.from_user.id).first()
    is_first_start = user is None

    if not user:
        user = User(
            telegram_id=message.from_user.id,
            username=message.from_user.username,
            created_at=datetime.utcnow(),
        )
        session.add(user)
        session.commit()

    session.close()

    if is_first_start:
        await message.answer(FIRST_START_GUIDE, parse_mode="HTML")

    name = message.from_user.first_name or "друг"
    sent = await message.answer(
        f"{name}, привет! TWT Bot на связи. Выбери, с чего начать⬇️",
        reply_markup=get_main_keyboard(message.from_user.id),
    )
    await replace_main_menu_message(message.from_user.id, sent.chat.id, sent.message_id)


@router.callback_query(lambda c: c.data == "back_to_main")
async def back_to_main(callback: types.CallbackQuery, state: FSMContext):
    """Возврат в главное меню (редактируем текущее сообщение или пересоздаём при медиа из рассылки)."""
    await state.clear()
    uid = callback.from_user.id
    chat_id = callback.message.chat.id
    kb = get_main_keyboard(uid)
    msg = callback.message
    new_id = msg.message_id
    fallback_delete: Optional[int] = None

    try:
        await msg.edit_text(MAIN_MENU_MESSAGE_TEXT, reply_markup=kb)
    except TelegramBadRequest as e:
        if telegram_bad_request_is_not_modified(e):
            await replace_main_menu_message(uid, chat_id, new_id)
            await callback.answer()
            return
        try:
            await msg.edit_caption(caption=MAIN_MENU_MESSAGE_TEXT, reply_markup=kb)
        except TelegramBadRequest as e2:
            if telegram_bad_request_is_not_modified(e2):
                await replace_main_menu_message(uid, chat_id, new_id)
                await callback.answer()
                return
            try:
                await msg.delete()
            except TelegramBadRequest:
                fallback_delete = msg.message_id
            sent = await bot.send_message(chat_id, MAIN_MENU_MESSAGE_TEXT, reply_markup=kb)
            new_id = sent.message_id

    await replace_main_menu_message(
        uid,
        chat_id,
        new_id,
        fallback_delete_message_id=fallback_delete,
    )
    await callback.answer()


# ==================== ПОДДЕРЖКА ====================

@router.callback_query(lambda c: c.data == "support_menu")
async def support_menu(callback: types.CallbackQuery, state: FSMContext):
    """Меню поддержки"""
    await state.clear()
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
            [InlineKeyboardButton(text="❌ Отмена", callback_data="support_menu")]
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
            [
                InlineKeyboardButton(text="◀️ Назад", callback_data="support_menu"),
                InlineKeyboardButton(text="🏠 Главное меню", callback_data="back_to_main"),
            ]
        ])
    )
    await callback.answer()


@router.callback_query(lambda c: c.data in ("support_faq", "support_faq_2"))
async def support_faq(callback: types.CallbackQuery):
    """Частые вопросы (две страницы — полный текст и точные названия кнопок)."""
    page = 2 if callback.data == "support_faq_2" else 1
    text = FAQ_PAGE_2 if page == 2 else FAQ_PAGE_1
    await callback.message.edit_text(
        text,
        parse_mode="HTML",
        reply_markup=_faq_reply_markup(page),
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
            support_message += "\n\n🖼 Фото отправлено"
            await bot.send_photo(
                SUPPORT_GROUP_ID,
                message.photo[-1].file_id,
                caption=support_message,
                parse_mode="HTML",
                reply_markup=reply_keyboard
            )
        elif message.video:
            support_message += "\n\n🎬 Видео отправлено"
            await bot.send_video(
                SUPPORT_GROUP_ID,
                message.video.file_id,
                caption=support_message,
                parse_mode="HTML",
                reply_markup=reply_keyboard
            )
        else:
            support_message += "\n\n💡 <i>Нажмите на кнопку ниже, чтобы ответить</i>"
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
        except Exception:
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
        "✏️ <b>Введите текст ответа:</b>\n"
        "Сообщение будет отправлено пользователю."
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
        except Exception:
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
    from bot import bot
    
    data = await state.get_data()
    user_id = data.get("reply_user_id")
    original_message_id = data.get("original_message_id")
    
    if not user_id:
        await message.answer("❌ Ошибка: пользователь не найден")
        await state.clear()
        return
    
    reply_text = message.text
    
    # Клавиатура с главным меню для пользователя
    user_keyboard = InlineKeyboardMarkup(inline_keyboard=[
        [InlineKeyboardButton(text="🏠 Главное меню", callback_data="back_to_main")]
    ])
    
    try:
        # Отправляем ответ пользователю с кнопкой "Главное меню"
        await bot.send_message(
            user_id,
            f"📨 <b>Ответ поддержки:</b>\n\n{reply_text}",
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
            except Exception:
                pass
        
        await message.answer(
            f"✅ <b>Ответ отправлен пользователю {user_id}</b>"
        )
    except Exception as e:
        await message.answer(f"❌ Ошибка при отправке: {e}")
    
    await state.clear()


@router.message(Command("cancel"))
async def cancel_support(message: types.Message, state: FSMContext):
    """Отмена (/cancel) для поддержки (рассылка админа — только inline-кнопкой)."""
    current_state = await state.get_state()
    if current_state and "BroadcastStates" in current_state:
        await message.answer(
            "Рассылку можно отменить только кнопкой "
            "«❌ Отменить рассылку» под сообщением с инструкцией — командой это сделать нельзя."
        )
        return
    if current_state == SupportStates.waiting_for_message.state:
        await state.clear()
        sent = await message.answer(
            "❌ Отправка сообщения отменена.",
            reply_markup=get_main_keyboard(message.from_user.id)
        )
        await replace_main_menu_message(message.from_user.id, sent.chat.id, sent.message_id)
    else:
        await message.answer("Нет активной операции для отмены.")


@router.message(StateFilter(None), _not_file_download_command)
async def idle_outside_flow_hints_main_menu(message: types.Message):
    """
    Любой апдейт вне FSM — подсказка и главное меню.
    Служебное «сообщение закреплено» от Telegram не ругаем — показываем нейтральное главное меню.
    """
    uid = message.from_user.id
    kb = get_main_keyboard(uid)

    if message.pinned_message is not None:
        text = (
            "Вы в главном меню.\n"
            "Выберите действие ниже или нажмите /start."
        )
    else:
        text = (
            "Сейчас нет активного шага, где ожидался такой ввод. "
            "Используйте кнопки ниже или команду /start."
        )

    sent = await message.answer(text, reply_markup=kb)
    await replace_main_menu_message(uid, sent.chat.id, sent.message_id)