from aiogram import Router, types
from aiogram.fsm.context import FSMContext
from aiogram.fsm.state import State, StatesGroup
from aiogram.types import InlineKeyboardMarkup, InlineKeyboardButton
from models import SessionLocal, User, Subject, Task
from datetime import datetime, timedelta
from keyboards.inline import get_date_calendar_keyboard, get_time_keyboard, get_main_keyboard
from bot import bot

router = Router()

class TaskStates(StatesGroup):
    waiting_for_task_name = State()
    waiting_for_category = State()
    waiting_for_custom_category = State()
    waiting_for_deadline_date = State()
    waiting_for_deadline_time = State()
    waiting_for_remind_time = State()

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

# Правильное соответствие статусов - callback_key совпадает с тем, что отправляет кнопка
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

def get_category_keyboard():
    buttons = []
    for cat in PRESET_CATEGORIES:
        buttons.append([InlineKeyboardButton(text=cat, callback_data=f"cat_{cat}")])
    buttons.append([InlineKeyboardButton(text="🔙 Назад", callback_data="my_subjects")])
    return InlineKeyboardMarkup(inline_keyboard=buttons)

def get_remind_time_keyboard(deadline):
    now = datetime.now()
    buttons = []
    for name, minutes in REMIND_OPTIONS:
        remind_time = deadline - timedelta(minutes=minutes)
        if remind_time > now:
            buttons.append([InlineKeyboardButton(text=name, callback_data=f"remind_{minutes}")])
    buttons.append([InlineKeyboardButton(text="⏭️ Без напоминания", callback_data="remind_none")])
    return InlineKeyboardMarkup(inline_keyboard=buttons)

async def send_task_list(user_id, subject_id, task_type, message_text):
    session = SessionLocal()
    tasks = session.query(Task).filter_by(subject_id=subject_id, task_type=task_type).all()
    subject = session.query(Subject).filter_by(id=subject_id).first()
    
    type_text = "📚 Классные работы" if task_type == "classwork" else "📝 Домашние задания"
    subject_name = subject.name if subject else "Неизвестный предмет"
    
    if not tasks:
        text = f"📭 Нет {type_text.lower()} по предмету '{subject_name}'"
    else:
        text = f"{type_text} по предмету '{subject_name}':\n\n"
        for i, task in enumerate(tasks, 1):
            status_emoji = STATUS_EMOJI.get(task.status, "❌")
            cat_emoji = CATEGORY_EMOJI.get(task.category, "📌")
            text += f"{i}. {status_emoji} {cat_emoji} {task.name}\n"
            if task.deadline:
                text += f"   📅 Дедлайн: {format_deadline(task.deadline)}\n"
    
    keyboard = InlineKeyboardMarkup(inline_keyboard=[
        [InlineKeyboardButton(text="➕ Добавить работу", callback_data=f"add_task_to_subject_{subject_id}_{task_type}")],
        [InlineKeyboardButton(text="✏️ Изменить статус", callback_data=f"edit_task_{subject_id}_{task_type}")],
        [InlineKeyboardButton(text="🔙 Назад", callback_data=f"subject_{subject_id}")]
    ])
    
    # Используем единого бота вместо создания нового
    await bot.send_message(user_id, message_text, parse_mode="Markdown")
    await bot.send_message(user_id, text, reply_markup=keyboard)
    # НЕ вызываем bot.session.close()
    session.close()

@router.callback_query(lambda c: c.data == "my_tasks")
async def show_all_tasks(callback: types.CallbackQuery):
    session = SessionLocal()
    user = session.query(User).filter_by(telegram_id=callback.from_user.id).first()
    all_tasks = session.query(Task).filter_by(user_id=user.id).all()
    
    if not all_tasks:
        text = "📭 У вас пока нет работ.\n\nДобавьте их через раздел 'Мои предметы'"
        keyboard = InlineKeyboardMarkup(inline_keyboard=[
            [InlineKeyboardButton(text="📚 Мои предметы", callback_data="my_subjects")],
            [InlineKeyboardButton(text="🔙 В главное меню", callback_data="back_to_main")]
        ])
        await callback.message.edit_text(text, reply_markup=keyboard)
    else:
        text = "📚 *Все ваши работы:*\n\n"
        for i, task in enumerate(all_tasks, 1):
            subject = session.query(Subject).filter_by(id=task.subject_id).first()
            status_emoji = STATUS_EMOJI.get(task.status, "❌")
            cat_emoji = CATEGORY_EMOJI.get(task.category, "📌")
            task_type_emoji = "📚" if task.task_type == "classwork" else "📝"
            subject_name = subject.name if subject else "Неизвестный предмет"
            text += f"{i}. {status_emoji} {task_type_emoji} {cat_emoji} *{task.name}*\n"
            text += f"   📚 Предмет: {subject_name}\n"
            text += f"   📋 Категория: {task.category}\n"
            if task.deadline:
                text += f"   📅 Дедлайн: {format_deadline(task.deadline)}\n"
            text += "\n"
        
        keyboard = InlineKeyboardMarkup(inline_keyboard=[
            [InlineKeyboardButton(text="📚 Мои предметы", callback_data="my_subjects")],
            [InlineKeyboardButton(text="🔙 В главное меню", callback_data="back_to_main")]
        ])
        await callback.message.edit_text(text, parse_mode="Markdown", reply_markup=keyboard)
    
    await callback.answer()
    session.close()

