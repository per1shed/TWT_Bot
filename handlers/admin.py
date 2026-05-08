import time
import asyncio
import os
from aiogram import Router, types
from aiogram.filters import Command
from aiogram.fsm.context import FSMContext
from aiogram.fsm.state import State, StatesGroup
from aiogram.types import InlineKeyboardMarkup, InlineKeyboardButton
from datetime import datetime
from models import SessionLocal, User, Subject, Task, Team, TeamTask
from config import ADMIN_IDS, DATABASE_PATH
import logging
from bot import bot

router = Router()

# Проверка прав администратора
def is_admin(user_id: int) -> bool:
    return user_id in ADMIN_IDS

# Время запуска (будет установлено из main.py)
start_time = time.time()

# Состояния для рассылки
class BroadcastStates(StatesGroup):
    waiting_for_message = State()
    waiting_for_user_id = State()


# ==================== ГЛАВНОЕ МЕНЮ АДМИНА ====================

def get_admin_main_keyboard():
    return InlineKeyboardMarkup(inline_keyboard=[
        [InlineKeyboardButton(text="📊 Статистика", callback_data="admin_stats")],
        [InlineKeyboardButton(text="👥 Пользователи", callback_data="admin_users")],
        [InlineKeyboardButton(text="📋 Логи ошибок", callback_data="admin_errors")],
        [InlineKeyboardButton(text="💻 Системная информация", callback_data="admin_system")],
        [InlineKeyboardButton(text="📢 Рассылка", callback_data="admin_broadcast")],
        [InlineKeyboardButton(text="🏠 Главное меню", callback_data="back_to_main")]
    ])


def get_simple_users_keyboard(page: int = 0, total_pages: int = 1):
    """Простая клавиатура для списка пользователей (без блокировки)"""
    buttons = []
    nav_buttons = []
    if page > 0:
        nav_buttons.append(InlineKeyboardButton(text="◀️", callback_data=f"admin_users_page_{page-1}"))
    nav_buttons.append(InlineKeyboardButton(text=f"{page+1}/{total_pages}", callback_data="ignore"))
    if page < total_pages - 1:
        nav_buttons.append(InlineKeyboardButton(text="▶️", callback_data=f"admin_users_page_{page+1}"))
    if nav_buttons:
        buttons.append(nav_buttons)
    buttons.append([InlineKeyboardButton(text="◀️ Назад", callback_data="admin_menu")])
    buttons.append([InlineKeyboardButton(text="🏠 Главное меню", callback_data="back_to_main")])
    return InlineKeyboardMarkup(inline_keyboard=buttons)


def get_admin_users_keyboard(users, page: int = 0, total_pages: int = 1):
    """Клавиатура со списком пользователей (одна кнопка на пользователя)"""
    buttons = []
    
    for user in users:
        status_emoji = "🔴" if user.is_blocked else "🟢"
        username = user.username or f"id{user.telegram_id}"
        buttons.append([InlineKeyboardButton(
            text=f"{status_emoji} {username}",
            callback_data=f"user_actions_{user.telegram_id}"
        )])
    
    # Пагинация
    nav_buttons = []
    if page > 0:
        nav_buttons.append(InlineKeyboardButton(text="◀️ Пред.", callback_data=f"admin_users_page_{page-1}"))
    nav_buttons.append(InlineKeyboardButton(text=f"{page+1}/{total_pages}", callback_data="ignore"))
    if page < total_pages - 1:
        nav_buttons.append(InlineKeyboardButton(text="След. ▶️", callback_data=f"admin_users_page_{page+1}"))
    if nav_buttons:
        buttons.append(nav_buttons)
    
    buttons.append([InlineKeyboardButton(text="◀️ Назад", callback_data="admin_menu")])
    buttons.append([InlineKeyboardButton(text="🏠 Главное меню", callback_data="back_to_main")])
    
    return InlineKeyboardMarkup(inline_keyboard=buttons)


# ==================== ОСНОВНЫЕ ОБРАБОТЧИКИ ====================

