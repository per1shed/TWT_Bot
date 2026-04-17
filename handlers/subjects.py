from aiogram import Router, types
from aiogram.fsm.context import FSMContext
from aiogram.fsm.state import State, StatesGroup
from aiogram.types import InlineKeyboardMarkup, InlineKeyboardButton
from models import SessionLocal, User, Subject, Task

router = Router()

class SubjectStates(StatesGroup):
    waiting_for_subject_name = State()

# ✅ ВСЕ 4 СТАТУСА
STATUS_EMOJI = {
    "not_done": "❌",
    "done_not_submitted": "✅⏳",
    "need_redo": "🔄",
    "submitted": "🎉"
}

CATEGORY_EMOJI = {
    "Упражнение": "📝",
    "Лабораторная работа": "🔬"
}

@router.callback_query(lambda c: c.data == "my_subjects")
async def show_subjects(callback: types.CallbackQuery, state: FSMContext):
    await state.clear()
    
    session = SessionLocal()
    user = session.query(User).filter_by(telegram_id=callback.from_user.id).first()
    subjects = session.query(Subject).filter_by(user_id=user.id).all()
    
    if not subjects:
        text = "📭 У вас пока нет предметов."
        keyboard = InlineKeyboardMarkup(inline_keyboard=[
            [InlineKeyboardButton(text="➕ Добавить предмет", callback_data="add_subject")],
            [InlineKeyboardButton(text="🏠 Главное меню", callback_data="back_to_main")]
        ])
    else:
        text = "📚 ВАШИ ПРЕДМЕТЫ:\n\n"
        for i, subject in enumerate(subjects, 1):
            text += f"{i}. {subject.name}\n"
        
        buttons = []
        for subject in subjects:
            buttons.append([InlineKeyboardButton(text=f"📘 {subject.name}", callback_data=f"subject_{subject.id}")])
        buttons.append([InlineKeyboardButton(text="➕ Добавить предмет", callback_data="add_subject")])
        buttons.append([InlineKeyboardButton(text="🏠 Главное меню", callback_data="back_to_main")])
        keyboard = InlineKeyboardMarkup(inline_keyboard=buttons)
    
    await callback.message.edit_text(text, reply_markup=keyboard)
    await callback.answer()
    session.close()

@router.callback_query(lambda c: c.data.startswith("subject_") and not c.data.startswith("subject_tasks_"))
async def show_subject_tasks(callback: types.CallbackQuery):
    """Показываем ВСЕ задачи предмета сразу (без выбора типа работ)"""
    subject_id = int(callback.data.split("_")[1])
    session = SessionLocal()
    subject = session.query(Subject).filter_by(id=subject_id).first()
    
    if not subject:
        await callback.message.edit_text("❌ Предмет не найден!")
        await callback.answer()
        session.close()
        return
    
    # Получаем все задачи предмета
    all_tasks = session.query(Task).filter_by(subject_id=subject_id).all()
    classwork_tasks = [t for t in all_tasks if t.task_type == "classwork"]
    homework_tasks = [t for t in all_tasks if t.task_type == "homework"]
    
    # Формируем текст со ВСЕМИ задачами
    text = f"📘 *{subject.name}*\n\n"
    
    if not all_tasks:
        text += "📭 Нет задач.\n\n"
    else:
        # Классные работы
        if classwork_tasks:
            text += "📚 КЛАССНЫЕ РАБОТЫ:\n"
            for i, task in enumerate(classwork_tasks, 1):
                status_emoji = STATUS_EMOJI.get(task.status, "❌")
                cat_emoji = CATEGORY_EMOJI.get(task.category, "📌")
                text += f"{i}. {status_emoji} {task.name}\n"
            text += "\n"
        
        # Домашние задания
        if homework_tasks:
            text += "📝 ДОМАШНИЕ ЗАДАНИЯ:\n"
            for i, task in enumerate(homework_tasks, 1):
                status_emoji = STATUS_EMOJI.get(task.status, "❌")
                cat_emoji = CATEGORY_EMOJI.get(task.category, "📌")
                text += f"{i}. {status_emoji} {task.name}\n"
            text += "\n"
    
    # Клавиатура с действиями
    keyboard = InlineKeyboardMarkup(inline_keyboard=[
        [InlineKeyboardButton(text="➕ Добавить работу", callback_data=f"add_task_to_subject_{subject_id}")],
        [InlineKeyboardButton(text="✏️ Изменить статус", callback_data=f"edit_task_{subject_id}")],
        [InlineKeyboardButton(text="📁 Файлы", callback_data=f"subject_files_{subject_id}_0")],
        [InlineKeyboardButton(text="❌ Удалить предмет", callback_data=f"delete_subject_{subject_id}")],
        [InlineKeyboardButton(text="◀️ Назад", callback_data="my_subjects")],
        [InlineKeyboardButton(text="🏠 Главное меню", callback_data="back_to_main")]
    ])
    
    await callback.message.edit_text(
        text,
        parse_mode="Markdown",
        reply_markup=keyboard
    )
    await callback.answer()
    session.close()

@router.callback_query(lambda c: c.data == "add_subject")
async def add_subject_start(callback: types.CallbackQuery, state: FSMContext):
    await callback.message.edit_text("📝 Введите название предмета:")
    await state.set_state(SubjectStates.waiting_for_subject_name)
    await callback.answer()

@router.message(SubjectStates.waiting_for_subject_name)
async def add_subject_name(message: types.Message, state: FSMContext):
    session = SessionLocal()
    user = session.query(User).filter_by(telegram_id=message.from_user.id).first()
    
    subject = Subject(name=message.text, user_id=user.id)
    session.add(subject)
    session.commit()
    session.close()
    
    # ✅ После добавления — сразу показываем список предметов
    await message.answer(
        f"✅ Предмет '{message.text}' добавлен!",
        reply_markup=InlineKeyboardMarkup(inline_keyboard=[
            [InlineKeyboardButton(text="📚 Мои предметы", callback_data="my_subjects")],
            [InlineKeyboardButton(text="🏠 Главное меню", callback_data="back_to_main")]
        ])
    )
    await state.clear()

@router.callback_query(lambda c: c.data.startswith("delete_subject_"))
async def delete_subject(callback: types.CallbackQuery):
    subject_id = int(callback.data.split("_")[2])
    session = SessionLocal()
    
    subject = session.query(Subject).filter_by(id=subject_id).first()
    if subject:
        subject_name = subject.name
        session.delete(subject)
        session.commit()
        
        await callback.message.edit_text(
            f"✅ Предмет '{subject_name}' удален!",
            reply_markup=InlineKeyboardMarkup(inline_keyboard=[
                [InlineKeyboardButton(text="📚 Мои предметы", callback_data="my_subjects")],
                [InlineKeyboardButton(text="🏠 Главное меню", callback_data="back_to_main")]
            ])
        )
    
    session.close()
    await callback.answer()