@router.callback_query(lambda c: c.data.startswith("subject_tasks_"))
async def show_tasks_by_type(callback: types.CallbackQuery):
    parts = callback.data.split("_")
    subject_id = int(parts[2])
    task_type = parts[3]
    
    session = SessionLocal()
    tasks = session.query(Task).filter_by(subject_id=subject_id, task_type=task_type).all()
    subject = session.query(Subject).filter_by(id=subject_id).first()
    
    type_text = "📚 Классные работы" if task_type == "classwork" else "📝 Домашние задания"
    subject_name = subject.name if subject else "Неизвестный предмет"
    
    if not tasks:
        text = f"📭 Нет {type_text.lower()} по предмету '{subject_name}'"
    else:
        text = f"{type_text} по предмету '{subject_name}':\n\n"
        for i, task in enumerate(tasks, 1):
            status_emoji = STATUS_EMOJI.get(task.status, "❌")
            cat_emoji = CATEGORY_EMOJI.get(task.category, "📌")
            text += f"{i}. {status_emoji} {cat_emoji} {task.name}\n"
            if task.deadline:
                text += f"   📅 Дедлайн: {format_deadline(task.deadline)}\n"
    
    keyboard = InlineKeyboardMarkup(inline_keyboard=[
        [InlineKeyboardButton(text="➕ Добавить работу", callback_data=f"add_task_to_subject_{subject_id}_{task_type}")],
        [InlineKeyboardButton(text="✏️ Изменить статус", callback_data=f"edit_task_{subject_id}_{task_type}")],
        [InlineKeyboardButton(text="🔙 Назад", callback_data=f"subject_{subject_id}")]
    ])
    
    await callback.message.edit_text(text, reply_markup=keyboard)
    await callback.answer()
    session.close()

@router.callback_query(lambda c: c.data.startswith("add_task_to_subject_"))
async def add_task_start(callback: types.CallbackQuery, state: FSMContext):
    parts = callback.data.split("_")
    subject_id = int(parts[4])
    task_type = parts[5]
    await state.update_data(subject_id=subject_id, task_type=task_type)
    
    await callback.message.edit_text(
        "📋 Выберите тип работы:",
        reply_markup=get_category_keyboard()
    )
    await state.set_state(TaskStates.waiting_for_category)
    await callback.answer()

@router.callback_query(lambda c: c.data.startswith("add_task_type_"))
async def add_task_type_start(callback: types.CallbackQuery, state: FSMContext):
    subject_id = int(callback.data.split("_")[3])
    await state.update_data(subject_id=subject_id)
    
    keyboard = InlineKeyboardMarkup(inline_keyboard=[
        [InlineKeyboardButton(text="📚 Классная работа", callback_data=f"task_type_classwork_{subject_id}")],
        [InlineKeyboardButton(text="📝 Домашнее задание", callback_data=f"task_type_homework_{subject_id}")],
        [InlineKeyboardButton(text="🔙 Назад", callback_data=f"subject_{subject_id}")]
    ])
    
    await callback.message.edit_text(
        "📋 Выберите тип работы:",
        reply_markup=keyboard
    )
    await callback.answer()

@router.callback_query(lambda c: c.data.startswith("task_type_"))
async def select_task_type(callback: types.CallbackQuery, state: FSMContext):
    parts = callback.data.split("_")
    task_type = parts[2]
    subject_id = int(parts[3])
    await state.update_data(subject_id=subject_id, task_type=task_type)
    
    await callback.message.edit_text(
        "📋 Выберите тип работы:",
        reply_markup=get_category_keyboard()
    )
    await state.set_state(TaskStates.waiting_for_category)
    await callback.answer()