@router.message(Command("admin"))
async def admin_command(message: types.Message):
    """Команда /admin - вход в админ-панель"""
    if not is_admin(message.from_user.id):
        await message.answer("⛔ У вас нет доступа к админ-панели!")
        return
    
    await message.answer(
        "👑 Админ-панель\n\nВыберите действие:",
        reply_markup=get_admin_main_keyboard()
    )


@router.callback_query(lambda c: c.data == "admin_menu")
async def admin_menu(callback: types.CallbackQuery):
    """Возврат в главное меню админа"""
    if not is_admin(callback.from_user.id):
        await callback.answer("⛔ Нет доступа!", show_alert=True)
        return
    
    await callback.message.edit_text(
        "👑 Админ-панель\n\nВыберите действие:",
        reply_markup=get_admin_main_keyboard()
    )
    await callback.answer()


@router.callback_query(lambda c: c.data == "admin_users")
async def admin_users(callback: types.CallbackQuery):
    """Список пользователей"""
    if not is_admin(callback.from_user.id):
        await callback.answer("⛔ Нет доступа!", show_alert=True)
        return
    
    await show_users_page(callback.message, 0)


async def show_users_page(message: types.Message, page: int):
    """Показать страницу со списком пользователей"""
    session = SessionLocal()
    per_page = 10
    users = session.query(User).offset(page * per_page).limit(per_page).all()
    total_users = session.query(User).count()
    total_pages = (total_users + per_page - 1) // per_page if total_users > 0 else 1
    
    if not users:
        await message.edit_text("👥 Пользователи не найдены", reply_markup=get_simple_users_keyboard(page, total_pages))
        session.close()
        return
    
    text = "👥 СПИСОК ПОЛЬЗОВАТЕЛЕЙ:\n\n"
    for i, user in enumerate(users, start=page * per_page + 1):
        status_emoji = "🔴" if user.is_blocked else "🟢"
        status_text = "ЗАБЛОКИРОВАН" if user.is_blocked else "активен"
        username = f"@{user.username}" if user.username else f"ID: {user.telegram_id}"
        tasks_count = session.query(Task).filter_by(user_id=user.id).count()
        text += f"{i}. {status_emoji} {username}\n   📝 Работ: {tasks_count} | {status_text}\n"
    
    session.close()
    await message.edit_text(text, reply_markup=get_admin_users_keyboard(users, page, total_pages))


@router.callback_query(lambda c: c.data.startswith("admin_users_page_"))
async def admin_users_page(callback: types.CallbackQuery):
    """Пагинация списка пользователей"""
    if not is_admin(callback.from_user.id):
        await callback.answer("⛔ Нет доступа!", show_alert=True)
        return
    
    page = int(callback.data.split("_")[3])
    await show_users_page(callback.message, page)
    await callback.answer()


@router.callback_query(lambda c: c.data.startswith("user_actions_"))
async def user_actions_menu(callback: types.CallbackQuery):
    """Показать меню действий с пользователем (блокировка/разблокировка)"""
    if not is_admin(callback.from_user.id):
        await callback.answer("⛔ Нет доступа!", show_alert=True)
        return
    
    user_id = int(callback.data.split("_")[2])
    
    session = SessionLocal()
    user = session.query(User).filter_by(telegram_id=user_id).first()
    
    if not user:
        await callback.answer("Пользователь не найден", show_alert=True)
        session.close()
        return
    
    username = f"@{user.username}" if user.username else f"ID: {user.telegram_id}"
    status_emoji = "🔴" if user.is_blocked else "🟢"
    status_text = "Заблокирован" if user.is_blocked else "Активен"
    
    # Кнопка действия
    if user.is_blocked:
        action_button = InlineKeyboardButton(text="🟢 Разблокировать", callback_data=f"unblock_user_{user_id}")
    else:
        action_button = InlineKeyboardButton(text="🔴 Заблокировать", callback_data=f"block_user_{user_id}")
    
    keyboard = InlineKeyboardMarkup(inline_keyboard=[
        [action_button],
        [InlineKeyboardButton(text="◀️ Назад к списку", callback_data="admin_users")]
    ])
    
    await callback.message.edit_text(
        f"👤 ПОЛЬЗОВАТЕЛЬ: {status_emoji} {username}\n\n"
        f"📊 Статус: {status_text}\n"
        f"🆔 ID: {user.telegram_id}\n"
        f"📝 Работ: {len(user.tasks)}\n"
        f"👥 Бригад: {len(user.teams)}\n\n"
        f"Что хотите сделать?",
        reply_markup=keyboard
    )
    await callback.answer()
    session.close()


