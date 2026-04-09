from aiogram.types import InlineKeyboardMarkup, InlineKeyboardButton
from datetime import datetime, timedelta
from config import ADMIN_IDS

def get_main_keyboard(user_id: int = None):
    """Главное меню с учетом прав администратора"""
    buttons = [
        [InlineKeyboardButton(text="📚 Мои предметы", callback_data="my_subjects")],
        [InlineKeyboardButton(text="✅ Мои работы", callback_data="my_tasks")],
        [InlineKeyboardButton(text="👥 Бригады", callback_data="teams_menu")],
        [InlineKeyboardButton(text="🗑 Сбросить все данные", callback_data="reset_data")]
    ]
    
    # Добавляем кнопку админ-панели если пользователь админ
    if user_id and user_id in ADMIN_IDS:
        buttons.append([InlineKeyboardButton(text="👑 Админ-панель", callback_data="admin_menu")])
    
    return InlineKeyboardMarkup(inline_keyboard=buttons)

def get_teams_menu_keyboard():
    """Клавиатура меню бригад"""
    return InlineKeyboardMarkup(inline_keyboard=[
        [InlineKeyboardButton(text="👥 Мои бригады", callback_data="my_teams")],
        [InlineKeyboardButton(text="➕ Создать бригаду", callback_data="create_team")],
        [InlineKeyboardButton(text="🔑 Вступить в бригаду", callback_data="join_team")],
        [InlineKeyboardButton(text="🔙 Назад", callback_data="back_to_main")]
    ])

def get_teams_keyboard(teams):
    """Клавиатура со списком бригад"""
    buttons = []
    for team in teams:
        buttons.append([InlineKeyboardButton(text=f"👥 {team.name}", callback_data=f"team_select_{team.id}")])
    buttons.append([InlineKeyboardButton(text="➕ Создать бригаду", callback_data="create_team")])
    buttons.append([InlineKeyboardButton(text="🔑 Вступить в бригаду", callback_data="join_team")])
    buttons.append([InlineKeyboardButton(text="🔙 Назад", callback_data="teams_menu")])
    return InlineKeyboardMarkup(inline_keyboard=buttons)

def get_subject_work_types_keyboard(subject_id, subject_name):
    return InlineKeyboardMarkup(inline_keyboard=[
        [InlineKeyboardButton(text="📚 Классные работы", callback_data=f"subject_tasks_{subject_id}_classwork")],
        [InlineKeyboardButton(text="📝 Домашние задания", callback_data=f"subject_tasks_{subject_id}_homework")],
        [InlineKeyboardButton(text="➕ Добавить работу", callback_data=f"add_task_type_{subject_id}")],
        [InlineKeyboardButton(text="📁 Файлы", callback_data=f"subject_files_{subject_id}_0")],
        [InlineKeyboardButton(text="❌ Удалить предмет", callback_data=f"delete_subject_{subject_id}")],
        [InlineKeyboardButton(text="🔙 Назад", callback_data="my_subjects")]
    ])

def get_after_add_keyboard():
    return InlineKeyboardMarkup(inline_keyboard=[
        [InlineKeyboardButton(text="➕ Добавить ещё предмет", callback_data="add_subject")],
        [InlineKeyboardButton(text="📚 Мои предметы", callback_data="my_subjects")],
        [InlineKeyboardButton(text="📝 Домашние задания", callback_data="homework_tasks")],
        [InlineKeyboardButton(text="✅ Мои работы", callback_data="my_tasks")],
        [InlineKeyboardButton(text="🔙 В главное меню", callback_data="back_to_main")]
    ])

def get_after_task_add_keyboard(subject_id, task_type):
    task_type_text = "📚 Классные работы" if task_type == "classwork" else "📝 Домашние задания"
    return InlineKeyboardMarkup(inline_keyboard=[
        [InlineKeyboardButton(text="➕ Добавить ещё работу", callback_data=f"add_task_to_subject_{subject_id}_{task_type}")],
        [InlineKeyboardButton(text=task_type_text, callback_data=f"subject_tasks_{subject_id}_{task_type}")],
        [InlineKeyboardButton(text="📚 Мои предметы", callback_data="my_subjects")],
        [InlineKeyboardButton(text="🔙 В главное меню", callback_data="back_to_main")]
    ])