@router.callback_query(TaskStates.waiting_for_category, lambda c: c.data.startswith("cat_"))
async def select_category(callback: types.CallbackQuery, state: FSMContext):
    category = callback.data.split("cat_")[1]
    
    if category == "➕ Своя категория":
        await callback.message.edit_text("📝 Введите название своей категории:")
        await state.set_state(TaskStates.waiting_for_custom_category)
        await callback.answer()
        return
    
    clean_category = category.replace("📝 ", "").replace("🔬 ", "").replace("📖 ", "").replace("📊 ", "").replace("✏️ ", "").replace("🎓 ", "").replace("📹 ", "")
    await state.update_data(category=clean_category)
    await callback.message.edit_text("📝 Введите название работы:")
    await state.set_state(TaskStates.waiting_for_task_name)
    await callback.answer()

@router.message(TaskStates.waiting_for_custom_category)
async def save_custom_category(message: types.Message, state: FSMContext):
    await state.update_data(category=message.text.strip())
    await message.answer("📝 Введите название работы:")
    await state.set_state(TaskStates.waiting_for_task_name)

@router.message(TaskStates.waiting_for_task_name)
async def save_task(message: types.Message, state: FSMContext):
    data = await state.get_data()
    subject_id = data.get('subject_id')
    task_type = data.get('task_type', 'classwork')
    category = data.get('category', 'Упражнение')
    
    session = SessionLocal()
    user = session.query(User).filter_by(telegram_id=message.from_user.id).first()
    
    task = Task(
        name=message.text,
        category=category,
        task_type=task_type,
        user_id=user.id,
        subject_id=subject_id,
        status="not_done"
    )
    session.add(task)
    session.commit()
    task_id = task.id
    session.close()
    
    # ✅ ВАЖНО: сохраняем task_id в состояние
    await state.update_data(task_id=task_id)
    
    cat_emoji = CATEGORY_EMOJI.get(category, "📌")
    type_text = "📚 Классная работа" if task_type == "classwork" else "📝 Домашнее задание"
    
    await message.answer(
        f"✅ {type_text} добавлена!\n\n"
        f"{cat_emoji} *{category}*\n"
        f"📝 {message.text}\n\n"
        f"Статус: {STATUS_EMOJI['not_done']} Не выполнена\n\n"
        f"📅 Хотите установить дату сдачи?",
        parse_mode="Markdown",
        reply_markup=InlineKeyboardMarkup(inline_keyboard=[
            [InlineKeyboardButton(text="📅 Установить дедлайн", callback_data=f"set_deadline_task_{task_id}")],
            [InlineKeyboardButton(text="⏭️ Пропустить", callback_data=f"skip_deadline_task_{subject_id}_{task_type}")]
        ])
    )
    # ❌ НЕ НАДО очищать состояние здесь!
    # await state.clear()  # ← УБРАТЬ ЭТУ СТРОКУ!

@router.callback_query(lambda c: c.data.startswith("set_deadline_task_"))
async def set_deadline_task(callback: types.CallbackQuery, state: FSMContext):
    task_id = int(callback.data.split("_")[3])
    await state.update_data(task_id=task_id)  # ← ДОЛЖНО БЫТЬ
    await state.update_data(is_team=False)    # ← МОЖЕТ БЫТЬ НЕ ОБЯЗАТЕЛЬНО
    
    now = datetime.now()
    await callback.message.edit_text(
        "📅 Выберите дату сдачи (🚫 - прошедшие даты недоступны):",
        reply_markup=get_date_calendar_keyboard(now.year, now.month)
    )
    await state.set_state(TaskStates.waiting_for_deadline_date)

@router.callback_query(lambda c: c.data.startswith("date_"))
async def handle_date_selection(callback: types.CallbackQuery, state: FSMContext):
    data = callback.data
    now = datetime.now()
    
    if data == "skip_deadline":
        task_data = await state.get_data()
        task_id = task_data.get('task_id')
        session = SessionLocal()
        task = session.query(Task).filter_by(id=task_id).first()
        if task:
            subject_id = task.subject_id
            task_type = task.task_type
        session.close()
        await send_task_list(
            callback.from_user.id,
            subject_id,
            task_type,
            "✅ Работа добавлена! Что дальше?"
        )
        await state.clear()
        await callback.answer()
        return
    
    if data == "date_today":
        selected_date = now.replace(hour=0, minute=0, second=0, microsecond=0)
        await state.update_data(deadline_date=selected_date)
        await callback.message.edit_text(
            f"📅 Выбрана дата: *{selected_date.strftime('%d.%m.%Y')}*\n\n"
            f"🕐 Выберите время сдачи (🚫 - прошедшее время недоступно):",
            parse_mode="Markdown",
            reply_markup=get_time_keyboard(selected_date)
        )
        await state.set_state(TaskStates.waiting_for_deadline_time)
        await callback.answer()
        return
    
    if data.startswith("date_prev_") or data.startswith("date_next_"):
        parts = data.split("_")
        year = int(parts[2])
        month = int(parts[3])
        if data.startswith("date_prev_"):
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
    
    if data.startswith("date_day_"):
        day = int(data.split("_")[2])
        task_data = await state.get_data()
        year = task_data.get('calendar_year', now.year)
        month = task_data.get('calendar_month', now.month)
        selected_date = datetime(year, month, day)
        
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
        await state.set_state(TaskStates.waiting_for_deadline_time)
        await callback.answer()
        return
    
    if data.startswith("date_time_"):
        time_str = data.split("_")[2]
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
        await state.set_state(TaskStates.waiting_for_remind_time)
        await callback.answer()
        return

