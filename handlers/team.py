from aiogram import Router, types
from aiogram.fsm.context import FSMContext
from aiogram.fsm.state import State, StatesGroup
from aiogram.types import InlineKeyboardMarkup, InlineKeyboardButton
from models import SessionLocal, User, Team, Subject, TeamTask
from datetime import datetime, timedelta
from keyboards.inline import get_date_calendar_keyboard, get_time_keyboard, get_team_task_status_keyboard
import secrets
import string

router = Router()

class TeamStates(StatesGroup):
    waiting_for_team_name = State()
    waiting_for_invite_code = State()
    waiting_for_task_name = State()
    waiting_for_task_category = State()
    waiting_for_deadline_date = State()
    waiting_for_deadline_time = State()
    waiting_for_remind_time = State()

def generate_invite_code():
    alphabet = string.ascii_uppercase + string.digits
    return ''.join(secrets.choice(alphabet) for _ in range(16))

# Единое соответствие статусов (синхронизировано с keyboards/inline.py)
STATUS_CONFIG = {
    "not_done": {"emoji": "❌", "text": "Не выполнена", "callback_key": "not_done"},
    "done_not_submitted": {"emoji": "✅⏳", "text": "Выполнена, но не сдана", "callback_key": "done_not_submitted"},
    "need_redo": {"emoji": "🔄", "text": "Нужно переделать", "callback_key": "need_redo"},
    "submitted": {"emoji": "🎉", "text": "Сдана", "callback_key": "submitted"}
}

STATUS_EMOJI = {k: v["emoji"] for k, v in STATUS_CONFIG.items()}
STATUS_TEXT = {k: v["text"] for k, v in STATUS_CONFIG.items()}

# Прямое соответствие - ключ из кнопки = внутренний статус
STATUS_BY_CALLBACK = {
    "not_done": "not_done",
    "done_not_submitted": "done_not_submitted",
    "need_redo": "need_redo",
    "submitted": "submitted"
}

CATEGORY_EMOJI = {
    "Упражнение": "📝",
    "Лабораторная работа": "🔬",
    "Курсовая работа": "📖",
    "Проект": "📊",
    "Тест": "✏️",
    "Экзамен": "🎓",
    "Презентация": "📹"
}

PRESET_CATEGORIES = [
    "📝 Упражнение",
    "🔬 Лабораторная работа",
    "📖 Курсовая работа",
    "📊 Проект",
    "✏️ Тест",
    "🎓 Экзамен",
    "📹 Презентация",
    "➕ Своя категория"
]

REMIND_OPTIONS = [
    ("За 1 час", 60),
    ("За 3 часа", 180),
    ("За 6 часов", 360),
    ("За 12 часов", 720),
    ("За 1 день", 1440),
    ("За 2 дня", 2880),
    ("За 3 дня", 4320),
    ("За 1 неделю", 10080)
]

def format_deadline(deadline):
    if deadline:
        return deadline.strftime("%d.%m.%Y %H:%M")
    return "Не установлен"

def get_remind_time_keyboard(deadline):
    now = datetime.now()
    buttons = []
    for name, minutes in REMIND_OPTIONS:
        remind_time = deadline - timedelta(minutes=minutes)
        if remind_time > now:
            buttons.append([InlineKeyboardButton(text=name, callback_data=f"team_remind_{minutes}")])
    buttons.append([InlineKeyboardButton(text="⏭️ Без напоминания", callback_data="team_remind_none")])
    return InlineKeyboardMarkup(inline_keyboard=buttons)

def get_teams_keyboard(teams):
    buttons = []
    for team in teams:
        buttons.append([InlineKeyboardButton(text=f"👥 {team.name}", callback_data=f"team_select_{team.id}")])
    buttons.append([InlineKeyboardButton(text="➕ Создать бригаду", callback_data="create_team")])
    buttons.append([InlineKeyboardButton(text="🔑 Вступить в бригаду", callback_data="join_team")])
    buttons.append([InlineKeyboardButton(text="🔙 Назад", callback_data="teams_menu")])  # Изменено с back_to_main на teams_menu
    return InlineKeyboardMarkup(inline_keyboard=buttons)

