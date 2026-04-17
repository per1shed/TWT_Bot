from aiogram import Router, types
from aiogram.fsm.context import FSMContext
from aiogram.fsm.state import State, StatesGroup
from aiogram.types import InlineKeyboardMarkup, InlineKeyboardButton
from models import SessionLocal, User, Subject, Task, File, Team
from bot import bot

router = Router()

class TaskStates(StatesGroup):
    waiting_for_task_name = State()
    waiting_for_category = State()
    waiting_for_custom_category = State()

# ✅ ВСЕ 4 СТАТУСА
STATUS_EMOJI = {
    "not_done": "❌",
    "done_not_submitted": "✅⏳",
    "need_redo": "🔄",
    "submitted": "🎉"
}

STATUS_TEXT = {
    "not_done": "Не выполнена",
    "done_not_submitted": "Выполнена, но не сдана",
    "need_redo": "Нужно переделать",
    "submitted": "Сдана"
}

# ✅ ТОЛЬКО 2 КАТЕГОРИИ (Упражнение, Лабораторная работа)
CATEGORY_EMOJI = {
    "Упражнение": "📝",
    "Лабораторная работа": "🔬"
}

PRESET_CATEGORIES = [
    "📝 Упражнение",
    "🔬 Лабораторная работа",
    "➕ Своя категория"
]

def get_category_keyboard():
    """Клавиатура выбора категории (упрощённая)"""
    buttons = []
    for cat in PRESET_CATEGORIES:
        buttons.append([InlineKeyboardButton(text=cat, callback_data=f"cat_{cat}")])
    buttons.append([InlineKeyboardButton(text="◀️ Назад", callback_data="my_subjects")])
    return InlineKeyboardMarkup(inline_keyboard=buttons)


async def send_task_list(user_id, subject_id, message_text):
    """Отправить список задач (все сразу)"""
    session = SessionLocal()
    tasks = session.query(Task).filter_by(subject_id=subject_id).all()
    subject = session.query(Subject).filter_by(id=subject_id).first()
    
    subject_name = subject.name if subject else "Неизвестный предмет"
    
    if not tasks:
        text = f"📭 Нет задач по предмету '{subject_name}'"
    else:
        # Разделяем на классные и домашние
        classwork_tasks = [t for t in tasks if t.task_type == "classwork"]
        homework_tasks = [t for t in tasks if t.task_type == "homework"]
        
        text = f"📋 ЗАДАЧИ ПО ПРЕДМЕТУ '{subject_name}':\n\n"
        
        if classwork_tasks:
            text += "📚 КЛАССНЫЕ РАБОТЫ:\n"
            for i, task in enumerate(classwork_tasks, 1):
                status_emoji = STATUS_EMOJI.get(task.status, "❌")
                cat_emoji = CATEGORY_EMOJI.get(task.category, "📌")
                text += f"{i}. {status_emoji} {task.name}\n"
            text += "\n"
        
        if homework_tasks:
            text += "📝 ДОМАШНИЕ ЗАДАНИЯ:\n"
            for i, task in enumerate(homework_tasks, 1):
                status_emoji = STATUS_EMOJI.get(task.status, "❌")
                cat_emoji = CATEGORY_EMOJI.get(task.category, "📌")
                text += f"{i}. {status_emoji} {task.name}\n"
            text += "\n"
    
    keyboard = InlineKeyboardMarkup(inline_keyboard=[
        [InlineKeyboardButton(text="➕ Добавить задачу", callback_data=f"add_task_to_subject_{subject_id}")],
        [InlineKeyboardButton(text="✏️ Изменить статус", callback_data=f"edit_task_{subject_id}")],
        [InlineKeyboardButton(text="◀️ Назад", callback_data=f"my_subjects")],
        [InlineKeyboardButton(text="🏠 Главное меню", callback_data="back_to_main")]
    ])
    
    await bot.send_message(user_id, message_text, parse_mode="Markdown")
    await bot.send_message(user_id, text, reply_markup=keyboard)
    session.close()