@router.callback_query(lambda c: c.data.startswith("block_user_"))
async def block_user(callback: types.CallbackQuery):
    """Заблокировать пользователя"""
    if not is_admin(callback.from_user.id):
        await callback.answer("⛔ Нет доступа!", show_alert=True)
        return
    
    user_id = int(callback.data.split("_")[2])
    session = SessionLocal()
    user = session.query(User).filter_by(telegram_id=user_id).first()
    
    if user:
        user.is_blocked = True
        session.commit()
        await callback.answer(f"✅ Пользователь {user_id} заблокирован", show_alert=True)
        
        try:
            await bot.send_message(user_id, "⛔ Ваш аккаунт был заблокирован администратором.")
        except:
            pass
    session.close()
    
    # Возвращаемся к списку пользователей
    await show_users_page(callback.message, 0)


@router.callback_query(lambda c: c.data.startswith("unblock_user_"))
async def unblock_user(callback: types.CallbackQuery):
    """Разблокировать пользователя"""
    if not is_admin(callback.from_user.id):
        await callback.answer("⛔ Нет доступа!", show_alert=True)
        return
    
    user_id = int(callback.data.split("_")[2])
    session = SessionLocal()
    user = session.query(User).filter_by(telegram_id=user_id).first()
    
    if user:
        user.is_blocked = False
        session.commit()
        await callback.answer(f"✅ Пользователь {user_id} разблокирован", show_alert=True)
        
        try:
            await bot.send_message(user_id, "✅ Ваш аккаунт был разблокирован.")
        except:
            pass
    session.close()
    
    # Возвращаемся к списку пользователей
    await show_users_page(callback.message, 0)


# ==================== ОСТАЛЬНЫЕ ФУНКЦИИ АДМИНКИ ====================

@router.callback_query(lambda c: c.data == "admin_stats")
async def admin_stats(callback: types.CallbackQuery):
    """Статистика бота"""
    if not is_admin(callback.from_user.id):
        await callback.answer("⛔ Нет доступа!", show_alert=True)
        return
    
    session = SessionLocal()
    total_users = session.query(User).count()
    blocked_users = session.query(User).filter_by(is_blocked=True).count()
    total_subjects = session.query(Subject).count()
    total_tasks = session.query(Task).count()
    total_team_tasks = session.query(TeamTask).count()
    total_teams = session.query(Team).count()
    session.close()
    
    text = f"📊 СТАТИСТИКА БОТА\n\n"
    text += f"👥 Всего пользователей: {total_users}\n"
    text += f"🔴 Заблокировано: {blocked_users}\n"
    text += f"🟢 Активных: {total_users - blocked_users}\n"
    text += f"📚 Предметов: {total_subjects}\n"
    text += f"📝 Индивидуальных работ: {total_tasks}\n"
    text += f"👥 Командных работ: {total_team_tasks}\n"
    text += f"🏢 Бригад: {total_teams}"
    
    await callback.message.edit_text(
        text,
        reply_markup=InlineKeyboardMarkup(inline_keyboard=[
            [InlineKeyboardButton(text="◀️ Назад", callback_data="admin_menu")]
        ])
    )
    await callback.answer()


