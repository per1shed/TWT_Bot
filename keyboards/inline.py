from aiogram.types import InlineKeyboardMarkup, InlineKeyboardButton
from config import ADMIN_IDS

# ==================== ОСНОВНЫЕ КЛАВИАТУРЫ ====================

def get_main_keyboard(user_id: int = None):
    """Главное меню бота (4 кнопки)"""
    buttons = [
        [InlineKeyboardButton(text="Предметы", callback_data="my_subjects")],
        [InlineKeyboardButton(text="Работы и файлы", callback_data="my_files_and_tasks")],
        [InlineKeyboardButton(text="Бригады", callback_data="teams_menu")],
        [InlineKeyboardButton(text="⚙️", callback_data="settings_menu")],
    ]
    
    if user_id and user_id in ADMIN_IDS:
        buttons.append([InlineKeyboardButton(text="👑 Админ-панель", callback_data="admin_menu")])
    
    return InlineKeyboardMarkup(inline_keyboard=buttons)


def get_nav_keyboard(back_callback: str, show_home: bool = True):
    """
    ЕДИНАЯ НАВИГАЦИЯ для всех экранов
    ◀️ Назад и 🏠 Главное меню
    """
    buttons = [[InlineKeyboardButton(text="◀️ Назад", callback_data=back_callback)]]
    if show_home:
        buttons[0].append(InlineKeyboardButton(text="🏠 Главное меню", callback_data="back_to_main"))
    return InlineKeyboardMarkup(inline_keyboard=buttons)


def get_cancel_keyboard(cancel_callback: str = "cancel_action"):
    """Клавиатура отмены для FSM состояний"""
    return InlineKeyboardMarkup(inline_keyboard=[
        [InlineKeyboardButton(text="❌ Отмена", callback_data=cancel_callback)]
    ])


# ==================== КЛАВИАТУРЫ ДЛЯ ПРЕДМЕТОВ И РАБОТ ====================

def get_category_keyboard():
    """
    Клавиатура выбора категории работы
    Упрощено: только Упражнение, Лабораторная работа и Своя категория
    """
    PRESET_CATEGORIES = [
        "Упражнение",
        "Лабораторная работа",
        "➕ Своя категория"
    ]
    buttons = []
    for cat in PRESET_CATEGORIES:
        buttons.append([InlineKeyboardButton(text=cat, callback_data=f"cat_{cat}")])
    buttons.append([InlineKeyboardButton(text="◀️ Назад", callback_data="my_subjects")])
    return InlineKeyboardMarkup(inline_keyboard=buttons)


def get_task_status_keyboard(task_id: int, subject_id: int):
    """Клавиатура выбора статуса для работы (3 статуса)"""
    return InlineKeyboardMarkup(inline_keyboard=[
        [InlineKeyboardButton(text="🔴 Не выполнена", callback_data=f"status_{task_id}_{subject_id}_not_done")],
        [InlineKeyboardButton(text="🟡 Не сдана", callback_data=f"status_{task_id}_{subject_id}_not_submitted")],
        [InlineKeyboardButton(text="🟢 Сдана", callback_data=f"status_{task_id}_{subject_id}_submitted")],
        [InlineKeyboardButton(text="🗑 Удалить эту работу", callback_data=f"delete_task_{task_id}_{subject_id}")],
        [InlineKeyboardButton(text="◀️ Назад", callback_data=f"edit_task_{subject_id}")]
    ])


# ==================== КЛАВИАТУРЫ ДЛЯ БРИГАД ====================

def get_teams_menu_keyboard():
    """Главное меню бригад"""
    return InlineKeyboardMarkup(inline_keyboard=[
        [InlineKeyboardButton(text="Список бригад", callback_data="my_teams")],
        [InlineKeyboardButton(text="Новая бригада", callback_data="new_team_menu")],
        [InlineKeyboardButton(text="🏠 Главное меню", callback_data="back_to_main")]
    ])


def get_new_team_keyboard():
    """Клавиатура действий для новой бригады"""
    return InlineKeyboardMarkup(inline_keyboard=[
        [InlineKeyboardButton(text="Создать бригаду", callback_data="create_team")],
        [InlineKeyboardButton(text="Вступить в бригаду", callback_data="join_team")],
        [InlineKeyboardButton(text="◀️ Назад", callback_data="teams_menu")]
    ])


