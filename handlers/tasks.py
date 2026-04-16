from aiogram import Router, types
from aiogram.fsm.context import FSMContext
from aiogram.fsm.state import State, StatesGroup
from aiogram.types import InlineKeyboardMarkup, InlineKeyboardButton
from models import SessionLocal, User, Subject, Task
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