@router.callback_query(lambda c: c.data == "admin_errors")
async def admin_errors(callback: types.CallbackQuery):
    """Показать последние ошибки в понятном формате с кнопкой очистки"""
    if not is_admin(callback.from_user.id):
        await callback.answer("⛔ Нет доступа!", show_alert=True)
        return
    
    log_file = "bot.log"
    
    if not os.path.exists(log_file):
        await callback.message.edit_text(
            "📋 Логи ошибок\n\nФайл логов не найден.",
            reply_markup=InlineKeyboardMarkup(inline_keyboard=[
                [InlineKeyboardButton(text="◀️ Назад", callback_data="admin_menu")]
            ])
        )
        await callback.answer()
        return
    
    try:
        with open(log_file, 'r', encoding='utf-8') as f:
            lines = f.readlines()
            # Берём последние 30 строк с ошибками
            error_lines = [line for line in lines if 'ERROR' in line or 'Exception' in line]
            last_errors = error_lines[-20:] if error_lines else ["Нет ошибок"]
        
        # Преобразуем технические ошибки в понятные
        friendly_errors = []
        for error in last_errors:
            friendly = get_user_friendly_error_from_text(error)
            friendly_errors.append(friendly)
        
        text = "📋 ПОСЛЕДНИЕ ОШИБКИ:\n\n" + "\n".join(friendly_errors)
        
        # Клавиатура с кнопкой очистки
        keyboard = InlineKeyboardMarkup(inline_keyboard=[
            [InlineKeyboardButton(text="🔄 Обновить", callback_data="admin_errors")],
            [InlineKeyboardButton(text="🗑 Очистить логи", callback_data="admin_clear_logs")],
            [InlineKeyboardButton(text="◀️ Назад", callback_data="admin_menu")]
        ])
        
        # Проверяем, изменилось ли сообщение
        if callback.message.text != text:
            await callback.message.edit_text(
                text[:4000],
                reply_markup=keyboard
            )
        else:
            await callback.answer("✅ Логи не изменились")
    except Exception as e:
        if "message is not modified" not in str(e):
            await callback.message.edit_text(
                f"❌ Ошибка при чтении логов: {e}",
                reply_markup=InlineKeyboardMarkup(inline_keyboard=[
                    [InlineKeyboardButton(text="◀️ Назад", callback_data="admin_menu")]
                ])
            )
    await callback.answer()


def get_user_friendly_error_from_text(error_line: str) -> str:
    """Преобразует строку лога в понятное сообщение"""
    error_lower = error_line.lower()
    
    # Сетевые ошибки
    if "timeout" in error_lower or "timed out" in error_lower:
        return "⏰ Ошибка: превышено время ожидания. Проверьте интернет."
    
    if "connection" in error_lower or "connect" in error_lower:
        return "🌐 Ошибка: проблема с интернет-соединением."
    
    if "ssl" in error_lower:
        return "🔒 Ошибка: проблема с безопасным соединением. Попробуйте VPN."
    
    # Ошибки базы данных
    if "database" in error_lower or "sqlite" in error_lower:
        return "💾 Ошибка базы данных. Требуется вмешательство администратора."
    
    if "integrity" in error_lower:
        return "📚 Ошибка: такие данные уже существуют."
    
    if "not null constraint" in error_lower:
        return "📝 Ошибка: не заполнено обязательное поле."
    
    # Ошибки пользователя
    if "not found" in error_lower:
        return "🔍 Ошибка: данные не найдены."
    
    if "permission" in error_lower or "access" in error_lower:
        return "🚫 Ошибка: недостаточно прав."
    
    # Ошибки Telegram
    if "bot was blocked" in error_lower:
        return "🚫 Ошибка: пользователь заблокировал бота."
    
    if "chat not found" in error_lower:
        return "💬 Ошибка: чат не найден. Пользователь мог удалить бота."
    
    if "message to delete not found" in error_lower:
        return "🗑 Ошибка: сообщение уже удалено."
    
    if "query is too old" in error_lower:
        return "⏳ Ошибка: кнопка устарела. Обновите действие."
    
    # Если ошибка не распознана, показываем оригинал, но обрезаем
    if len(error_line) > 150:
        return error_line[:150] + "..."
    
    return error_line.strip()