@router.callback_query(lambda c: c.data == "my_tasks")
async def show_all_tasks(callback: types.CallbackQuery):
    """Показать все задачи пользователя"""
    session = SessionLocal()
    user = session.query(User).filter_by(telegram_id=callback.from_user.id).first()
    all_tasks = session.query(Task).filter_by(user_id=user.id).all()
    
    if not all_tasks:
        text = "📭 У вас пока нет задач.\n\nДобавьте их через раздел 'Мои предметы'"
        keyboard = InlineKeyboardMarkup(inline_keyboard=[
            [InlineKeyboardButton(text="📚 Мои предметы", callback_data="my_subjects")],
            [InlineKeyboardButton(text="🏠 Главное меню", callback_data="back_to_main")]
        ])
        await callback.message.edit_text(text, reply_markup=keyboard)
    else:
        text = "📚 ВСЕ ВАШИ ЗАДАЧИ:\n\n"
        for i, task in enumerate(all_tasks, 1):
            subject = session.query(Subject).filter_by(id=task.subject_id).first()
            status_emoji = STATUS_EMOJI.get(task.status, "❌")
            cat_emoji = CATEGORY_EMOJI.get(task.category, "📌")
            subject_name = subject.name if subject else "Неизвестный предмет"
            task_type_emoji = "📚" if task.task_type == "classwork" else "📝"
            text += f"{i}. {status_emoji} {task_type_emoji} {cat_emoji} *{task.name}*\n"
            text += f"   📚 {subject_name}\n"
            text += f"   📋 {task.category}\n\n"
        
        keyboard = InlineKeyboardMarkup(inline_keyboard=[
            [InlineKeyboardButton(text="📚 Мои предметы", callback_data="my_subjects")],
            [InlineKeyboardButton(text="🏠 Главное меню", callback_data="back_to_main")]
        ])
        await callback.message.edit_text(text, parse_mode="Markdown", reply_markup=keyboard)
    
    await callback.answer()
    session.close()


@router.callback_query(lambda c: c.data.startswith("add_task_to_subject_"))
async def add_task_start(callback: types.CallbackQuery, state: FSMContext):
    """Начать добавление задачи"""
    subject_id = int(callback.data.split("_")[4])
    await state.update_data(subject_id=subject_id)
    
    await callback.message.edit_text(
        "📋 Выберите тип работы:",
        reply_markup=get_category_keyboard()
    )
    await state.set_state(TaskStates.waiting_for_category)
    await callback.answer()


@router.callback_query(TaskStates.waiting_for_category, lambda c: c.data.startswith("cat_"))
async def select_category(callback: types.CallbackQuery, state: FSMContext):
    """Выбор категории задачи"""
    category = callback.data.split("cat_")[1]
    
    if category == "➕ Своя категория":
        await callback.message.edit_text(
            "📝 Введите название своей категории:\n\n"
            "Например: 'Презентация', 'Тест', 'Экзамен' и т.д."
        )
        await state.set_state(TaskStates.waiting_for_custom_category)
        await callback.answer()
        return
    
    # Убираем эмодзи из названия категории
    clean_category = category.replace("📝 ", "").replace("🔬 ", "")
    await state.update_data(category=clean_category)
    await callback.message.edit_text("📝 Введите название задачи:")
    await state.set_state(TaskStates.waiting_for_task_name)
    await callback.answer()


@router.message(TaskStates.waiting_for_custom_category)
async def save_custom_category(message: types.Message, state: FSMContext):
    """Сохранение своей категории"""
    custom_category = message.text.strip()
    if len(custom_category) > 30:
        await message.answer("❌ Название категории не должно превышать 30 символов. Попробуйте снова:")
        return
    
    await state.update_data(category=custom_category)
    await message.answer("📝 Введите название задачи:")
    await state.set_state(TaskStates.waiting_for_task_name)


