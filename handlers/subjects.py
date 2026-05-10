from aiogram import Router, types
from aiogram.fsm.context import FSMContext
from aiogram.fsm.state import State, StatesGroup
from aiogram.types import InlineKeyboardMarkup, InlineKeyboardButton
from models import SessionLocal, User, Subject, Task
from handlers.text_utils import get_message_name_input, escape_markdown
from handlers.input_feedback import (
    SUBJECT_NAME_PROMPT,
    SAVE_ERROR_GENERIC,
    send_input_flow_failure,
)
from main_menu_tracking import clear_main_menu_message_id

router = Router()

class SubjectStates(StatesGroup):
    waiting_for_subject_name = State()

# ✅ ВСЕ 4 СТАТУСА
STATUS_EMOJI = {
    "not_done": "🔴",
    "not_submitted": "🟡",
    "submitted": "🟢"
}
STATUS_HINT = "🔴 — не выполнена | 🟡 — не сдана | 🟢 — сдана"

CATEGORY_EMOJI = {
    "Упражнение": "📝",
    "Лабораторная работа": "🔬"
}

@router.callback_query(lambda c: c.data == "my_subjects")
async def show_subjects(callback: types.CallbackQuery, state: FSMContext):
    await state.clear()
    clear_main_menu_message_id(callback.from_user.id)

    session = SessionLocal()
    user = session.query(User).filter_by(telegram_id=callback.from_user.id).first()
    subjects = session.query(Subject).filter_by(user_id=user.id).all()
    
    if not subjects:
        text = "📭 У вас пока нет предметов."
        keyboard = InlineKeyboardMarkup(inline_keyboard=[
            [InlineKeyboardButton(text="➕ Добавить новый предмет", callback_data="add_subject")],
            [InlineKeyboardButton(text="🏠 Главное меню", callback_data="back_to_main")]
        ])
    else:
        text = "📚 ВАШИ ПРЕДМЕТЫ:"

        buttons = []
        for subject in subjects:
            buttons.append([InlineKeyboardButton(text=subject.name, callback_data=f"subject_{subject.id}")])
        buttons.append([InlineKeyboardButton(text="➕ Добавить новый предмет", callback_data="add_subject")])
        buttons.append([InlineKeyboardButton(text="🏠 Главное меню", callback_data="back_to_main")])
        keyboard = InlineKeyboardMarkup(inline_keyboard=buttons)
    
    await callback.message.edit_text(text, reply_markup=keyboard)
    await callback.answer()
    session.close()

async def render_subject_tasks_for_callback(callback: types.CallbackQuery, subject_id: int) -> bool:
    """Отрисовать экран работ предмета (для callback). Возвращает False, если предмет не найден."""
    session = SessionLocal()
    subject = session.query(Subject).filter_by(id=subject_id).first()

    if not subject:
        await callback.message.edit_text("❌ Предмет не найден!")
        session.close()
        return False

    all_tasks = session.query(Task).filter_by(subject_id=subject_id).all()
    safe_subject_name = escape_markdown(subject.name.upper())
    text = f"{STATUS_HINT}\n\n\n📘 РАБОТЫ ПО ПРЕДМЕТУ {safe_subject_name}:\n\n"

    if not all_tasks:
        text += "📭 Нет работ.\n\n"
    else:
        for i, task in enumerate(all_tasks, 1):
            status_emoji = STATUS_EMOJI.get(task.status, "❌")
            safe_task_name = escape_markdown(task.name)
            safe_task_category = escape_markdown(task.category or "Без категории")
            text += f"{i}. {status_emoji} {safe_task_name} ({safe_task_category})\n"
        text += "\n"

    keyboard = InlineKeyboardMarkup(inline_keyboard=[
        [InlineKeyboardButton(text="Добавить новую работу", callback_data=f"add_task_to_subject_{subject_id}")],
        [InlineKeyboardButton(text="Изменить статус работы", callback_data=f"edit_task_{subject_id}")],
        [InlineKeyboardButton(text="Файлы предмета", callback_data=f"subject_files_{subject_id}_0")],
        [InlineKeyboardButton(text="Удалить этот предмет", callback_data=f"delete_subject_{subject_id}")],
        [
            InlineKeyboardButton(text="◀️ Назад", callback_data="my_subjects"),
            InlineKeyboardButton(text="🏠 Главное меню", callback_data="back_to_main"),
        ],
    ])

    await callback.message.edit_text(text, parse_mode="Markdown", reply_markup=keyboard)
    session.close()
    return True