def get_team_actions_keyboard(team_id, team_name):
    return InlineKeyboardMarkup(inline_keyboard=[
        [InlineKeyboardButton(text="📋 Командные работы", callback_data=f"team_tasks_{team_id}")],
        [InlineKeyboardButton(text="👥 Участники", callback_data=f"team_members_{team_id}")],
        [InlineKeyboardButton(text="🔑 Код приглашения", callback_data=f"team_code_{team_id}")],
        [InlineKeyboardButton(text="➕ Добавить командную работу", callback_data=f"add_team_task_{team_id}")],
        [InlineKeyboardButton(text="🚪 Покинуть бригаду", callback_data=f"leave_team_{team_id}")],
        [InlineKeyboardButton(text="🔙 Назад", callback_data="my_teams")]
    ])

def get_team_tasks_keyboard(tasks, team_id):
    buttons = []
    for task in tasks:
        status_emoji = STATUS_EMOJI.get(task.status, "❌")
        cat_emoji = CATEGORY_EMOJI.get(task.category, "📌")
        buttons.append([InlineKeyboardButton(text=f"{status_emoji} {cat_emoji} {task.name}", callback_data=f"team_task_edit_{team_id}_{task.id}")])
    buttons.append([InlineKeyboardButton(text="➕ Добавить работу", callback_data=f"add_team_task_{team_id}")])
    buttons.append([InlineKeyboardButton(text="🔙 Назад", callback_data=f"team_select_{team_id}")])
    return InlineKeyboardMarkup(inline_keyboard=buttons)

def get_category_keyboard(team_id):
    buttons = []
    for cat in PRESET_CATEGORIES:
        buttons.append([InlineKeyboardButton(text=cat, callback_data=f"team_cat_{team_id}_{cat}")])
    buttons.append([InlineKeyboardButton(text="🔙 Назад", callback_data=f"team_select_{team_id}")])
    return InlineKeyboardMarkup(inline_keyboard=buttons)

def get_after_action_keyboard(team_id):
    return InlineKeyboardMarkup(inline_keyboard=[
        [InlineKeyboardButton(text="📋 Командные работы", callback_data=f"team_tasks_{team_id}")],
        [InlineKeyboardButton(text="👥 Мои бригады", callback_data="my_teams")],
        [InlineKeyboardButton(text="🔙 В главное меню", callback_data="back_to_main")]
    ])

async def send_team_task_list(team_id, user_id, message_text):
    session = SessionLocal()
    team_tasks = session.query(TeamTask).filter_by(team_id=team_id).all()
    team = session.query(Team).filter_by(id=team_id).first()
    
    team_name = team.name if team else "Неизвестная бригада"
    
    if not team_tasks:
        text = f"📭 Нет командных работ в бригаде '{team_name}'"
    else:
        text = f"📚 Командные работы бригады '{team_name}':\n\n"
        for i, task in enumerate(team_tasks, 1):
            status_emoji = STATUS_EMOJI.get(task.status, "❌")
            cat_emoji = CATEGORY_EMOJI.get(task.category, "📌")
            text += f"{i}. {status_emoji} {cat_emoji} {task.name}\n"
            if task.deadline:
                text += f"   📅 Дедлайн: {format_deadline(task.deadline)}\n"
    
    keyboard = get_team_tasks_keyboard(team_tasks, team_id)
    
    from aiogram import Bot
    from config import BOT_TOKEN
    bot = Bot(token=BOT_TOKEN)
    await bot.send_message(user_id, message_text, parse_mode="Markdown")
    await bot.send_message(user_id, text, reply_markup=keyboard)
    await bot.session.close()
    session.close()

async def notify_team_members(team_id, message_text, exclude_user_id=None):
    session = SessionLocal()
    team = session.query(Team).filter_by(id=team_id).first()
    if team:
        for member in team.members:
            if exclude_user_id and member.telegram_id == exclude_user_id:
                continue
            try:
                await send_team_task_list(team_id, member.telegram_id, message_text)
            except Exception:
                pass
    session.close()