@router.callback_query(lambda c: c.data == "admin_system")
async def admin_system(callback: types.CallbackQuery):
    """Системная информация"""
    if not is_admin(callback.from_user.id):
        await callback.answer("⛔ Нет доступа!", show_alert=True)
        return
    
    uptime_seconds = int(time.time() - start_time)
    uptime_days = uptime_seconds // 86400
    uptime_hours = (uptime_seconds % 86400) // 3600
    uptime_minutes = (uptime_seconds % 3600) // 60
    
    db_size = os.path.getsize(DATABASE_PATH) if os.path.exists(DATABASE_PATH) else 0
    db_size_mb = db_size / (1024 * 1024)
    
    text = f"💻 СИСТЕМНАЯ ИНФОРМАЦИЯ\n\n"
    text += f"⏰ Uptime: {uptime_days}д {uptime_hours}ч {uptime_minutes}м\n"
    text += f"💾 База данных: {db_size_mb:.2f} MB\n"
    text += f"👑 Администраторов: {len(ADMIN_IDS)}\n"
    text += f"🔧 Режим: Рабочий"
    
    await callback.message.edit_text(
        text,
        reply_markup=InlineKeyboardMarkup(inline_keyboard=[
            [InlineKeyboardButton(text="◀️ Назад", callback_data="admin_menu")]
        ])
    )
    await callback.answer()


# ==================== РАССЫЛКА ====================

@router.callback_query(lambda c: c.data == "admin_broadcast")
async def admin_broadcast(callback: types.CallbackQuery):
    """Меню рассылки"""
    if not is_admin(callback.from_user.id):
        await callback.answer("⛔ Нет доступа!", show_alert=True)
        return
    
    await callback.message.edit_text(
        "📢 РАССЫЛКА\n\nВыберите тип рассылки:",
        reply_markup=InlineKeyboardMarkup(inline_keyboard=[
            [InlineKeyboardButton(text="📨 Всем пользователям", callback_data="admin_broadcast_all")],
            [InlineKeyboardButton(text="👤 Конкретному пользователю", callback_data="admin_broadcast_select_user")],
            [InlineKeyboardButton(text="◀️ Назад", callback_data="admin_menu")]
        ])
    )
    await callback.answer()


def get_select_user_keyboard(page: int = 0, total_pages: int = 1):
    """Клавиатура выбора пользователя для рассылки с пагинацией"""
    from models import SessionLocal, User
    buttons = []
    session = SessionLocal()
    per_page = 5
    users = session.query(User).offset(page * per_page).limit(per_page).all()
    
    for user in users:
        username = f"@{user.username}" if user.username else f"ID:{user.telegram_id}"
        status = "🔴" if user.is_blocked else "🟢"
        buttons.append([InlineKeyboardButton(text=f"{status} {username}", callback_data=f"admin_broadcast_select_user_{user.telegram_id}")])
    
    session.close()
    
    # Пагинация
    nav_buttons = []
    if page > 0:
        nav_buttons.append(InlineKeyboardButton(text="◀️ Пред.", callback_data=f"admin_select_user_page_{page-1}"))
    nav_buttons.append(InlineKeyboardButton(text=f"{page+1}/{total_pages}", callback_data="ignore"))
    if page < total_pages - 1:
        nav_buttons.append(InlineKeyboardButton(text="След. ▶️", callback_data=f"admin_select_user_page_{page+1}"))
    
    if nav_buttons:
        buttons.append(nav_buttons)
    
    buttons.append([InlineKeyboardButton(text="✏️ Ввести ID вручную", callback_data="admin_broadcast_manual_id")])
    buttons.append([InlineKeyboardButton(text="◀️ Назад", callback_data="admin_broadcast")])
    buttons.append([InlineKeyboardButton(text="🏠 Главное меню", callback_data="back_to_main")])
    
    return InlineKeyboardMarkup(inline_keyboard=buttons)