def get_task_status_keyboard(task_id, subject_id, task_type):
    """Клавиатура выбора статуса для работы"""
    return InlineKeyboardMarkup(inline_keyboard=[
        [InlineKeyboardButton(text="❌ Не выполнена", callback_data=f"status_{task_id}_{subject_id}_{task_type}_not_done")],
        [InlineKeyboardButton(text="✅ Выполнена, но не сдана", callback_data=f"status_{task_id}_{subject_id}_{task_type}_done_not_submitted")],
        [InlineKeyboardButton(text="🔄 Нужно переделать", callback_data=f"status_{task_id}_{subject_id}_{task_type}_need_redo")],
        [InlineKeyboardButton(text="🎉 Сдана", callback_data=f"status_{task_id}_{subject_id}_{task_type}_submitted")],
        [InlineKeyboardButton(text="🗑 Удалить", callback_data=f"delete_task_{task_id}_{subject_id}_{task_type}")],
        [InlineKeyboardButton(text="🔙 Назад", callback_data=f"subject_tasks_{subject_id}_{task_type}")]
    ])

def get_date_calendar_keyboard(year, month, selected_day=None):
    """Генерация календаря для выбора даты"""
    now = datetime.now()
    first_day = datetime(year, month, 1)
    start_weekday = first_day.weekday()
    
    if month == 12:
        next_month = datetime(year + 1, 1, 1)
    else:
        next_month = datetime(year, month + 1, 1)
    days_in_month = (next_month - first_day).days
    
    buttons = []
    month_names = ["Январь", "Февраль", "Март", "Апрель", "Май", "Июнь",
                   "Июль", "Август", "Сентябрь", "Октябрь", "Ноябрь", "Декабрь"]
    buttons.append([InlineKeyboardButton(text=f"📅 {month_names[month-1]} {year}", callback_data="ignore")])
    
    week_days = ["Пн", "Вт", "Ср", "Чт", "Пт", "Сб", "Вс"]
    buttons.append([InlineKeyboardButton(text=day, callback_data="ignore") for day in week_days])
    
    row = []
    for _ in range(start_weekday):
        row.append(InlineKeyboardButton(text=" ", callback_data="ignore"))
    
    for day in range(1, days_in_month + 1):
        current_date = datetime(year, month, day)
        if current_date.date() < now.date():
            row.append(InlineKeyboardButton(text=f"🚫{day}", callback_data="ignore"))
        else:
            row.append(InlineKeyboardButton(text=str(day), callback_data=f"date_day_{day}"))
        if len(row) == 7:
            buttons.append(row)
            row = []
    
    if row:
        buttons.append(row)
    
    nav_buttons = [
        InlineKeyboardButton(text="◀️", callback_data=f"date_prev_{year}_{month}"),
        InlineKeyboardButton(text="Сегодня", callback_data="date_today"),
        InlineKeyboardButton(text="▶️", callback_data=f"date_next_{year}_{month}")
    ]
    buttons.append(nav_buttons)
    buttons.append([InlineKeyboardButton(text="⏭️ Пропустить дедлайн", callback_data="skip_deadline")])
    
    return InlineKeyboardMarkup(inline_keyboard=buttons)

def get_time_keyboard(selected_date=None):
    """Клавиатура для выбора времени (только будущее время)"""
    now = datetime.now()
    buttons = []
    row = []
    
    for hour in range(0, 24):
        time_str = f"{hour:02d}:00"
        if selected_date and selected_date.date() == now.date() and hour <= now.hour:
            row.append(InlineKeyboardButton(text=f"🚫{time_str}", callback_data="ignore"))
        else:
            row.append(InlineKeyboardButton(text=time_str, callback_data=f"date_time_{time_str}"))
        if len(row) == 4:
            buttons.append(row)
            row = []
    
    if row:
        buttons.append(row)
    buttons.append([InlineKeyboardButton(text="⏭️ Пропустить дедлайн", callback_data="skip_deadline")])
    return InlineKeyboardMarkup(inline_keyboard=buttons)