def get_teams_keyboard(teams):
    """Клавиатура со списком бригад пользователя"""
    buttons = []
    for team in teams:
        buttons.append([InlineKeyboardButton(text=team.name, callback_data=f"team_select_{team.id}")])
    buttons.append([
        InlineKeyboardButton(text="◀️ Назад", callback_data="teams_menu"),
        InlineKeyboardButton(text="🏠 Главное меню", callback_data="back_to_main"),
    ])
    return InlineKeyboardMarkup(inline_keyboard=buttons)


def get_team_actions_keyboard(team_id: int, team_name: str):
    """Клавиатура действий внутри бригады"""
    return InlineKeyboardMarkup(inline_keyboard=[
        [InlineKeyboardButton(text="Список работ", callback_data=f"team_tasks_{team_id}")],
        [InlineKeyboardButton(text="Добавить новую работу", callback_data=f"add_team_task_{team_id}")],
        [InlineKeyboardButton(text="Файлы бригады", callback_data=f"team_files_{team_id}_0")],
        [InlineKeyboardButton(text="🚪 Покинуть бригаду", callback_data=f"leave_team_{team_id}")],
        [
            InlineKeyboardButton(text="◀️ Назад", callback_data="my_teams"),
            InlineKeyboardButton(text="🏠 Главное меню", callback_data="back_to_main"),
        ]
    ])


def get_team_tasks_keyboard(tasks, team_id: int):
    """Клавиатура со списком командных работ"""
    buttons = []
    for task in tasks:
        status_emoji = {"not_done": "🔴", "not_submitted": "🟡", "submitted": "🟢"}.get(task.status, "🔴")
        buttons.append([InlineKeyboardButton(text=f"{status_emoji} {task.name}", callback_data=f"team_task_edit_{team_id}_{task.id}")])
    buttons.append([
        InlineKeyboardButton(text="◀️ Назад", callback_data=f"team_select_{team_id}"),
        InlineKeyboardButton(text="🏠 Главное меню", callback_data="back_to_main"),
    ])
    return InlineKeyboardMarkup(inline_keyboard=buttons)


def get_team_task_status_keyboard(task_id: int, team_id: int):
    """Клавиатура выбора статуса для командной работы (3 статуса)"""
    return InlineKeyboardMarkup(inline_keyboard=[
        [InlineKeyboardButton(text="🔴 Не выполнена", callback_data=f"team_status_{task_id}_{team_id}_not_done")],
        [InlineKeyboardButton(text="🟡 Не сдана", callback_data=f"team_status_{task_id}_{team_id}_not_submitted")],
        [InlineKeyboardButton(text="🟢 Сдана", callback_data=f"team_status_{task_id}_{team_id}_submitted")],
        [InlineKeyboardButton(text="🗑 Удалить", callback_data=f"team_delete_task_{task_id}_{team_id}")],
        [InlineKeyboardButton(text="◀️ Назад", callback_data=f"team_tasks_{team_id}")]
    ])


def get_after_action_keyboard(team_id: int):
    """Клавиатура после действия в бригаде"""
    return InlineKeyboardMarkup(inline_keyboard=[
        [InlineKeyboardButton(text="Список работ", callback_data=f"team_tasks_{team_id}")],
        [InlineKeyboardButton(text="Список бригад", callback_data="my_teams")],
        [InlineKeyboardButton(text="🏠 Главное меню", callback_data="back_to_main")]
    ])


# ==================== КЛАВИАТУРЫ ДЛЯ ФАЙЛОВ ====================

def get_subject_files_keyboard(subject_id: int, page: int = 0, total_pages: int = 1, files=None):
    """Клавиатура для файлов предмета"""
    buttons = []
    if files:
        for file in files:
            display_name = file.file_name[:35] + "..." if len(file.file_name) > 35 else file.file_name
            buttons.append([InlineKeyboardButton(text=f"📄 {display_name}", callback_data=f"view_file_{file.id}_subject_{subject_id}")])
    
    if total_pages > 1:
        nav_buttons = []
        if page > 0:
            nav_buttons.append(InlineKeyboardButton(text="◀️", callback_data=f"subject_files_page_{subject_id}_{page-1}"))
        nav_buttons.append(InlineKeyboardButton(text=f"{page+1}/{total_pages}", callback_data="ignore"))
        if page < total_pages - 1:
            nav_buttons.append(InlineKeyboardButton(text="▶️", callback_data=f"subject_files_page_{subject_id}_{page+1}"))
        if nav_buttons:
            buttons.append(nav_buttons)
    
    buttons.append([InlineKeyboardButton(text="📎 Загрузить файл", callback_data=f"upload_file_subject_{subject_id}")])
    buttons.append([
        InlineKeyboardButton(text="◀️ Назад", callback_data=f"subject_{subject_id}"),
        InlineKeyboardButton(text="🏠 Главное меню", callback_data="back_to_main"),
    ])
    return InlineKeyboardMarkup(inline_keyboard=buttons)