def get_cancel_keyboard():
    """Клавиатура отмены рассылки"""
    return InlineKeyboardMarkup(inline_keyboard=[
        [InlineKeyboardButton(text="❌ Отменить рассылку", callback_data="admin_broadcast_cancel")]
    ])


@router.callback_query(lambda c: c.data == "admin_broadcast_select_user")
async def broadcast_select_user_start(callback: types.CallbackQuery):
    """Начало выбора пользователя для рассылки"""
    if not is_admin(callback.from_user.id):
        await callback.answer("⛔ Нет доступа!", show_alert=True)
        return
    
    session = SessionLocal()
    total_users = session.query(User).count()
    per_page = 5
    total_pages = (total_users + per_page - 1) // per_page if total_users > 0 else 1
    session.close()
    
    if total_users == 0:
        await callback.message.edit_text(
            "👤 Нет зарегистрированных пользователей.",
            reply_markup=InlineKeyboardMarkup(inline_keyboard=[
                [InlineKeyboardButton(text="◀️ Назад", callback_data="admin_broadcast")]
            ])
        )
        await callback.answer()
        return
    
    await callback.message.edit_text(
        "👤 Выберите пользователя для рассылки:",
        reply_markup=get_select_user_keyboard(0, total_pages)
    )
    await callback.answer()


@router.callback_query(lambda c: c.data.startswith("admin_select_user_page_"))
async def broadcast_users_page(callback: types.CallbackQuery):
    """Пагинация списка пользователей для выбора"""
    print(f"DEBUG: callback.data = '{callback.data}'")
    print(f"DEBUG: split result = {callback.data.split('_')}")
    
    if not is_admin(callback.from_user.id):
        await callback.answer("⛔ Нет доступа!", show_alert=True)
        return
    
    parts = callback.data.split("_")
    print(f"DEBUG: parts = {parts}")
    print(f"DEBUG: last part = '{parts[-1]}'")
    
    try:
        page = int(parts[-1])
        print(f"DEBUG: page = {page}")
    except (IndexError, ValueError) as e:
        print(f"DEBUG: Ошибка - {e}")
        await callback.answer("Ошибка: неверный формат страницы", show_alert=True)
        return
    
    session = SessionLocal()
    total_users = session.query(User).count()
    per_page = 5
    total_pages = (total_users + per_page - 1) // per_page if total_users > 0 else 1
    session.close()
    
    await callback.message.edit_text(
        "👤 Выберите пользователя для рассылки:",
        reply_markup=get_select_user_keyboard(page, total_pages)
    )
    await callback.answer()
@router.callback_query(lambda c: c.data.startswith("admin_broadcast_select_user_"))
async def broadcast_user_selected(callback: types.CallbackQuery, state: FSMContext):
    """Пользователь выбран из списка"""
    if not is_admin(callback.from_user.id):
        await callback.answer("⛔ Нет доступа!", show_alert=True)
        return
    
    user_id = int(callback.data.split("_")[4])
    
    session = SessionLocal()
    user = session.query(User).filter_by(telegram_id=user_id).first()
    username = f"@{user.username}" if user and user.username else f"ID: {user_id}"
    session.close()
    
    await state.update_data(target_user_id=user_id)
    await state.set_state(BroadcastStates.waiting_for_message)
    
    await callback.message.edit_text(
        f"👤 Выбран пользователь: {username}\n\n"
        f"📝 Введите сообщение для отправки:\n\n"
        f"Поддерживается любой формат (текст, фото, видео и т.д.)",
        reply_markup=get_cancel_keyboard()
    )
    await callback.answer()


@router.callback_query(lambda c: c.data == "admin_broadcast_manual_id")
async def broadcast_manual_id(callback: types.CallbackQuery, state: FSMContext):
    """Ручной ввод ID пользователя"""
    if not is_admin(callback.from_user.id):
        await callback.answer("⛔ Нет доступа!", show_alert=True)
        return
    
    await callback.message.edit_text(
        "✏️ Введите Telegram ID пользователя:\n\n"
        "Например: 123456789",
        reply_markup=get_cancel_keyboard()
    )
    await state.set_state(BroadcastStates.waiting_for_user_id)
    await callback.answer()