@router.callback_query(lambda c: c.data == "my_teams")
async def show_my_teams(callback: types.CallbackQuery, state: FSMContext):
    await state.clear()
    
    session = SessionLocal()
    user = session.query(User).filter_by(telegram_id=callback.from_user.id).first()
    
    if not user.teams:
        text = "👥 У вас пока нет бригад.\n\nВы можете:\n• Создать новую бригаду\n• Вступить в существующую по коду"
    else:
        text = "👥 Ваши бригады:\n\n"
        for team in user.teams:
            members_count = len(team.members)
            tasks_count = session.query(TeamTask).filter_by(team_id=team.id).count()
            text += f"• {team.name}\n   👥 {members_count} участников | 📚 {tasks_count} работ\n\n"
    
    # Используем клавиатуру с возвратом в меню бригад
    from keyboards.inline import get_teams_keyboard
    await callback.message.edit_text(text, reply_markup=get_teams_keyboard(user.teams))
    await callback.answer()
    session.close()

@router.callback_query(lambda c: c.data.startswith("team_select_"))
async def select_team(callback: types.CallbackQuery):
    team_id = int(callback.data.split("_")[2])
    session = SessionLocal()
    team = session.query(Team).filter_by(id=team_id).first()
    
    if team:
        await callback.message.edit_text(
            f"👥 Бригада: *{team.name}*\n\nВыберите действие:",
            parse_mode="Markdown",
            reply_markup=get_team_actions_keyboard(team_id, team.name)
        )
    session.close()
    await callback.answer()

@router.callback_query(lambda c: c.data == "create_team")
async def create_team_start(callback: types.CallbackQuery, state: FSMContext):
    await callback.message.edit_text("📝 Введите название бригады:")
    await state.set_state(TeamStates.waiting_for_team_name)
    await callback.answer()

@router.message(TeamStates.waiting_for_team_name)
async def create_team_name(message: types.Message, state: FSMContext):
    session = SessionLocal()
    user = session.query(User).filter_by(telegram_id=message.from_user.id).first()
    
    invite_code = generate_invite_code()
    team = Team(name=message.text, invite_code=invite_code, created_by=user.id)
    session.add(team)
    session.flush()
    
    user.teams.append(team)
    session.commit()
    
    await message.answer(
        f"✅ Бригада *{message.text}* создана!\n\n"
        f"🔑 Код приглашения: `{invite_code}`\n\n"
        f"📋 Поделитесь этим кодом с участниками.\n"
        f"⚠️ Код чувствителен к регистру!\n\n"
        f"Что дальше?",
        parse_mode="Markdown",
        reply_markup=get_after_action_keyboard(team.id)
    )
    await state.clear()
    session.close()

@router.callback_query(lambda c: c.data == "join_team")
async def join_team_start(callback: types.CallbackQuery, state: FSMContext):
    await callback.message.edit_text(
        "🔑 Введите код приглашения для вступления в бригаду:\n\n"
        "Код должен быть скопирован полностью, включая все буквы и цифры."
    )
    await state.set_state(TeamStates.waiting_for_invite_code)
    await callback.answer()

@router.message(TeamStates.waiting_for_invite_code)
async def join_team_with_code(message: types.Message, state: FSMContext):
    invite_code = message.text.strip().upper()
    
    session = SessionLocal()
    team = session.query(Team).filter_by(invite_code=invite_code).first()
    
    if not team:
        await message.answer(
            "❌ Неверный код приглашения!\n\n"
            "Проверьте код и попробуйте снова.",
            reply_markup=get_teams_keyboard([])
        )
        await state.clear()
        session.close()
        return
    
    user = session.query(User).filter_by(telegram_id=message.from_user.id).first()
    
    if team in user.teams:
        await message.answer(
            f"❌ Вы уже состоите в бригаде '{team.name}'!",
            reply_markup=get_after_action_keyboard(team.id)
        )
        await state.clear()
        session.close()
        return
    
    user.teams.append(team)
    session.commit()
    
    await message.answer(
        f"✅ Вы вступили в бригаду *{team.name}*!\n\n"
        f"👥 Теперь вы можете:\n"
        f"• Добавлять командные работы\n"
        f"• Отслеживать статус командных работ\n"
        f"• Видеть прогресс всей бригады\n\n"
        f"Что дальше?",
        parse_mode="Markdown",
        reply_markup=get_after_action_keyboard(team.id)
    )
    await state.clear()
    session.close()