@router.message(TaskStates.waiting_for_task_name)
async def save_task(message: types.Message, state: FSMContext):
    """Сохранение задачи"""
    data = await state.get_data()
    subject_id = data.get('subject_id')
    category = data.get('category', 'Упражнение')
    
    session = SessionLocal()
    user = session.query(User).filter_by(telegram_id=message.from_user.id).first()
    
    # Проверяем, существует ли предмет
    subject = session.query(Subject).filter_by(id=subject_id, user_id=user.id).first()
    if not subject:
        await message.answer(
            "❌ Предмет не найден. Пожалуйста, добавьте предмет сначала.",
            reply_markup=InlineKeyboardMarkup(inline_keyboard=[
                [InlineKeyboardButton(text="📚 Мои предметы", callback_data="my_subjects")],
                [InlineKeyboardButton(text="🏠 Главное меню", callback_data="back_to_main")]
            ])
        )
        session.close()
        await state.clear()
        return
    
    task = Task(
        name=message.text,
        category=category,
        task_type="homework",  # по умолчанию домашнее задание
        user_id=user.id,
        subject_id=subject_id,
        status="not_done"
    )
    session.add(task)
    session.commit()
    session.close()
    
    cat_emoji = CATEGORY_EMOJI.get(category, "📌")
    
    await message.answer(
        f"✅ Задача добавлена!\n\n"
        f"{cat_emoji} *{category}*\n"
        f"📝 {message.text}\n\n"
        f"Статус: {STATUS_EMOJI['not_done']} {STATUS_TEXT['not_done']}",
        parse_mode="Markdown",
        reply_markup=InlineKeyboardMarkup(inline_keyboard=[
            [InlineKeyboardButton(text="📚 Мои предметы", callback_data="my_subjects")],
            [InlineKeyboardButton(text="➕ Добавить ещё", callback_data=f"add_task_to_subject_{subject_id}")],
            [InlineKeyboardButton(text="🏠 Главное меню", callback_data="back_to_main")]
        ])
    )
    await state.clear()


@router.callback_query(lambda c: c.data.startswith("edit_task_"))
async def edit_task_status(callback: types.CallbackQuery):
    """Выбор задачи для изменения статуса"""
    subject_id = int(callback.data.split("_")[2])
    
    session = SessionLocal()
    tasks = session.query(Task).filter_by(subject_id=subject_id).all()
    
    if not tasks:
        await callback.message.edit_text(
            f"❌ Нет задач для изменения статуса.",
            reply_markup=InlineKeyboardMarkup(inline_keyboard=[
                [InlineKeyboardButton(text="➕ Добавить задачу", callback_data=f"add_task_to_subject_{subject_id}")],
                [InlineKeyboardButton(text="◀️ Назад", callback_data=f"my_subjects")]
            ])
        )
        await callback.answer()
        session.close()
        return
    
    keyboard = InlineKeyboardMarkup(inline_keyboard=[
        [InlineKeyboardButton(text=f"{task.name}", callback_data=f"select_task_{task.id}_{subject_id}")] for task in tasks
    ] + [[InlineKeyboardButton(text="◀️ Назад", callback_data=f"my_subjects")]])
    
    await callback.message.edit_text(
        "Выберите задачу для изменения статуса:",
        reply_markup=keyboard
    )
    session.close()
    await callback.answer()


@router.callback_query(lambda c: c.data.startswith("select_task_"))
async def show_task_status_options(callback: types.CallbackQuery):
    """Показать варианты статусов для задачи"""
    parts = callback.data.split("_")
    task_id = int(parts[2])
    subject_id = int(parts[3])
    
    from keyboards.inline import get_task_status_keyboard
    await callback.message.edit_text(
        "Выберите новый статус:",
        reply_markup=get_task_status_keyboard(task_id, subject_id)
    )
    await callback.answer()


