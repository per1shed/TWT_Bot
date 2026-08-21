from aiogram import Router, types
from aiogram.filters import BaseFilter, Command, StateFilter
from aiogram.fsm.context import FSMContext
from aiogram.fsm.state import State, StatesGroup
from aiogram.types import InlineKeyboardMarkup
from models import SessionLocal, User
from main_menu_tracking import (
    replace_main_menu_message,
    set_active_ui_message,
    dismiss_active_ui_message,
    EMPTY_INLINE_KEYBOARD,
)
from datetime import datetime
from html import escape as html_escape
import asyncio

from bot import bot
from config import SUPPORT_GROUP_ID
from premium_emoji import btn, pack_html, welcome_sticker_file_id, wrap
from handlers.subjects import (
    return_to_subjects_hub_from_callback,
    send_subjects_hub,
)


router = Router()

# Ожидание текста ответа админа: ключ = telegram_id админа (не зависит от chat FSM).
_pending_support_replies: dict[int, dict] = {}


def first_start_guide() -> str:
    """Короткий онбординг при первом /start (после стикера приветствия)."""
    return pack_html(
        f"{wrap('💡')} <b>Всё, что нужно знать в StatusPro</b>\n\n"
        "<b>Статусы работ</b>\n"
        f"{wrap('🔴')} — не сделана\n"
        f"{wrap('🟡')} — сделана, но не сдана\n"
        f"{wrap('🟢')} — сдана\n\n"
        "Предметы и работы — ниже. Тап по работе: сменить статус, "
        "переименовать или удалить.\n\n"
        "Слева от поля ввода боковое меню:\n"
        "· <b>/start</b> — перезапуск бота\n"
        "· <b>/settings</b> — настройки, FAQ и поддержка\n"
        "· <b>/reset</b> — сброс всех данных\n\n"
        f"{wrap('❤️')} Приятного пользования"
    )


def get_faq_text() -> str:
    return pack_html(
        "❓ <b>Как пользоваться</b>\n\n"
        "<b>/start</b> — список предметов.\n"
        "Кнопка «➕ Добавить предмет» — новое название в чат.\n\n"
        "<b>Внутри предмета</b>\n"
        "· тап по работе — сменить статус, переименовать или удалить\n"
        "· «➕ Добавить работу» — новая работа\n\n"
        "<b>Статусы</b>\n"
        f"{wrap('🔴')} не сделана · "
        f"{wrap('🟡')} сделана, не сдана · "
        f"{wrap('🟢')} сдана\n\n"
        "<b>/settings</b> — помощь и сброс.\n"
        "<b>/reset</b> — сразу сброс всех данных."
    )


def _faq_reply_markup() -> InlineKeyboardMarkup:
    return InlineKeyboardMarkup(inline_keyboard=[
        [btn(text="💬 Написать в поддержку", callback_data="support_send_message")],
        [
            btn(text="◀️ Назад", callback_data="settings_menu"),
            btn(text="🔙 К предметам", callback_data="my_subjects"),
        ],
    ])


class SupportStates(StatesGroup):
    waiting_for_message = State()


class SupportReplyStates(StatesGroup):
    waiting_for_reply_text = State()


class SupportAdminReplyFilter(BaseFilter):
    """Текст в группе поддержки, когда админ в режиме ответа."""

    async def __call__(self, message: types.Message, state: FSMContext) -> bool:
        if not SUPPORT_GROUP_ID or not message.chat or message.chat.id != SUPPORT_GROUP_ID:
            return False
        if not message.text or not message.from_user:
            return False
        if message.from_user.id in _pending_support_replies:
            return True
        return await state.get_state() == SupportReplyStates.waiting_for_reply_text.state


def _extract_user_message_from_support_post(text: str | None) -> str:
    """Достать текст обращения из поста в группе поддержки."""
    if not text:
        return ""
    marker = "📝 <b>Сообщение:</b>"
    if marker not in text:
        # fallback без HTML
        plain = "📝 Сообщение:"
        if plain in text:
            marker = plain
        else:
            return ""
    part = text.split(marker, 1)[1]
    for stop in ("\n\n💡", "\n\n📎", "\n\n🖼", "\n\n🎬"):
        if stop in part:
            part = part.split(stop, 1)[0]
            break
    return part.strip()