@router.callback_query(lambda c: c.data.startswith("team_tasks_"))
async def show_team_tasks(callback: types.CallbackQuery):
    team_id = int(callback.data.split("_")[2])
    await send_team_task_list(team_id, callback.from_user.id, "📋 *Актуальный список командных работ:*")
    await callback.answer()

@router.callback_query(lambda c: c.data.startswith("add_team_task_"))
async def add_team_task_start(callback: types.CallbackQuery, state: FSMContext):
    team_id = int(callback.data.split("_")[3])
    await state.update_data(team_id=team_id)
    
    await callback.message.edit_text(
        "📋 Выберите тип работы:",
        reply_markup=get_category_keyboard(team_id)
    )
    await state.set_state(TeamStates.waiting_for_task_category)
    await callback.answer()

@router.callback_query(TeamStates.waiting_for_task_category, lambda c: c.data.startswith("team_cat_"))
async def select_team_task_category(callback: types.CallbackQuery, state: FSMContext):
    parts = callback.data.split("_")
    team_id = int(parts[2])
    category = "_".join(parts[3:])
    
    if category == "➕ Своя категория":
        await callback.message.edit_text("📝 Введите название своей категории:")
        await state.set_state(TeamStates.waiting_for_task_name)
        await callback.answer()
        return
    
    clean_category = category.replace("📝 ", "").replace("🔬 ", "").replace("📖 ", "").replace("📊 ", "").replace("✏️ ", "").replace("🎓 ", "").replace("📹 ", "")
    await state.update_data(category=clean_category, team_id=team_id)
    await callback.message.edit_text("📝 Введите название командной работы:")
    await state.set_state(TeamStates.waiting_for_task_name)
    await callback.answer()

@router.message(TeamStates.waiting_for_task_name)
async def save_team_task(message: types.Message, state: FSMContext):
    data = await state.get_data()
    team_id = data.get('team_id')
    category = data.get('category', 'Командная работа')
    
    session = SessionLocal()
    user = session.query(User).filter_by(telegram_id=message.from_user.id).first()
    team = session.query(Team).filter_by(id=team_id).first()
    
    subject = session.query(Subject).filter_by(user_id=user.id).first()
    subject_id = subject.id if subject else 1
    
    team_task = TeamTask(
        name=message.text,
        category=category,
        team_id=team_id,
        subject_id=subject_id,
        created_by=user.id,
        status="not_done"
    )
    session.add(team_task)
    session.commit()
    task_id = team_task.id
    session.close()
    
    cat_emoji = CATEGORY_EMOJI.get(category, "📌")
    username = user.username or f"id{user.telegram_id}"
    
    await message.answer(
        f"✅ Командная работа добавлена в бригаду *{team.name}*!\n\n"
        f"{cat_emoji} *{category}*\n"
        f"📝 {message.text}\n\n"
        f"Статус: {STATUS_EMOJI['not_done']} Не выполнена\n\n"
        f"📅 Хотите установить дату сдачи?",
        parse_mode="Markdown",
        reply_markup=InlineKeyboardMarkup(inline_keyboard=[
            [InlineKeyboardButton(text="📅 Установить дедлайн", callback_data=f"set_deadline_team_{task_id}")],
            [InlineKeyboardButton(text="⏭️ Пропустить", callback_data=f"skip_deadline_team_{team_id}")]
        ])
    )
    await state.clear()

@router.callback_query(lambda c: c.data.startswith("set_deadline_team_"))
async def set_deadline_team(callback: types.CallbackQuery, state: FSMContext):
    task_id = int(callback.data.split("_")[3])
    await state.update_data(task_id=task_id, is_team=True)
    
    now = datetime.now()
    await callback.message.edit_text(
        "📅 Выберите дату сдачи (🚫 - прошедшие даты недоступны):",
        reply_markup=get_date_calendar_keyboard(now.year, now.month)
    )
    await state.set_state(TeamStates.waiting_for_deadline_date)

@router.callback_query(lambda c: c.data.startswith("skip_deadline_team_"))
async def skip_deadline_team(callback: types.CallbackQuery):
    team_id = int(callback.data.split("_")[3])
    await send_team_task_list(
        team_id,
        callback.from_user.id,
        "✅ Командная работа добавлена! Что дальше?"
    )
    await callback.answer()