@router.callback_query(lambda c: c.data.startswith("status_"))
async def update_task_status(callback: types.CallbackQuery):
    """Обновление статуса задачи"""
    callback_data = callback.data
    parts = callback_data.split("_")
    
    print(f"DEBUG: callback.data = {callback_data}")
    
    if len(parts) < 4:
        await callback.answer("Ошибка формата данных", show_alert=True)
        return
    
    try:
        task_id = int(parts[1])
        subject_id = int(parts[2])
        status_key = parts[3]
    except (IndexError, ValueError) as e:
        await callback.answer(f"Ошибка разбора данных: {e}", show_alert=True)
        return
    
    print(f"DEBUG: status_key = {status_key}")
    
    # Расширенный маппинг статусов
    STATUS_MAP = {
        "not_done": "not_done",
        "done_not_submitted": "done_not_submitted",
        "need_redo": "need_redo",
        "submitted": "submitted",
        "done": "done_not_submitted",
        "need": "need_redo",
        "submit": "submitted",
        "not": "not_done",
    }
    
    status = STATUS_MAP.get(status_key)
    
    if not status:
        await callback.answer(f"Неизвестный статус: {status_key}", show_alert=True)
        return
    
    session = SessionLocal()
    task = session.query(Task).filter_by(id=task_id).first()
    
    if not task:
        await callback.answer("Задача не найдена", show_alert=True)
        session.close()
        return
    
    # ✅ Сохраняем данные ДО закрытия сессии
    task_name = task.name
    task.status = status
    session.commit()
    session.close()
    
    status_emoji = STATUS_EMOJI.get(status, "❌")
    status_text = STATUS_TEXT.get(status, "Неизвестно")
    
    await callback.message.edit_text(
        f"✅ Статус задачи '*{task_name}*' обновлен на: {status_emoji} {status_text}",
        parse_mode="Markdown",
        reply_markup=InlineKeyboardMarkup(inline_keyboard=[
            [InlineKeyboardButton(text="📚 Мои предметы", callback_data="my_subjects")],
            [InlineKeyboardButton(text="🏠 Главное меню", callback_data="back_to_main")]
        ])
    )
    await callback.answer()


@router.callback_query(lambda c: c.data.startswith("delete_task_"))
async def delete_task(callback: types.CallbackQuery):
    """Удаление задачи"""
    parts = callback.data.split("_")
    if len(parts) >= 3:
        task_id = int(parts[2])
        subject_id = int(parts[3]) if len(parts) > 3 else None
    else:
        await callback.answer("Ошибка формата данных", show_alert=True)
        return
    
    session = SessionLocal()
    task = session.query(Task).filter_by(id=task_id).first()
    
    if task:
        task_name = task.name
        session.delete(task)
        session.commit()
        
        await callback.message.edit_text(
            f"🗑 Задача '*{task_name}*' удалена!",
            parse_mode="Markdown",
            reply_markup=InlineKeyboardMarkup(inline_keyboard=[
                [InlineKeyboardButton(text="📚 Мои предметы", callback_data="my_subjects")],
                [InlineKeyboardButton(text="🏠 Главное меню", callback_data="back_to_main")]
            ])
        )
    
    session.close()
    await callback.answer()


async def notify_user(user_id, message_text, send_menu=False):
    """Уведомление конкретного пользователя"""
    try:
        await bot.send_message(user_id, message_text, parse_mode="Markdown")
        
        if send_menu:
            from keyboards.inline import get_main_keyboard
            await bot.send_message(
                user_id,
                "📋 Главное меню:",
                reply_markup=get_main_keyboard(user_id)
            )
    except Exception as e:
        print(f"Не удалось отправить сообщение пользователю {user_id}: {e}")