@router.callback_query(lambda c: c.data.startswith("skip_deadline_task_"))
async def skip_deadline_task(callback: types.CallbackQuery):
    parts = callback.data.split("_")
    subject_id = int(parts[3])
    task_type = parts[4]
    await send_task_list(
        callback.from_user.id,
        subject_id,
        task_type,
        "✅ Работа добавлена! Что дальше?"
    )
    await callback.answer()

@router.callback_query(TaskStates.waiting_for_remind_time, lambda c: c.data.startswith("remind_"))
async def process_remind_time(callback: types.CallbackQuery, state: FSMContext):
    from keyboards.inline import get_main_keyboard
    
    task_data = await state.get_data()
    task_id = task_data.get('task_id')
    deadline = task_data.get('deadline')
    now = datetime.now()
    
    # Проверяем, что task_id существует в состоянии
    if not task_id:
        await callback.message.edit_text(
            "⚠️ Техническая ошибка: идентификатор работы не найден.\n\n"
            "Пожалуйста, попробуйте добавить работу заново.",
            reply_markup=get_main_keyboard()
        )
        await state.clear()
        await callback.answer()
        return
    
    remind_minutes = None
    if callback.data != "remind_none":
        remind_minutes = int(callback.data.split("_")[1])
        remind_time = deadline - timedelta(minutes=remind_minutes)
        
        if remind_time < now:
            await callback.message.edit_text(
                f"❌ Время напоминания ({remind_time.strftime('%d.%m.%Y %H:%M')}) уже прошло!\n\n"
                f"Пожалуйста, выберите меньшее время до сдачи.",
                reply_markup=get_remind_time_keyboard(deadline)
            )
            await callback.answer()
            return
    
    session = SessionLocal()
    task = session.query(Task).filter_by(id=task_id).first()
    
    if not task:
        session.close()
        # ЭТА ОШИБКА НЕ ДОЛЖНА ВОЗНИКАТЬ В НОРМАЛЬНОЙ СИТУАЦИИ
        # Если она возникает - значит проблема в коде
        await callback.message.edit_text(
            "⚠️ Техническая ошибка: работа не найдена в базе данных.\n\n"
            f"ID работы: {task_id}\n\n"
            "Пожалуйста, добавьте работу заново и сообщите разработчику об этой ошибке.",
            reply_markup=get_main_keyboard()
        )
        await state.clear()
        await callback.answer()
        return
    
    # Нормальное выполнение
    task.deadline = deadline
    task.remind_minutes = remind_minutes
    session.commit()
    subject_id = task.subject_id
    task_type = task.task_type
    session.close()
    
    remind_text = f"за {remind_minutes} минут" if remind_minutes else "не будет"
    await send_task_list(
        callback.from_user.id,
        subject_id,
        task_type,
        f"✅ Дедлайн установлен!\n\n📅 До сдачи: {deadline.strftime('%d.%m.%Y %H:%M')}\n"
        f"⏰ Напоминание: {remind_text}"
    )
    await state.clear()
    await callback.answer()