def get_team_files_keyboard(team_id: int, page: int = 0, total_pages: int = 1, files=None):
    """Клавиатура для файлов бригады"""
    buttons = []
    if files:
        for file in files:
            display_name = file.file_name[:35] + "..." if len(file.file_name) > 35 else file.file_name
            buttons.append([InlineKeyboardButton(text=f"📄 {display_name}", callback_data=f"view_file_{file.id}_team_{team_id}")])
    
    if total_pages > 1:
        nav_buttons = []
        if page > 0:
            nav_buttons.append(InlineKeyboardButton(text="◀️", callback_data=f"team_files_page_{team_id}_{page-1}"))
        nav_buttons.append(InlineKeyboardButton(text=f"{page+1}/{total_pages}", callback_data="ignore"))
        if page < total_pages - 1:
            nav_buttons.append(InlineKeyboardButton(text="▶️", callback_data=f"team_files_page_{team_id}_{page+1}"))
        if nav_buttons:
            buttons.append(nav_buttons)
    
    buttons.append([InlineKeyboardButton(text="📎 Загрузить файл", callback_data=f"upload_file_team_{team_id}")])
    buttons.append([
        InlineKeyboardButton(text="◀️ Назад", callback_data=f"team_select_{team_id}"),
        InlineKeyboardButton(text="🏠 Главное меню", callback_data="back_to_main"),
    ])
    return InlineKeyboardMarkup(inline_keyboard=buttons)


def get_file_view_keyboard(file_id: int, source_type: str, source_id: int):
    """Клавиатура просмотра файла"""
    buttons = []
    buttons.append([InlineKeyboardButton(text="📥 Скачать", callback_data=f"download_file_{file_id}_{source_type}_{source_id}")])
    buttons.append([InlineKeyboardButton(text="🗑 Удалить", callback_data=f"delete_file_{source_type}_{source_id}_{file_id}")])
    
    if source_type == "subject":
        buttons.append([InlineKeyboardButton(text="◀️ К файлам", callback_data=f"subject_files_{source_id}_0")])
    else:
        buttons.append([InlineKeyboardButton(text="◀️ К файлам", callback_data=f"team_files_{source_id}_0")])
    
    buttons.append([InlineKeyboardButton(text="🏠 Главное меню", callback_data="back_to_main")])
    return InlineKeyboardMarkup(inline_keyboard=buttons)


def get_cancel_upload_keyboard():
    """Клавиатура отмены загрузки файла"""
    return InlineKeyboardMarkup(inline_keyboard=[
        [InlineKeyboardButton(text="❌ Отменить загрузку", callback_data="cancel_upload")]
    ])


# ==================== КЛАВИАТУРЫ ДЛЯ НАСТРОЕК ====================

def get_settings_keyboard():
    """Клавиатура меню настроек"""
    return InlineKeyboardMarkup(inline_keyboard=[
        [InlineKeyboardButton(text="🆘 Поддержка", callback_data="support_menu")],
        [InlineKeyboardButton(text="⚠️ Сбросить все данные", callback_data="reset_data")],
        [InlineKeyboardButton(text="🏠 Главное меню", callback_data="back_to_main")]
    ])


def get_reset_confirmation_keyboard():
    """Клавиатура подтверждения сброса данных"""
    return InlineKeyboardMarkup(inline_keyboard=[
        [InlineKeyboardButton(text="✅ ДА, СБРОСИТЬ ВСЁ", callback_data="reset_confirm")],
        [InlineKeyboardButton(text="❌ ОТМЕНА", callback_data="back_to_main")]
    ])


# ==================== КЛАВИАТУРЫ ДЛЯ АДМИНА ====================

def get_admin_main_keyboard():
    """Главное меню админ-панели"""
    return InlineKeyboardMarkup(inline_keyboard=[
        [InlineKeyboardButton(text="📊 Статистика", callback_data="admin_stats")],
        [InlineKeyboardButton(text="📈 Рассылки и опросы", callback_data="admin_broadcast_log_0")],
        [InlineKeyboardButton(text="👥 Пользователи", callback_data="admin_users")],
        [InlineKeyboardButton(text="💻 Системная информация", callback_data="admin_system")],
        [InlineKeyboardButton(text="📢 Рассылка", callback_data="admin_broadcast")],
        [InlineKeyboardButton(text="🏠 Главное меню", callback_data="back_to_main")]
    ])