@router.message(Command("start"))
async def cmd_start(message: types.Message, state: FSMContext):
    """/start — сразу хаб предметов."""
    await state.clear()

    welcome = welcome_sticker_file_id()
    if welcome:
        try:
            await message.answer_sticker(welcome)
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
        await message.answer(first_start_guide(), parse_mode="HTML")
        await asyncio.sleep(3)

    sent = await send_subjects_hub(message, message.from_user.id)
    if sent:
        await replace_main_menu_message(message.from_user.id, sent.chat.id, sent.message_id)


@router.callback_query(lambda c: c.data == "back_to_main")
async def back_to_main(callback: types.CallbackQuery, state: FSMContext):
    """Совместимость: «главное меню» = хаб предметов + стикер."""
    await state.clear()
    await return_to_subjects_hub_from_callback(
        callback,
        display_name=(callback.from_user.first_name or "").strip() or None,
    )
    await callback.answer()


# ==================== ПОДДЕРЖКА ====================

@router.callback_query(lambda c: c.data == "support_menu")
async def support_menu(callback: types.CallbackQuery, state: FSMContext):
    """Совместимость: старое меню поддержки → настройки."""
    await state.clear()
    from keyboards.inline import get_settings_keyboard
    from handlers.settings import settings_home_text
    await callback.message.edit_text(
        settings_home_text(),
        parse_mode="HTML",
        reply_markup=get_settings_keyboard(),
    )
    await callback.answer()


@router.callback_query(lambda c: c.data == "support_send_message")
async def support_send_message(callback: types.CallbackQuery, state: FSMContext):
    """Написать в поддержку."""
    await state.set_state(SupportStates.waiting_for_message)
    await callback.message.edit_text(
        pack_html(
            "💬 <b>Сообщение в поддержку</b>\n\n"
            "Опишите проблему одним сообщением — мы ответим здесь."
        ),
        parse_mode="HTML",
        reply_markup=InlineKeyboardMarkup(inline_keyboard=[
            [btn(text="❌ Отмена", callback_data="settings_menu")],
        ]),
    )
    await callback.answer()


@router.callback_query(lambda c: c.data == "support_contacts")
async def support_contacts(callback: types.CallbackQuery, state: FSMContext):
    """Контакт администратора."""
    await state.clear()
    await callback.message.edit_text(
        pack_html(
            "👤 <b>Контакт</b>\n\n"
            "Telegram: @codernonetype\n\n"
            "Или напишите через кнопку ниже — сообщение придёт в бот."
        ),
        reply_markup=InlineKeyboardMarkup(inline_keyboard=[
            [btn(text="💬 Написать в поддержку", callback_data="support_send_message")],
            [
                btn(text="◀️ Назад", callback_data="settings_menu"),
                btn(text="🔙 К предметам", callback_data="my_subjects"),
            ],
        ]),
        parse_mode="HTML",
    )
    await callback.answer()


@router.callback_query(lambda c: c.data in ("support_faq", "support_faq_2"))
async def support_faq(callback: types.CallbackQuery, state: FSMContext):
    """Краткая справка."""
    await state.clear()
    await callback.message.edit_text(
        get_faq_text(),
        parse_mode="HTML",
        reply_markup=_faq_reply_markup(),
    )
    await callback.answer()