@router.callback_query(lambda c: c.data.startswith("subject_") and not c.data.startswith("subject_tasks_"))
async def show_subject_tasks(callback: types.CallbackQuery):
    """Показываем ВСЕ работы предмета сразу (без выбора типа работ)"""
    subject_id = int(callback.data.split("_")[1])
    await render_subject_tasks_for_callback(callback, subject_id)
    await callback.answer()

@router.callback_query(lambda c: c.data == "cancel_add_subject")
async def cancel_add_subject(callback: types.CallbackQuery, state: FSMContext):
    await state.clear()
    session = SessionLocal()
    user = session.query(User).filter_by(telegram_id=callback.from_user.id).first()
    subjects = session.query(Subject).filter_by(user_id=user.id).all()

    if not subjects:
        text = "📭 У вас пока нет предметов."
        keyboard = InlineKeyboardMarkup(inline_keyboard=[
            [InlineKeyboardButton(text="➕ Добавить новый предмет", callback_data="add_subject")],
            [InlineKeyboardButton(text="🏠 Главное меню", callback_data="back_to_main")],
        ])
    else:
        text = "📚 ВАШИ ПРЕДМЕТЫ:"
        buttons = []
        for subject in subjects:
            buttons.append([InlineKeyboardButton(text=subject.name, callback_data=f"subject_{subject.id}")])
        buttons.append([InlineKeyboardButton(text="➕ Добавить новый предмет", callback_data="add_subject")])
        buttons.append([InlineKeyboardButton(text="🏠 Главное меню", callback_data="back_to_main")])
        keyboard = InlineKeyboardMarkup(inline_keyboard=buttons)

    await callback.message.edit_text(text, reply_markup=keyboard)
    session.close()
    await callback.answer()


def _subject_name_cancel_kb():
    return InlineKeyboardMarkup(inline_keyboard=[
        [InlineKeyboardButton(text="❌ Отмена", callback_data="cancel_add_subject")],
    ])


@router.callback_query(lambda c: c.data == "add_subject")
async def add_subject_start(callback: types.CallbackQuery, state: FSMContext):
    await callback.message.edit_text(
        SUBJECT_NAME_PROMPT,
        reply_markup=_subject_name_cancel_kb(),
    )
    await state.set_state(SubjectStates.waiting_for_subject_name)
    await callback.answer()

@router.message(SubjectStates.waiting_for_subject_name)
async def add_subject_name(message: types.Message, state: FSMContext):
    cancel_kb = _subject_name_cancel_kb()
    try:
        subject_name = get_message_name_input(message)
        if not subject_name:
            await send_input_flow_failure(message, SUBJECT_NAME_PROMPT, cancel_kb)
            return

        session = SessionLocal()
        try:
            user = session.query(User).filter_by(telegram_id=message.from_user.id).first()
            if not user:
                await message.answer("❌ Пользователь не найден. Нажмите /start.")
                return

            subject = Subject(name=subject_name, user_id=user.id)
            session.add(subject)
            session.commit()
        except Exception:
            session.rollback()
            await send_input_flow_failure(
                message, SUBJECT_NAME_PROMPT, cancel_kb, note=SAVE_ERROR_GENERIC
            )
            return
        finally:
            session.close()
    except Exception:
        await send_input_flow_failure(message, SUBJECT_NAME_PROMPT, cancel_kb)
        return
    
    # После добавления сразу показываем актуальный список предметов
    session = SessionLocal()
    user = session.query(User).filter_by(telegram_id=message.from_user.id).first()
    subjects = session.query(Subject).filter_by(user_id=user.id).all() if user else []

    if not subjects:
        text = "📭 У вас пока нет предметов."
        keyboard = InlineKeyboardMarkup(inline_keyboard=[
            [InlineKeyboardButton(text="➕ Добавить новый предмет", callback_data="add_subject")],
            [InlineKeyboardButton(text="🏠 Главное меню", callback_data="back_to_main")],
        ])
    else:
        text = "📚 ВАШИ ПРЕДМЕТЫ:"
        buttons = []
        for subject in subjects:
            buttons.append([InlineKeyboardButton(text=subject.name, callback_data=f"subject_{subject.id}")])
        buttons.append([InlineKeyboardButton(text="➕ Добавить новый предмет", callback_data="add_subject")])
        buttons.append([InlineKeyboardButton(text="🏠 Главное меню", callback_data="back_to_main")])
        keyboard = InlineKeyboardMarkup(inline_keyboard=buttons)

    await message.answer(text, reply_markup=keyboard)
    session.close()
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
                [InlineKeyboardButton(text="📚 Предметы", callback_data="my_subjects")],
                [InlineKeyboardButton(text="🏠 Главное меню", callback_data="back_to_main")]
            ])
        )
    
    session.close()
    await callback.answer()