def get_simple_users_keyboard(page: int = 0, total_pages: int = 1):
    """Клавиатура для списка пользователей (админка)"""
    buttons = []
    nav_buttons = []
    if page > 0:
        nav_buttons.append(InlineKeyboardButton(text="Пред.", callback_data=f"admin_users_page_{page-1}"))
    nav_buttons.append(InlineKeyboardButton(text=f"{page+1}/{total_pages}", callback_data="ignore"))
    if page < total_pages - 1:
        nav_buttons.append(InlineKeyboardButton(text="След.", callback_data=f"admin_users_page_{page+1}"))
    if nav_buttons:
        buttons.append(nav_buttons)
    buttons.append(
        [InlineKeyboardButton(text="🔍 Найти по нику / ID", callback_data="admin_user_lookup_start")]
    )
    buttons.append(
        [
            InlineKeyboardButton(text="◀️ Назад", callback_data="admin_menu"),
            InlineKeyboardButton(text="🏠 Главное меню", callback_data="back_to_main"),
        ]
    )
    return InlineKeyboardMarkup(inline_keyboard=buttons)


def get_select_user_keyboard(page: int = 0, total_pages: int = 1):
    """Клавиатура выбора пользователя для рассылки"""
    from models import SessionLocal, User
    buttons = []
    session = SessionLocal()
    per_page = 5
    users = session.query(User).offset(page * per_page).limit(per_page).all()
    
    for user in users:
        username = f"@{user.username}" if user.username else f"ID:{user.telegram_id}"
        mark = "🔴" if getattr(user, "is_blocked", False) else "🟢"
        buttons.append([InlineKeyboardButton(text=f"{mark} {username}", callback_data=f"admin_broadcast_select_user_{user.telegram_id}")])
    
    session.close()
    
    nav_buttons = []
    if page > 0:
        nav_buttons.append(InlineKeyboardButton(text="Пред.", callback_data=f"admin_select_user_page_{page-1}"))
    nav_buttons.append(InlineKeyboardButton(text=f"{page+1}/{total_pages}", callback_data="ignore"))
    if page < total_pages - 1:
        nav_buttons.append(InlineKeyboardButton(text="След.", callback_data=f"admin_select_user_page_{page+1}"))
    
    if nav_buttons:
        buttons.append(nav_buttons)
    
    buttons.append([InlineKeyboardButton(text="✏️ Ввести ID вручную", callback_data="admin_broadcast_manual_id")])
    buttons.append([
        InlineKeyboardButton(text="◀️ Назад", callback_data="admin_broadcast"),
        InlineKeyboardButton(text="🏠 Главное меню", callback_data="back_to_main"),
    ])
    
    return InlineKeyboardMarkup(inline_keyboard=buttons)


def get_admin_users_keyboard(users, page: int = 0, total_pages: int = 1):
    """Клавиатура для списка пользователей с кнопками блокировки"""
    from models import User
    buttons = []
    
    for user in users:
        status_text = "не активен" if user.is_blocked else "активен"
        username = user.username or f"id{user.telegram_id}"
        mark = "🔴" if user.is_blocked else "🟢"
        
        buttons.append([InlineKeyboardButton(
            text=f"{mark} {username} · {status_text}",
            callback_data=f"user_info_{user.telegram_id}"
        )])
        
        if user.is_blocked:
            buttons.append([InlineKeyboardButton(
                text="🟢 Разблокировать", 
                callback_data=f"unblock_user_{user.telegram_id}"
            )])
        else:
            buttons.append([InlineKeyboardButton(
                text="🔴 Заблокировать", 
                callback_data=f"block_user_{user.telegram_id}"
            )])
    
    # Пагинация
    nav_buttons = []
    if page > 0:
        nav_buttons.append(InlineKeyboardButton(text="Пред.", callback_data=f"admin_users_page_{page-1}"))
    nav_buttons.append(InlineKeyboardButton(text=f"{page+1}/{total_pages}", callback_data="ignore"))
    if page < total_pages - 1:
        nav_buttons.append(InlineKeyboardButton(text="След.", callback_data=f"admin_users_page_{page+1}"))
    if nav_buttons:
        buttons.append(nav_buttons)

    buttons.append(
        [InlineKeyboardButton(text="🔍 Найти по нику / ID", callback_data="admin_user_lookup_start")]
    )
    buttons.append(
        [
            InlineKeyboardButton(text="◀️ Назад", callback_data="admin_menu"),
            InlineKeyboardButton(text="🏠 Главное меню", callback_data="back_to_main"),
        ]
    )

    return InlineKeyboardMarkup(inline_keyboard=buttons)