@router.callback_query(lambda c: c.data == "my_files_and_tasks")
async def my_files_and_tasks(callback: types.CallbackQuery):
    """Показать все файлы и задачи пользователя (группировка по предметам/бригадам)"""
    session = SessionLocal()
    user = session.query(User).filter_by(telegram_id=callback.from_user.id).first()
    
    if not user:
        await callback.answer("Пользователь не найден", show_alert=True)
        session.close()
        return
    
    # Получаем все предметы пользователя
    subjects = session.query(Subject).filter_by(user_id=user.id).all()
    
    # Получаем все бригады пользователя
    teams = user.teams
    
    # Формируем текст
    text = "📁 МОИ ФАЙЛЫ И РАБОТЫ\n\n"
    
    # ===== ЗАДАЧИ ПО ПРЕДМЕТАМ =====
    if subjects:
        text += "📝 РАБОТЫ ПО ПРЕДМЕТАМ:\n"
        for subject in subjects:
            # Получаем задачи предмета
            subject_tasks = session.query(Task).filter_by(subject_id=subject.id, user_id=user.id).all()
            if subject_tasks:
                # Сортируем: сначала невыполненные
                not_done = [t for t in subject_tasks if t.status == "not_done"]
                done = [t for t in subject_tasks if t.status != "not_done"]
                sorted_tasks = not_done + done
                
                text += f"\n📘 {subject.name}:\n"
                for task in sorted_tasks:
                    status_emoji = STATUS_EMOJI.get(task.status, "❌")
                    text += f"   {status_emoji} {task.name} | {task.category}\n"
    else:
        text += "📝 ЗАДАЧИ: нет\n"
    
    text += "\n"
    
    # ===== ФАЙЛЫ ПО ПРЕДМЕТАМ =====
    if subjects:
        text += "📚 ФАЙЛЫ ПРЕДМЕТОВ:\n"
        for subject in subjects:
            subject_files = session.query(File).filter_by(subject_id=subject.id, uploaded_by=user.id).all()
            if subject_files:
                text += f"\n📘 {subject.name}:\n"
                for file in subject_files:
                    file_size_kb = file.file_size / 1024 if file.file_size else 0
                    size_str = f"{file_size_kb:.1f} KB" if file_size_kb < 1024 else f"{file_size_kb/1024:.1f} MB"
                    text += f"   📄 {file.file_name} ({size_str})\n"
                    text += f"   🔗 /download_{file.id}\n"
    else:
        text += "📚 ФАЙЛЫ ПРЕДМЕТОВ: нет\n"
    
    # ===== ФАЙЛЫ БРИГАД =====
    if teams:
        text += "\n👥 ФАЙЛЫ БРИГАД:\n"
        for team in teams:
            team_files = session.query(File).filter_by(team_id=team.id).all()
            if team_files:
                text += f"\n👥 {team.name}:\n"
                for file in team_files:
                    uploader = session.query(User).filter_by(id=file.uploaded_by).first()
                    uploader_name = uploader.username if uploader else "?"
                    file_size_kb = file.file_size / 1024 if file.file_size else 0
                    size_str = f"{file_size_kb:.1f} KB" if file_size_kb < 1024 else f"{file_size_kb/1024:.1f} MB"
                    text += f"   📄 {file.file_name} ({size_str}) от @{uploader_name}\n"
                    text += f"   🔗 /download_{file.id}\n"
    else:
        text += "\n👥 ФАЙЛЫ БРИГАД: нет\n"
    
    # Клавиатура (без кнопки "◀️ Назад", так как она дублирует "🏠 Главное меню")
    keyboard = InlineKeyboardMarkup(inline_keyboard=[
        [InlineKeyboardButton(text="📎 Загрузить файл", callback_data="upload_file_menu")],
        [InlineKeyboardButton(text="➕ Новая работа", callback_data="add_task_quick")],
        [InlineKeyboardButton(text="🏠 Главное меню", callback_data="back_to_main")]
    ])
    
    await callback.message.edit_text(text, reply_markup=keyboard)
    session.close()
    await callback.answer()