@router.message(BroadcastStates.waiting_for_user_id)
async def broadcast_user_get_id(message: types.Message, state: FSMContext):
    """Получение ID пользователя (ручной ввод)"""
    if not is_admin(message.from_user.id):
        await message.answer("⛔ Нет доступа!")
        return
    
    if message.text == "/cancel":
        await state.clear()
        await message.answer(
            "❌ Рассылка отменена!",
            reply_markup=InlineKeyboardMarkup(inline_keyboard=[
                [InlineKeyboardButton(text="◀️ Назад", callback_data="admin_menu")]
            ])
        )
        return
    
    try:
        user_id = int(message.text.strip())
        
        session = SessionLocal()
        user = session.query(User).filter_by(telegram_id=user_id).first()
        session.close()
        
        if not user:
            await message.answer(
                f"❌ Пользователь с ID {user_id} не найден!",
                reply_markup=InlineKeyboardMarkup(inline_keyboard=[
                    [InlineKeyboardButton(text="◀️ К выбору пользователя", callback_data="admin_broadcast_select_user")]
                ])
            )
            return
        
        await state.update_data(target_user_id=user_id)
        await state.set_state(BroadcastStates.waiting_for_message)
        
        username = f"@{user.username}" if user.username else f"ID: {user_id}"
        await message.answer(
            f"👤 Выбран пользователь: {username}\n\n"
            f"📝 Введите сообщение для отправки:",
            reply_markup=get_cancel_keyboard()
        )
    except ValueError:
        await message.answer(
            "❌ Неверный ID! Введите число.",
            reply_markup=get_cancel_keyboard()
        )


@router.callback_query(lambda c: c.data == "admin_broadcast_all")
async def broadcast_all_start(callback: types.CallbackQuery, state: FSMContext):
    """Начало рассылки всем пользователям"""
    if not is_admin(callback.from_user.id):
        await callback.answer("⛔ Нет доступа!", show_alert=True)
        return
    
    await state.set_state(BroadcastStates.waiting_for_message)
    
    await callback.message.edit_text(
        "📢 РАССЫЛКА ВСЕМ ПОЛЬЗОВАТЕЛЯМ\n\n"
        "Отправьте сообщение для рассылки.\n\n"
        "Поддерживается любой формат (текст, фото, видео и т.д.)",
        reply_markup=get_cancel_keyboard()
    )
    await callback.answer()


@router.message(BroadcastStates.waiting_for_message)
async def broadcast_send(message: types.Message, state: FSMContext):
    """Отправка сообщения (всем или конкретному пользователю)"""
    if not is_admin(message.from_user.id):
        await message.answer("⛔ Нет доступа!")
        return
    
    if message.text == "/cancel":
        await state.clear()
        await message.answer(
            "❌ Рассылка отменена!",
            reply_markup=InlineKeyboardMarkup(inline_keyboard=[
                [InlineKeyboardButton(text="◀️ Назад", callback_data="admin_menu")]
            ])
        )
        return
    
    data = await state.get_data()
    target_user_id = data.get("target_user_id")
    
    # Клавиатура с главным меню для всех получателей
    user_keyboard = InlineKeyboardMarkup(inline_keyboard=[
        [InlineKeyboardButton(text="🏠 Главное меню", callback_data="back_to_main")]
    ])
    
    if target_user_id:
        # Рассылка одному пользователю
        try:
            await bot.copy_message(
                chat_id=target_user_id,
                from_chat_id=message.chat.id,
                message_id=message.message_id,
                reply_markup=user_keyboard
            )
            
            session = SessionLocal()
            user = session.query(User).filter_by(telegram_id=target_user_id).first()
            username = f"@{user.username}" if user and user.username else f"ID: {target_user_id}"
            session.close()
            
            await message.answer(
                f"✅ Сообщение отправлено пользователю {username}!",
                reply_markup=InlineKeyboardMarkup(inline_keyboard=[
                    [InlineKeyboardButton(text="◀️ Назад", callback_data="admin_menu")]
                ])
            )
        except Exception as e:
            await message.answer(
                f"❌ Ошибка при отправке: {e}",
                reply_markup=InlineKeyboardMarkup(inline_keyboard=[
                    [InlineKeyboardButton(text="◀️ Назад", callback_data="admin_menu")]
                ])
            )
    else:
        # Рассылка всем пользователям (только незаблокированным)
        status_msg = await message.answer("🔄 Начинаю рассылку...")
        
        session = SessionLocal()
        users = session.query(User).filter_by(is_blocked=False).all()
        total = len(users)
        success = 0
        failed = 0
        
        for user in users:
            try:
                await bot.copy_message(
                    chat_id=user.telegram_id,
                    from_chat_id=message.chat.id,
                    message_id=message.message_id,
                    reply_markup=user_keyboard
                )
                success += 1
            except Exception:
                failed += 1
            await asyncio.sleep(0.05)
        
        session.close()
        
        await status_msg.edit_text(
            f"✅ РАССЫЛКА ЗАВЕРШЕНА!\n\n"
            f"📨 Отправлено: {success}\n"
            f"❌ Ошибок: {failed}\n"
            f"👥 Всего пользователей: {total}",
            reply_markup=InlineKeyboardMarkup(inline_keyboard=[
                [InlineKeyboardButton(text="◀️ Назад", callback_data="admin_menu")]
            ])
        )
    
    await state.clear()