@router.message(StateFilter(SupportStates.waiting_for_message))
async def support_receive_message(message: types.Message, state: FSMContext):
    """Получить сообщение от пользователя и переслать в группу поддержки"""
    
    user = message.from_user
    username = f"@{user.username}" if user.username else f"ID: {user.id}"
    user_link = f"tg://user?id={user.id}"
    body = message.text or message.caption or "📎 (файл/фото)"
    safe_body = html_escape(body)
    safe_username = html_escape(username)

    # Формируем сообщение для группы поддержки
    support_message = (
        f"🆘 <b>НОВОЕ ОБРАЩЕНИЕ</b>\n\n"
        f"👤 От: <a href='{user_link}'>{safe_username}</a>\n"
        f"🆔 ID: <code>{user.id}</code>\n"
        f"📅 Время: {datetime.now().strftime('%d.%m.%Y %H:%M:%S')}\n\n"
        f"📝 <b>Сообщение:</b>\n"
        f"{safe_body}"
    )
    
    # Клавиатура с кнопкой для ответа
    reply_keyboard = InlineKeyboardMarkup(inline_keyboard=[
        [btn(
            text="📨 Ответить пользователю", 
            callback_data=f"support_reply_{user.id}_{message.message_id}"
        )]
    ])

    def _caption_or_split(extra: str = "") -> tuple[str, str | None]:
        """Caption ≤1024; при переполнении — короткий caption + отдельный текст."""
        full = support_message + extra
        if len(full) <= 1000:
            return full, None
        short = (
            f"🆘 <b>НОВОЕ ОБРАЩЕНИЕ</b>\n"
            f"👤 <a href='{user_link}'>{safe_username}</a> · "
            f"<code>{user.id}</code>\n"
            f"📝 текст — в следующем сообщении"
            f"{extra}"
        )
        return short[:1000], full
    
    # Отправляем в группу поддержки
    try:
        if message.document:
            fname = html_escape(message.document.file_name or "файл")
            caption, overflow = _caption_or_split(f"\n\n📎 Файл: {fname}")
            await bot.send_document(
                SUPPORT_GROUP_ID,
                message.document.file_id,
                caption=caption,
                parse_mode="HTML",
                reply_markup=reply_keyboard if not overflow else None,
            )
            if overflow:
                await bot.send_message(
                    SUPPORT_GROUP_ID,
                    overflow + "\n\n💡 <i>Нажмите кнопку ниже, чтобы ответить</i>",
                    parse_mode="HTML",
                    reply_markup=reply_keyboard,
                    disable_web_page_preview=True,
                )
        elif message.photo:
            caption, overflow = _caption_or_split("\n\n🖼 Фото отправлено")
            await bot.send_photo(
                SUPPORT_GROUP_ID,
                message.photo[-1].file_id,
                caption=caption,
                parse_mode="HTML",
                reply_markup=reply_keyboard if not overflow else None,
            )
            if overflow:
                await bot.send_message(
                    SUPPORT_GROUP_ID,
                    overflow + "\n\n💡 <i>Нажмите кнопку ниже, чтобы ответить</i>",
                    parse_mode="HTML",
                    reply_markup=reply_keyboard,
                    disable_web_page_preview=True,
                )
        elif message.video:
            caption, overflow = _caption_or_split("\n\n🎬 Видео отправлено")
            await bot.send_video(
                SUPPORT_GROUP_ID,
                message.video.file_id,
                caption=caption,
                parse_mode="HTML",
                reply_markup=reply_keyboard if not overflow else None,
            )
            if overflow:
                await bot.send_message(
                    SUPPORT_GROUP_ID,
                    overflow + "\n\n💡 <i>Нажмите кнопку ниже, чтобы ответить</i>",
                    parse_mode="HTML",
                    reply_markup=reply_keyboard,
                    disable_web_page_preview=True,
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
        
        user_keyboard = InlineKeyboardMarkup(inline_keyboard=[
            [btn(text="💬 Написать ещё", callback_data="support_send_message")],
            [btn(text="🔙 К предметам", callback_data="my_subjects")],
        ])

        sent_ok = await message.answer(
            "✅ Сообщение отправлено. Ответим здесь.",
            reply_markup=user_keyboard,
        )
        await set_active_ui_message(
            message.from_user.id,
            sent_ok.chat.id,
            sent_ok.message_id,
            old_mode="strip",
        )
    except Exception as e:
        print(f"Ошибка при отправке в группу поддержки: {e}")
        await message.answer(
            "❌ Не удалось отправить. Попробуйте позже или напишите @codernonetype",
            reply_markup=InlineKeyboardMarkup(inline_keyboard=[
                [btn(text="🔙 К предметам", callback_data="my_subjects")],
            ]),
        )
    
    await state.clear()


@router.callback_query(lambda c: c.data and c.data.startswith("support_reply_"))
async def support_reply_button(callback: types.CallbackQuery, state: FSMContext):
    """Кнопка «Ответить пользователю» в группе поддержки."""
    if not SUPPORT_GROUP_ID or callback.message.chat.id != SUPPORT_GROUP_ID:
        await callback.answer(
            "❌ Эта кнопка работает только в группе поддержки", show_alert=True
        )
        return

    parts = callback.data.split("_")
    if len(parts) < 3:
        await callback.answer("Ошибка формата", show_alert=True)
        return
    user_id = int(parts[2])

    session = SessionLocal()
    user = session.query(User).filter_by(telegram_id=user_id).first()
    username = f"@{user.username}" if user and user.username else f"ID {user_id}"
    session.close()

    # plain text/caption — без HTML-разметки Telegram
    source = callback.message.text or callback.message.caption or ""
    if not source:
        source = callback.message.html_text or ""
    original_user_text = _extract_user_message_from_support_post(source)

    await state.update_data(
        reply_user_id=user_id,
        reply_username=username,
        original_user_text=original_user_text,
        group_ticket_message_id=callback.message.message_id,
    )
    await state.set_state(SupportReplyStates.waiting_for_reply_text)
    _pending_support_replies[callback.from_user.id] = {
        "reply_user_id": user_id,
        "reply_username": username,
        "original_user_text": original_user_text,
        "group_ticket_message_id": callback.message.message_id,
    }

    user_link = f"tg://user?id={user_id}"
    reply_prompt = (
        f"✏️ <b>Ответ пользователю</b>\n\n"
        f"👤 Пользователь: <a href='{user_link}'>{html_escape(username)}</a>\n\n"
    )
    if original_user_text:
        reply_prompt += (
            f"📝 <b>Сообщение пользователя:</b>\n"
            f"<blockquote>{html_escape(original_user_text[:500])}</blockquote>\n\n"
        )
    reply_prompt += "✏️ <b>Введите текст ответа</b> — он уйдёт пользователю."

    try:
        await callback.message.edit_reply_markup(
            reply_markup=InlineKeyboardMarkup(inline_keyboard=[
                [btn(text="✍️ Пишет ответ…", callback_data="already_replied")],
            ])
        )
    except Exception:
        pass

    await callback.message.reply(
        pack_html(reply_prompt),
        parse_mode="HTML",
        reply_markup=InlineKeyboardMarkup(inline_keyboard=[
            [btn(text="❌ Отмена", callback_data="cancel_reply")],
        ]),
        disable_web_page_preview=True,
    )
    await callback.answer()


@router.callback_query(lambda c: c.data == "cancel_reply")
async def cancel_reply(callback: types.CallbackQuery, state: FSMContext):
    """Отмена ответа: убрать промпт, вернуть кнопку «Ответить»."""
    data = await state.get_data()
    pending = _pending_support_replies.pop(callback.from_user.id, None) or {}
    ticket_id = data.get("group_ticket_message_id") or pending.get("group_ticket_message_id")
    user_id = data.get("reply_user_id") or pending.get("reply_user_id")
    await state.clear()

    if ticket_id and user_id and SUPPORT_GROUP_ID:
        try:
            await bot.edit_message_reply_markup(
                chat_id=SUPPORT_GROUP_ID,
                message_id=ticket_id,
                reply_markup=InlineKeyboardMarkup(inline_keyboard=[
                    [btn(
                        text="📨 Ответить пользователю",
                        callback_data=f"support_reply_{user_id}_0",
                    )],
                ]),
            )
        except Exception:
            pass

    try:
        await callback.message.delete()
    except Exception:
        try:
            await callback.message.edit_reply_markup(reply_markup=EMPTY_INLINE_KEYBOARD)
        except Exception:
            pass
    await callback.answer("Отменено")


@router.message(SupportAdminReplyFilter())
async def send_reply_to_user(message: types.Message, state: FSMContext):
    """Отправка ответа пользователю из группы поддержки."""
    if not SUPPORT_GROUP_ID:
        return

    admin_id = message.from_user.id if message.from_user else None
    if not admin_id:
        return

    data = _pending_support_replies.pop(admin_id, None)
    if not data:
        current = await state.get_state()
        if current != SupportReplyStates.waiting_for_reply_text.state:
            return
        data = await state.get_data()

    await state.clear()

    user_id = data.get("reply_user_id")
    username = data.get("reply_username") or f"ID {user_id}"
    original_user_text = (data.get("original_user_text") or "").strip()
    ticket_id = data.get("group_ticket_message_id")

    if not user_id:
        await message.answer(pack_html("❌ Ошибка: пользователь не найден"))
        return

    reply_text = (message.text or "").strip()
    if not reply_text:
        await message.answer(pack_html("❌ Нужен текстовый ответ."))
        return

    user_link = f"tg://user?id={user_id}"
    safe_reply = html_escape(reply_text)
    safe_original = html_escape(original_user_text) if original_user_text else ""

    user_body = "📨 <b>Ответ поддержки</b>\n\n"
    if safe_original:
        user_body += (
            f"📝 <b>Ваше сообщение:</b>\n"
            f"<blockquote>{safe_original[:500]}</blockquote>\n\n"
        )
    user_body += f"💬 <b>Ответ:</b>\n{safe_reply}"

    user_keyboard = InlineKeyboardMarkup(inline_keyboard=[
        [btn(text="🔙 К предметам", callback_data="my_subjects")],
    ])

    private_chat_id = int(user_id)
    # Снять кнопки с хаба/прошлого UI в личке пользователя
    await dismiss_active_ui_message(private_chat_id, private_chat_id, mode="strip")

    try:
        sent = await bot.send_message(
            private_chat_id,
            pack_html(user_body),
            parse_mode="HTML",
            reply_markup=user_keyboard,
        )
        await set_active_ui_message(
            private_chat_id,
            sent.chat.id,
            sent.message_id,
            old_mode="strip",
        )
    except Exception as e:
        await message.answer(pack_html(f"❌ Ошибка при отправке: {html_escape(str(e))}"))
        return

    confirm = (
        f"✅ <b>Ответ отправлен</b>\n\n"
        f"👤 Пользователь: <a href='{user_link}'>{html_escape(username)}</a>\n\n"
    )
    if safe_original:
        confirm += (
            f"📝 <b>Сообщение пользователя:</b>\n"
            f"<blockquote>{safe_original[:500]}</blockquote>\n\n"
        )
    confirm += f"💬 <b>Ваш ответ:</b>\n{safe_reply}"

    await message.answer(
        pack_html(confirm),
        parse_mode="HTML",
        disable_web_page_preview=True,
    )

    if ticket_id and SUPPORT_GROUP_ID:
        try:
            await bot.edit_message_reply_markup(
                chat_id=SUPPORT_GROUP_ID,
                message_id=ticket_id,
                reply_markup=InlineKeyboardMarkup(inline_keyboard=[
                    [btn(text="✅ Отвечено", callback_data="already_replied")],
                ]),
            )
        except Exception:
            pass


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
    if current_state == SupportReplyStates.waiting_for_reply_text.state:
        await state.clear()
        await message.answer(pack_html("❌ Ответ пользователю отменён."))
        return
    if current_state == SupportStates.waiting_for_message.state:
        await state.clear()
        await message.answer(pack_html("❌ Отправка сообщения отменена."))
        sent = await send_subjects_hub(message, message.from_user.id)
        if sent:
            await replace_main_menu_message(
                message.from_user.id, sent.chat.id, sent.message_id
            )
    else:
        await message.answer("Нет активной операции для отмены.")


@router.message(StateFilter(None))
async def idle_outside_flow_hints_hub(message: types.Message):
    """Вне FSM в личке — подсказка и хаб предметов."""
    if message.chat.type != "private":
        return
    if SUPPORT_GROUP_ID and message.chat.id == SUPPORT_GROUP_ID:
        return
    if message.text and message.text.startswith("/"):
        return

    uid = message.from_user.id

    if message.pinned_message is not None:
        hint = pack_html(
            "Список предметов обновлён. Выберите дисциплину ниже или /start."
        )
    else:
        hint = pack_html(
            "Сейчас нет активного шага для такого ввода. "
            "Выберите предмет ниже, /settings или /start."
        )
    await message.answer(hint)
    sent = await send_subjects_hub(message, uid)
    if sent:
        await replace_main_menu_message(uid, sent.chat.id, sent.message_id)


@router.callback_query(lambda c: c.data in ("ignore", "already_replied"))
async def noop_callback(callback: types.CallbackQuery):
    """Служебные кнопки пагинации / статуса ответа — только снять спиннер."""
    if callback.data == "already_replied":
        await callback.answer("Уже обработано")
    else:
        await callback.answer()
