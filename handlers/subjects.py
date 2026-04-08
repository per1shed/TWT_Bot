from aiogram import Router, types
from aiogram.fsm.context import FSMContext
from aiogram.fsm.state import State, StatesGroup
from aiogram.types import InlineKeyboardMarkup, InlineKeyboardButton
from models import SessionLocal, User, Subject, Task

router = Router()

class SubjectStates(StatesGroup):
    waiting_for_subject_name = State()

STATUS_EMOJI = {
    "not_done": "❌",
    "done_not_submitted": "✅⏳",
    "need_redo": "🔄",
    "submitted": "🎉"
}

CATEGORY_EMOJI = {
    "Упражнение": "📝",
    "Лабораторная работа": "🔬",
    "Курсовая работа": "📖",
    "Проект": "📊",
    "Тест": "✏️",
    "Экзамен": "🎓"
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
            [InlineKeyboardButton(text="🔙 Назад", callback_data="back_to_main")]
        ])
    else:
        text = "📚 Ваши предметы:\n\n"
        for i, subject in enumerate(subjects, 1):
            classwork_count = session.query(Task).filter_by(subject_id=subject.id, task_type="classwork").count()
            homework_count = session.query(Task).filter_by(subject_id=subject.id, task_type="homework").count()
            text += f"{i}. {subject.name}\n   📚 Классные: {classwork_count} | 📝 Домашние: {homework_count}\n\n"
        
        # Каждый предмет на новой строке
        buttons = []
        for subject in subjects:
            buttons.append([InlineKeyboardButton(text=f"📘 {subject.name}", callback_data=f"subject_{subject.id}")])
        buttons.append([InlineKeyboardButton(text="➕ Добавить предмет", callback_data="add_subject")])
        buttons.append([InlineKeyboardButton(text="🔙 Назад", callback_data="back_to_main")])
        keyboard = InlineKeyboardMarkup(inline_keyboard=buttons)
    
    await callback.message.edit_text(text, reply_markup=keyboard)
    await callback.answer()
    session.close()

@router.callback_query(lambda c: c.data.startswith("subject_") and not c.data.startswith("subject_tasks_"))
async def show_subject_actions(callback: types.CallbackQuery):
    subject_id = int(callback.data.split("_")[1])
    session = SessionLocal()
    subject = session.query(Subject).filter_by(id=subject_id).first()
    
    if not subject:
        await callback.message.edit_text("❌ Предмет не найден!")
        await callback.answer()
        session.close()
        return
    
    classwork_count = session.query(Task).filter_by(subject_id=subject_id, task_type="classwork").count()
    homework_count = session.query(Task).filter_by(subject_id=subject_id, task_type="homework").count()
    
    text = f"📘 *{subject.name}*\n\n"
    text += f"📚 Классные работы: {classwork_count}\n"
    text += f"📝 Домашние задания: {homework_count}\n\n"
    text += "Выберите тип работ:"
    
    from keyboards.inline import get_subject_work_types_keyboard
    await callback.message.edit_text(
        text,
        parse_mode="Markdown",
        reply_markup=get_subject_work_types_keyboard(subject_id, subject.name)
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
    
    from keyboards.inline import get_after_add_keyboard
    await message.answer(
        f"✅ Предмет '{message.text}' добавлен!\n\nЧто дальше?",
        reply_markup=get_after_add_keyboard()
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
        
        from keyboards.inline import get_after_add_keyboard
        await callback.message.edit_text(
            f"✅ Предмет '{subject_name}' удален!\n\nЧто дальше?",
            reply_markup=get_after_add_keyboard()
        )
    
    session.close()
    await callback.answer()