@router.callback_query(lambda c: c.data.startswith("edit_task_"))
async def edit_task_status(callback: types.CallbackQuery):
    parts = callback.data.split("_")
    subject_id = int(parts[2])
    task_type = parts[3]
    
    session = SessionLocal()
    tasks = session.query(Task).filter_by(subject_id=subject_id, task_type=task_type).all()
    
    if not tasks:
        await callback.message.edit_text(
            f"❌ Нет работ для изменения статуса.\n\nДобавьте работу для этого предмета.",
            reply_markup=InlineKeyboardMarkup(inline_keyboard=[
                [InlineKeyboardButton(text="➕ Добавить работу", callback_data=f"add_task_to_subject_{subject_id}_{task_type}")],
                [InlineKeyboardButton(text="🔙 Назад", callback_data=f"subject_{subject_id}")]
            ])
        )
        await callback.answer()
        session.close()
        return
    
    keyboard = InlineKeyboardMarkup(inline_keyboard=[
        [InlineKeyboardButton(text=f"{task.name}", callback_data=f"select_task_{task.id}_{subject_id}_{task_type}")] for task in tasks
    ] + [[InlineKeyboardButton(text="🔙 Назад", callback_data=f"subject_tasks_{subject_id}_{task_type}")]])
    
    await callback.message.edit_text(
        "Выберите работу для изменения статуса:",
        reply_markup=keyboard
    )
    session.close()
    await callback.answer()

@router.callback_query(lambda c: c.data.startswith("select_task_"))
async def show_task_status_options(callback: types.CallbackQuery):
    parts = callback.data.split("_")
    task_id = int(parts[2])
    subject_id = int(parts[3])
    task_type = parts[4]
    
    from keyboards.inline import get_task_status_keyboard
    await callback.message.edit_text(
        "Выберите новый статус:",
        reply_markup=get_task_status_keyboard(task_id, subject_id, task_type)
    )
    await callback.answer()

@router.callback_query(lambda c: c.data.startswith("status_"))
async def update_task_status(callback: types.CallbackQuery):
    # Формат: status_{task_id}_{subject_id}_{task_type}_{status}
    callback_data = callback.data
    print(f"DEBUG: callback.data = {callback_data}")
    
    # Извлекаем части
    parts = callback_data.split("_")
    
    if len(parts) >= 4:
        task_id = int(parts[1])
        subject_id = int(parts[2])
        task_type = parts[3]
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
    task = session.query(Task).filter_by(id=task_id).first()
    
    if task:
        task.status = status
        session.commit()
        
        await send_task_list(
            callback.from_user.id,
            subject_id,
            task_type,
            f"✅ Статус работы '{task.name}' обновлен на: {status_emoji} {status_text}"
        )
    
    session.close()
    await callback.answer()

@router.callback_query(lambda c: c.data.startswith("delete_task_"))
async def delete_task(callback: types.CallbackQuery):
    parts = callback.data.split("_")
    if len(parts) >= 4:
        task_id = int(parts[2])
        subject_id = int(parts[3])
        task_type = parts[4] if len(parts) > 4 else "classwork"
    else:
        await callback.answer("Ошибка формата данных", show_alert=True)
        return
    
    session = SessionLocal()
    task = session.query(Task).filter_by(id=task_id).first()
    
    if task:
        task_name = task.name
        session.delete(task)
        session.commit()
        
        await send_task_list(
            callback.from_user.id,
            subject_id,
            task_type,
            f"🗑 Работа '{task_name}' удалена!"
        )
    
    session.close()
    await callback.answer()

@router.callback_query(lambda c: c.data == "homework_tasks")
async def show_homework_tasks(callback: types.CallbackQuery):
    session = SessionLocal()
    user = session.query(User).filter_by(telegram_id=callback.from_user.id).first()
    homework_tasks = session.query(Task).filter_by(user_id=user.id, task_type="homework").all()
    
    if not homework_tasks:
        text = "📭 У вас нет домашних заданий.\n\nДобавьте их через раздел 'Мои предметы'"
    else:
        text = "📝 *Ваши домашние задания:*\n\n"
        for i, task in enumerate(homework_tasks, 1):
            subject = session.query(Subject).filter_by(id=task.subject_id).first()
            status_emoji = STATUS_EMOJI.get(task.status, "❌")
            cat_emoji = CATEGORY_EMOJI.get(task.category, "📌")
            subject_name = subject.name if subject else "Неизвестный предмет"
            text += f"{i}. {status_emoji} {cat_emoji} *{task.name}*\n"
            text += f"   📚 Предмет: {subject_name}\n"
            text += f"   📋 Категория: {task.category}\n"
            if task.deadline:
                text += f"   📅 Дедлайн: {format_deadline(task.deadline)}\n"
            text += "\n"
    
    keyboard = InlineKeyboardMarkup(inline_keyboard=[
        [InlineKeyboardButton(text="📚 Мои предметы", callback_data="my_subjects")],
        [InlineKeyboardButton(text="🔙 В главное меню", callback_data="back_to_main")]
    ])
    
    await callback.message.edit_text(text, parse_mode="Markdown", reply_markup=keyboard)
    await callback.answer()
    session.close()