@router.callback_query(lambda c: c.data == "upload_file_menu")
async def upload_file_menu(callback: types.CallbackQuery):
    """Меню выбора куда загрузить файл"""
    session = SessionLocal()
    user = session.query(User).filter_by(telegram_id=callback.from_user.id).first()
    subjects = session.query(Subject).filter_by(user_id=user.id).all()
    teams = user.teams
    
    keyboard_buttons = []
    
    if subjects:
        keyboard_buttons.append([InlineKeyboardButton(text="📚 В предмет", callback_data="upload_to_subject_select")])
    if teams:
        keyboard_buttons.append([InlineKeyboardButton(text="👥 В бригаду", callback_data="upload_to_team_select")])
    
    if not keyboard_buttons:
        keyboard_buttons.append([InlineKeyboardButton(text="❌ Нет предметов и бригад", callback_data="ignore")])
    
    keyboard_buttons.append([InlineKeyboardButton(text="◀️ Назад", callback_data="my_files_and_tasks")])
    
    await callback.message.edit_text(
        "📎 КУДА ЗАГРУЗИТЬ ФАЙЛ?\n\n"
        "Выберите место для загрузки:",
        reply_markup=InlineKeyboardMarkup(inline_keyboard=keyboard_buttons)
    )
    session.close()
    await callback.answer()


@router.callback_query(lambda c: c.data == "upload_to_subject_select")
async def upload_to_subject_select(callback: types.CallbackQuery):
    """Выбор предмета для загрузки файла"""
    session = SessionLocal()
    user = session.query(User).filter_by(telegram_id=callback.from_user.id).first()
    subjects = session.query(Subject).filter_by(user_id=user.id).all()
    
    buttons = []
    for subject in subjects:
        buttons.append([InlineKeyboardButton(text=f"📘 {subject.name}", callback_data=f"upload_file_subject_{subject.id}")])
    buttons.append([InlineKeyboardButton(text="◀️ Назад", callback_data="upload_file_menu")])
    
    await callback.message.edit_text(
        "📚 ВЫБЕРИТЕ ПРЕДМЕТ:\n\n"
        "В какой предмет загрузить файл?",
        reply_markup=InlineKeyboardMarkup(inline_keyboard=buttons)
    )
    session.close()
    await callback.answer()


@router.callback_query(lambda c: c.data == "upload_to_team_select")
async def upload_to_team_select(callback: types.CallbackQuery):
    """Выбор бригады для загрузки файла"""
    session = SessionLocal()
    user = session.query(User).filter_by(telegram_id=callback.from_user.id).first()
    teams = user.teams
    
    buttons = []
    for team in teams:
        buttons.append([InlineKeyboardButton(text=f"👥 {team.name}", callback_data=f"upload_file_team_{team.id}")])
    buttons.append([InlineKeyboardButton(text="◀️ Назад", callback_data="upload_file_menu")])
    
    await callback.message.edit_text(
        "👥 ВЫБЕРИТЕ БРИГАДУ:\n\n"
        "В какую бригаду загрузить файл?",
        reply_markup=InlineKeyboardMarkup(inline_keyboard=buttons)
    )
    session.close()
    await callback.answer()


@router.callback_query(lambda c: c.data == "add_task_quick")
async def add_task_quick(callback: types.CallbackQuery, state: FSMContext):
    """Быстрое добавление задачи (выбор предмета)"""
    session = SessionLocal()
    user = session.query(User).filter_by(telegram_id=callback.from_user.id).first()
    subjects = session.query(Subject).filter_by(user_id=user.id).all()
    
    if not subjects:
        await callback.message.edit_text(
            "❌ У вас нет предметов.\n\n"
            "Сначала создайте предмет в разделе «Мои предметы».",
            reply_markup=InlineKeyboardMarkup(inline_keyboard=[
                [InlineKeyboardButton(text="📚 Мои предметы", callback_data="my_subjects")],
                [InlineKeyboardButton(text="◀️ Назад", callback_data="my_files_and_tasks")]
            ])
        )
        session.close()
        await callback.answer()
        return
    
    buttons = []
    for subject in subjects:
        buttons.append([InlineKeyboardButton(text=f"📘 {subject.name}", callback_data=f"quick_add_task_{subject.id}")])
    buttons.append([InlineKeyboardButton(text="◀️ Назад", callback_data="my_files_and_tasks")])
    
    await callback.message.edit_text(
        "➕ НОВАЯ РАБОТА\n\n"
        "Выберите предмет:",
        reply_markup=InlineKeyboardMarkup(inline_keyboard=buttons)
    )
    session.close()
    await callback.answer()