@router.callback_query(lambda c: c.data == "admin_broadcast_cancel")
async def cancel_broadcast_callback(callback: types.CallbackQuery, state: FSMContext):
    """Отмена рассылки по кнопке"""
    if not is_admin(callback.from_user.id):
        await callback.answer("⛔ Нет доступа!", show_alert=True)
        return
    
    await state.clear()
    await callback.message.edit_text(
        "❌ Рассылка отменена!",
        reply_markup=InlineKeyboardMarkup(inline_keyboard=[
            [InlineKeyboardButton(text="◀️ Назад", callback_data="admin_menu")]
        ])
    )
    await callback.answer()


@router.message(Command("cancel"))
async def cancel_command(message: types.Message, state: FSMContext):
    """Отмена любой операции"""
    current_state = await state.get_state()
    if current_state:
        await state.clear()
        await message.answer(
            "❌ Операция отменена!",
            reply_markup=InlineKeyboardMarkup(inline_keyboard=[
                [InlineKeyboardButton(text="◀️ Назад", callback_data="admin_menu")]
            ])
        )
    else:
        await message.answer("Нет активной операции для отмены.")


@router.callback_query(lambda c: c.data == "admin_clear_logs")
async def admin_clear_logs(callback: types.CallbackQuery):
    """Очистить файл логов (только для админов)"""
    if not is_admin(callback.from_user.id):
        await callback.answer("⛔ Нет доступа!", show_alert=True)
        return
    
    log_file = "bot.log"
    
    if not os.path.exists(log_file):
        await callback.answer("❌ Файл логов не найден", show_alert=True)
        return
    
    try:
        # Очищаем файл
        with open(log_file, 'w', encoding='utf-8') as f:
            f.write("")  # Пустой файл
        
        # Добавляем запись о очистке
        with open(log_file, 'w', encoding='utf-8') as f:
            f.write(f"{datetime.now().strftime('%Y-%m-%d %H:%M:%S')} - admin - INFO - Логи очищены администратором\n")
        
        # Показываем сообщение об очистке
        await callback.message.edit_text(
            "📋 Логи ошибок\n\n✅ Логи успешно очищены!",
            reply_markup=InlineKeyboardMarkup(inline_keyboard=[
                [InlineKeyboardButton(text="🔄 Обновить", callback_data="admin_errors")],
                [InlineKeyboardButton(text="◀️ Назад", callback_data="admin_menu")]
            ])
        )
        await callback.answer()
    except Exception as e:
        await callback.answer(f"❌ Ошибка при очистке: {e}", show_alert=True)