@router.callback_query(lambda c: c.data.startswith("team_date_"))
async def handle_team_date_selection(callback: types.CallbackQuery, state: FSMContext):
    data = callback.data
    now = datetime.now()
    
    if data == "team_skip_deadline":
        task_data = await state.get_data()
        task_id = task_data.get('task_id')
        session = SessionLocal()
        task = session.query(TeamTask).filter_by(id=task_id).first()
        if task:
            team_id = task.team_id
        session.close()
        await send_team_task_list(
            team_id,
            callback.from_user.id,
            "✅ Командная работа добавлена! Что дальше?"
        )
        await state.clear()
        await callback.answer()
        return
    
    if data == "team_date_today":
        selected_date = now.replace(hour=0, minute=0, second=0, microsecond=0)
        await state.update_data(deadline_date=selected_date)
        await callback.message.edit_text(
            f"📅 Выбрана дата: *{selected_date.strftime('%d.%m.%Y')}*\n\n"
            f"🕐 Выберите время сдачи (🚫 - прошедшее время недоступно):",
            parse_mode="Markdown",
            reply_markup=get_time_keyboard(selected_date)
        )
        await state.set_state(TeamStates.waiting_for_deadline_time)
        await callback.answer()
        return
    
    if data.startswith("team_date_prev_") or data.startswith("team_date_next_"):
        parts = data.split("_")
        year = int(parts[3])
        month = int(parts[4])
        if data.startswith("team_date_prev_"):
            if month == 1:
                month = 12
                year -= 1
            else:
                month -= 1
        else:
            if month == 12:
                month = 1
                year += 1
            else:
                month += 1
        await callback.message.edit_text(
            "📅 Выберите дату сдачи (🚫 - прошедшие даты недоступны):",
            reply_markup=get_date_calendar_keyboard(year, month)
        )
        await callback.answer()
        return
    
    if data.startswith("team_date_day_"):
        day = int(data.split("_")[3])
        task_data = await state.get_data()
        selected_date = datetime(now.year, now.month, day)
        
        if selected_date.date() < now.date():
            await callback.message.edit_text(
                "❌ Нельзя выбрать дату в прошлом!\n\nПожалуйста, выберите будущую дату.",
                reply_markup=get_date_calendar_keyboard(now.year, now.month)
            )
            await callback.answer()
            return
        
        await state.update_data(deadline_date=selected_date)
        await callback.message.edit_text(
            f"📅 Выбрана дата: *{selected_date.strftime('%d.%m.%Y')}*\n\n"
            f"🕐 Выберите время сдачи (🚫 - прошедшее время недоступно):",
            parse_mode="Markdown",
            reply_markup=get_time_keyboard(selected_date)
        )
        await state.set_state(TeamStates.waiting_for_deadline_time)
        await callback.answer()
        return
    
    if data.startswith("team_date_time_"):
        time_str = data.split("_")[3]
        hour, minute = map(int, time_str.split(':'))
        task_data = await state.get_data()
        deadline_date = task_data.get('deadline_date')
        
        deadline = datetime(
            deadline_date.year, deadline_date.month, deadline_date.day,
            hour, minute
        )
        
        if deadline < now:
            await callback.message.edit_text(
                "❌ Нельзя установить время в прошлом!\n\n"
                f"Выбранное время {deadline.strftime('%H:%M')} уже прошло.\n\n"
                "Пожалуйста, выберите другое время.",
                reply_markup=get_time_keyboard(deadline_date)
            )
            await callback.answer()
            return
        
        await state.update_data(deadline=deadline)
        await callback.message.edit_text(
            f"📅 Дедлайн установлен на: *{deadline.strftime('%d.%m.%Y %H:%M')}*\n\n"
            f"За сколько времени до сдачи вам напомнить?",
            parse_mode="Markdown",
            reply_markup=get_remind_time_keyboard(deadline)
        )
        await state.set_state(TeamStates.waiting_for_remind_time)
        await callback.answer()
        return