@router.callback_query(lambda c: c.data.startswith("quick_add_task_"))
async def quick_add_task_subject_selected(callback: types.CallbackQuery, state: FSMContext):
    """Предмет выбран, запрашиваем название задачи"""
    subject_id = int(callback.data.split("_")[3])
    await state.update_data(subject_id=subject_id)
    
    await callback.message.edit_text(
        "📝 Введите название задачи:",
        reply_markup=InlineKeyboardMarkup(inline_keyboard=[
            [InlineKeyboardButton(text="❌ Отмена", callback_data="my_files_and_tasks")]
        ])
    )
    await state.set_state(TaskStates.waiting_for_task_name)
    await callback.answer()


@router.message(lambda msg: msg.text and msg.text.startswith("/download_"))
async def download_file_by_command(message: types.Message):
    """Скачать файл по команде /download_123"""
    try:
        file_id = int(message.text.split("_")[1])
    except (IndexError, ValueError):
        await message.answer("❌ Неверный формат. Используйте: /download_123")
        return
    
    session = SessionLocal()
    user = session.query(User).filter_by(telegram_id=message.from_user.id).first()
    file = session.query(File).filter_by(id=file_id).first()
    
    if not file:
        await message.answer("❌ Файл не найден")
        session.close()
        return
    
    # Проверяем доступ к файлу
    has_access = False
    
    # Личный файл пользователя
    if file.uploaded_by == user.id:
        has_access = True
    
    # Файл из предмета пользователя
    elif file.subject_id:
        subject = session.query(Subject).filter_by(id=file.subject_id, user_id=user.id).first()
        if subject:
            has_access = True
    
    # Файл из бригады пользователя
    elif file.team_id:
        if file.team_id in [team.id for team in user.teams]:
            has_access = True
    
    if not has_access:
        await message.answer("❌ У вас нет доступа к этому файлу")
        session.close()
        return
    
    # Отправляем файл
    try:
        await bot.send_document(
            message.from_user.id,
            file.file_id,
            caption=f"📄 {file.file_name}"
        )
    except Exception as e:
        await message.answer(f"❌ Ошибка при скачивании: {e}")
    
    session.close()


@router.callback_query(lambda c: c.data == "download_latest_file")
async def download_latest_file(callback: types.CallbackQuery):
    """Скачать последний загруженный файл"""
    session = SessionLocal()
    user = session.query(User).filter_by(telegram_id=callback.from_user.id).first()
    
    # Получаем личные файлы
    personal_files = session.query(File).filter_by(uploaded_by=user.id).filter(File.subject_id.isnot(None)).all()
    
    # Получаем файлы из бригад
    team_ids = [team.id for team in user.teams]
    team_files = session.query(File).filter(File.team_id.in_(team_ids)).all() if team_ids else []
    
    all_files = personal_files + team_files
    
    if not all_files:
        await callback.answer("У вас нет файлов", show_alert=True)
        session.close()
        return
    
    # Сортируем по дате и берём последний
    all_files.sort(key=lambda x: x.uploaded_at, reverse=True)
    latest_file = all_files[0]
    
    try:
        await bot.send_document(
            callback.from_user.id,
            latest_file.file_id,
            caption=f"📄 {latest_file.file_name}\n📅 Загружен: {latest_file.uploaded_at.strftime('%d.%m.%Y %H:%M')}"
        )
        await callback.answer("✅ Файл отправлен!")
    except Exception as e:
        await callback.answer(f"❌ Ошибка: {e}", show_alert=True)
    
    session.close()