def get_team_task_status_keyboard(task_id, team_id):
    """Клавиатура выбора статуса для командной работы"""
    return InlineKeyboardMarkup(inline_keyboard=[
        [InlineKeyboardButton(text="❌ Не выполнена", callback_data=f"team_status_{task_id}_{team_id}_not_done")],
        [InlineKeyboardButton(text="✅ Выполнена, но не сдана", callback_data=f"team_status_{task_id}_{team_id}_done_not_submitted")],
        [InlineKeyboardButton(text="🔄 Нужно переделать", callback_data=f"team_status_{task_id}_{team_id}_need_redo")],
        [InlineKeyboardButton(text="🎉 Сдана", callback_data=f"team_status_{task_id}_{team_id}_submitted")],
        [InlineKeyboardButton(text="🗑 Удалить", callback_data=f"team_delete_task_{task_id}_{team_id}")],
        [InlineKeyboardButton(text="🔙 Назад", callback_data=f"team_tasks_{team_id}")]
    ])

def get_team_date_calendar_keyboard(year, month):
    """Генерация календаря для выбора даты (для командных работ)"""
    now = datetime.now()
    first_day = datetime(year, month, 1)
    start_weekday = first_day.weekday()
    
    if month == 12:
        next_month = datetime(year + 1, 1, 1)
    else:
        next_month = datetime(year, month + 1, 1)
    days_in_month = (next_month - first_day).days
    
    buttons = []
    month_names = ["Январь", "Февраль", "Март", "Апрель", "Май", "Июнь",
                   "Июль", "Август", "Сентябрь", "Октябрь", "Ноябрь", "Декабрь"]
    buttons.append([InlineKeyboardButton(text=f"📅 {month_names[month-1]} {year}", callback_data="ignore")])
    
    week_days = ["Пн", "Вт", "Ср", "Чт", "Пт", "Сб", "Вс"]
    buttons.append([InlineKeyboardButton(text=day, callback_data="ignore") for day in week_days])
    
    row = []
    for _ in range(start_weekday):
        row.append(InlineKeyboardButton(text=" ", callback_data="ignore"))
    
    for day in range(1, days_in_month + 1):
        current_date = datetime(year, month, day)
        if current_date.date() < now.date():
            row.append(InlineKeyboardButton(text=f"🚫{day}", callback_data="ignore"))
        else:
            row.append(InlineKeyboardButton(text=str(day), callback_data=f"team_date_day_{day}"))
        if len(row) == 7:
            buttons.append(row)
            row = []
    
    if row:
        buttons.append(row)
    
    nav_buttons = [
        InlineKeyboardButton(text="◀️", callback_data=f"team_date_prev_{year}_{month}"),
        InlineKeyboardButton(text="Сегодня", callback_data="team_date_today"),
        InlineKeyboardButton(text="▶️", callback_data=f"team_date_next_{year}_{month}")
    ]
    buttons.append(nav_buttons)
    buttons.append([InlineKeyboardButton(text="⏭️ Пропустить дедлайн", callback_data="team_skip_deadline")])
    
    return InlineKeyboardMarkup(inline_keyboard=buttons)

def get_team_remind_time_keyboard(deadline):
    now = datetime.now()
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
    buttons = []
    for name, minutes in REMIND_OPTIONS:
        remind_time = deadline - timedelta(minutes=minutes)
        if remind_time > now:
            buttons.append([InlineKeyboardButton(text=name, callback_data=f"team_remind_{minutes}")])
    buttons.append([InlineKeyboardButton(text="⏭️ Без напоминания", callback_data="team_remind_none")])
    return InlineKeyboardMarkup(inline_keyboard=buttons)