@router.callback_query(TeamStates.waiting_for_remind_time, lambda c: c.data.startswith("team_remind_"))
async def process_team_remind_time(callback: types.CallbackQuery, state: FSMContext):
    task_data = await state.get_data()
    task_id = task_data.get('task_id')
    deadline = task_data.get('deadline')
    now = datetime.now()
    
    remind_minutes = None
    if callback.data != "team_remind_none":
        remind_minutes = int(callback.data.split("_")[2])
        remind_time = deadline - timedelta(minutes=remind_minutes)
        
        if remind_time < now:
            await callback.message.edit_text(
                f"❌ Время напоминания ({remind_time.strftime('%d.%m.%Y %H:%M')}) уже прошло!\n\n"
                f"Пожалуйста, выберите меньшее время до сдачи или другую дату.",
                reply_markup=get_remind_time_keyboard(deadline)
            )
            await callback.answer()
            return
    
    session = SessionLocal()
    task = session.query(TeamTask).filter_by(id=task_id).first()
    if task:
        task.deadline = deadline
        task.remind_minutes = remind_minutes
        session.commit()
        team_id = task.team_id
    session.close()
    
    remind_text = f"за {remind_minutes} минут" if remind_minutes else "не будет"
    await send_team_task_list(
        team_id,
        callback.from_user.id,
        f"✅ Дедлайн установлен!\n\n📅 До сдачи: {deadline.strftime('%d.%m.%Y %H:%M')}\n"
        f"⏰ Напоминание: {remind_text}"
    )
    await state.clear()
    await callback.answer()

@router.callback_query(lambda c: c.data.startswith("team_task_edit_"))
async def show_team_task_status(callback: types.CallbackQuery):
    parts = callback.data.split("_")
    team_id = int(parts[3])
    task_id = int(parts[4])
    
    await callback.message.edit_text(
        "Выберите новый статус для командной работы:",
        reply_markup=get_team_task_status_keyboard(task_id, team_id)
    )
    await callback.answer()

@router.callback_query(lambda c: c.data.startswith("team_status_"))
async def update_team_task_status(callback: types.CallbackQuery):
    # Формат: team_status_{task_id}_{team_id}_{status}
    callback_data = callback.data
    print(f"DEBUG: callback.data = {callback_data}")
    
    # Извлекаем части
    parts = callback_data.split("_")
    
    if len(parts) >= 4:
        task_id = int(parts[2])
        team_id = int(parts[3])
        # Оставшаяся часть - это статус (может содержать подчеркивания)
        status_key = "_".join(parts[4:])
    else:
        await callback.answer("Ошибка формата данных", show_alert=True)
        return
    
    print(f"DEBUG: status_key = {status_key}")
    
    # Соответствие статусов
    STATUS_MAP = {
        "not_done": "not_done",
        "done_not_submitted": "done_not_submitted",
        "need_redo": "need_redo",
        "submitted": "submitted",
        # Запасные варианты
        "done": "done_not_submitted",
        "need": "need_redo",
    }
    
    status = STATUS_MAP.get(status_key)
    
    if not status:
        await callback.answer(f"Неизвестный статус: {status_key}", show_alert=True)
        return
    
    status_emoji = {"not_done": "❌", "done_not_submitted": "✅⏳", "need_redo": "🔄", "submitted": "🎉"}.get(status, "❌")
    status_text = {"not_done": "Не выполнена", "done_not_submitted": "Выполнена, но не сдана", "need_redo": "Нужно переделать", "submitted": "Сдана"}.get(status, "Неизвестно")
    
    session = SessionLocal()
    task = session.query(TeamTask).filter_by(id=task_id).first()
    user = session.query(User).filter_by(telegram_id=callback.from_user.id).first()
    
    if task:
        old_status_text = {"not_done": "Не выполнена", "done_not_submitted": "Выполнена, но не сдана", "need_redo": "Нужно переделать", "submitted": "Сдана"}.get(task.status, "Неизвестно")
        task.status = status
        session.commit()
        
        username = user.username or f"id{user.telegram_id}"
        
        await send_team_task_list(
            team_id,
            callback.from_user.id,
            f"✅ Статус командной работы '{task.name}' обновлен на: {status_emoji} {status_text}"
        )
        
        await notify_team_members(
            team_id,
            f"🔄 *{username}* изменил(а) статус командной работы!\n\n"
            f"📝 *{task.name}*\n"
            f"📋 Категория: {task.category}\n\n"
            f"Статус изменен с:\n"
            f"{old_status_text}\n\n"
            f"на:\n"
            f"{status_emoji} {status_text}",
            exclude_user_id=callback.from_user.id
        )
    
    session.close()
    await callback.answer()

@router.callback_query(lambda c: c.data.startswith("team_delete_task_"))
async def delete_team_task(callback: types.CallbackQuery):
    parts = callback.data.split("_")
    task_id = int(parts[3])
    team_id = int(parts[4])
    
    session = SessionLocal()
    task = session.query(TeamTask).filter_by(id=task_id).first()
    user = session.query(User).filter_by(telegram_id=callback.from_user.id).first()
    
    if task:
        task_name = task.name
        session.delete(task)
        session.commit()
        
        username = user.username or f"id{user.telegram_id}"
        
        await send_team_task_list(
            team_id,
            callback.from_user.id,
            f"🗑 Командная работа '{task_name}' удалена!"
        )
        
        await notify_team_members(
            team_id,
            f"🗑 *{username}* удалил(а) командную работу!\n\n📝 *{task_name}*",
            exclude_user_id=callback.from_user.id
        )
    
    session.close()
    await callback.answer()

@router.callback_query(lambda c: c.data.startswith("team_members_"))
async def show_team_members(callback: types.CallbackQuery):
    team_id = int(callback.data.split("_")[2])
    session = SessionLocal()
    team = session.query(Team).filter_by(id=team_id).first()
    
    members_text = "👥 Участники бригады:\n\n"
    for i, member in enumerate(team.members, 1):
        name = member.username or f"id{member.telegram_id}"
        members_text += f"{i}. @{name}\n"
    
    await callback.message.edit_text(
        members_text,
        reply_markup=get_team_actions_keyboard(team_id, team.name)
    )
    await callback.answer()
    session.close()

@router.callback_query(lambda c: c.data.startswith("team_code_"))
async def show_team_code(callback: types.CallbackQuery):
    team_id = int(callback.data.split("_")[2])
    session = SessionLocal()
    team = session.query(Team).filter_by(id=team_id).first()
    
    await callback.message.edit_text(
        f"🔑 Код приглашения для бригады *{team.name}*:\n\n"
        f"`{team.invite_code}`\n\n"
        f"📋 Поделитесь этим кодом с новыми участниками!\n"
        f"⚠️ Код чувствителен к регистру.",
        parse_mode="Markdown",
        reply_markup=get_team_actions_keyboard(team_id, team.name)
    )
    await callback.answer()
    session.close()

@router.callback_query(lambda c: c.data.startswith("leave_team_"))
async def leave_team(callback: types.CallbackQuery):
    team_id = int(callback.data.split("_")[2])
    session = SessionLocal()
    
    user = session.query(User).filter_by(telegram_id=callback.from_user.id).first()
    team = session.query(Team).filter_by(id=team_id).first()
    
    if team in user.teams:
        username = user.username or f"id{user.telegram_id}"
        user.teams.remove(team)
        session.commit()
        
        await notify_team_members(
            team_id,
            f"👋 *{username}* покинул(а) бригаду!"
        )
        
        if len(team.members) == 0:
            session.delete(team)
            session.commit()
            await callback.message.edit_text(
                f"✅ Вы покинули бригаду '{team.name}'.\n"
                "Бригада была удалена, так как стала пустой.\n\nЧто дальше?",
                reply_markup=get_teams_keyboard(user.teams)
            )
        else:
            await callback.message.edit_text(
                f"✅ Вы покинули бригаду '{team.name}'.\n\nЧто дальше?",
                reply_markup=get_teams_keyboard(user.teams)
            )
    else:
        await callback.message.edit_text(
            "❌ Вы не состоите в этой бригаде.",
            reply_markup=get_teams_keyboard(user.teams)
        )
    
    session.close()
    await callback.answer()


@router.callback_query(lambda c: c.data == "teams_menu")
async def show_teams_menu(callback: types.CallbackQuery):
    from keyboards.inline import get_teams_menu_keyboard
    await callback.message.edit_text(
        "👥 *Управление бригадами*\n\n"
        "Выберите действие:",
        parse_mode="Markdown",
        reply_markup=get_teams_menu_keyboard()
    )
    await callback.answer()
