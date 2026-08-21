from aiogram import Router, types
from aiogram.fsm.context import FSMContext
from aiogram.fsm.state import State, StatesGroup
from aiogram.types import InlineKeyboardMarkup
from models import SessionLocal, User, Subject, Task
from handlers.text_utils import get_message_name_input
from handlers.subjects import render_subject_tasks_for_callback
from handlers.input_feedback import (
    rename_task_prompt,
    SAVE_ERROR_GENERIC,
    send_input_flow_failure,
    wrong_input_use_inline_buttons,
)
from main_menu_tracking import (
    answer_with_active_ui,
    track_edited_ui_message,
)
from html import escape as html_escape
from premium_emoji import btn, pack_html, status_char
from handlers.subject_ui import build_subject_tasks_view

router = Router()

class TaskStates(StatesGroup):
    waiting_for_task_name = State()
    waiting_for_category = State()
    waiting_for_rename = State()


def owned_task(session, telegram_id: int, task_id: int) -> Task | None:
    user = session.query(User).filter_by(telegram_id=telegram_id).first()
    if not user:
        return None
    return session.query(Task).filter_by(id=task_id, user_id=user.id).first()

PRESET_CATEGORIES = [
    "Упражнение",
    "Лабораторная работа",
    "Другое",
]

DEFAULT_TASK_CATEGORY = "Упражнение"


def get_category_keyboard(subject_id: int | None = None):
    """Клавиатура выбора категории."""
    icons = {
        "Упражнение": "📝",
        "Лабораторная работа": "🧪",
        "Другое": "📌",
    }
    buttons = []
    for cat in PRESET_CATEGORIES:
        buttons.append([btn(cat, icon=icons.get(cat, "📝"), callback_data=f"cat_{cat}")])
    back = f"add_task_name_prompt_{subject_id}" if subject_id else "my_subjects"
    buttons.append([btn("◀️ Назад", callback_data=back)])
    return InlineKeyboardMarkup(inline_keyboard=buttons)


def get_add_task_flow_cancel_keyboard(subject_id: int) -> InlineKeyboardMarkup:
    return InlineKeyboardMarkup(inline_keyboard=[
        [btn(
            text="📂 Другая категория",
            callback_data=f"add_task_change_cat_{subject_id}",
        )],
        [btn(text="❌ Отмена", callback_data=f"add_task_abort_{subject_id}")],
    ])


def _task_name_prompt_text(category: str) -> str:
    safe = html_escape(category or DEFAULT_TASK_CATEGORY)
    return pack_html(
        f"📝 Введите название работы:\n\n"
        f"📂 Категория: <b>{safe}</b>\n"
        f"👇 При необходимости смените категорию кнопкой ниже."
    )


@router.callback_query(lambda c: c.data.startswith("add_task_to_subject_"))
async def add_task_start(callback: types.CallbackQuery, state: FSMContext):
    """Добавление работы: сразу название, категория по умолчанию — Упражнение."""
    subject_id = int(callback.data.split("_")[4])
    await state.update_data(subject_id=subject_id, category=DEFAULT_TASK_CATEGORY)
    await callback.message.edit_text(
        _task_name_prompt_text(DEFAULT_TASK_CATEGORY),
        parse_mode="HTML",
        reply_markup=get_add_task_flow_cancel_keyboard(subject_id),
    )
    await track_edited_ui_message(
        callback.from_user.id,
        callback.message.chat.id,
        callback.message.message_id,
    )
    await state.set_state(TaskStates.waiting_for_task_name)
    await callback.answer()


@router.callback_query(lambda c: c.data.startswith("add_task_name_prompt_"))
async def add_task_name_prompt(callback: types.CallbackQuery, state: FSMContext):
    subject_id = int(callback.data.removeprefix("add_task_name_prompt_"))
    data = await state.get_data()
    category = data.get("category", DEFAULT_TASK_CATEGORY)
    await state.update_data(subject_id=subject_id)
    await callback.message.edit_text(
        _task_name_prompt_text(category),
        parse_mode="HTML",
        reply_markup=get_add_task_flow_cancel_keyboard(subject_id),
    )
    await track_edited_ui_message(
        callback.from_user.id,
        callback.message.chat.id,
        callback.message.message_id,
    )
    await state.set_state(TaskStates.waiting_for_task_name)
    await callback.answer()


@router.callback_query(lambda c: c.data.startswith("add_task_change_cat_"))
async def add_task_change_category(callback: types.CallbackQuery, state: FSMContext):
    subject_id = int(callback.data.removeprefix("add_task_change_cat_"))
    await state.update_data(subject_id=subject_id)
    await callback.message.edit_text(
        pack_html("📂 Выберите категорию работы:"),
        parse_mode="HTML",
        reply_markup=get_category_keyboard(subject_id),
    )
    await track_edited_ui_message(
        callback.from_user.id,
        callback.message.chat.id,
        callback.message.message_id,
    )
    await state.set_state(TaskStates.waiting_for_category)
    await callback.answer()


@router.message(TaskStates.waiting_for_category)
async def task_category_wrong_kind(message: types.Message, state: FSMContext):
    """Текст/медиа вместо выбора категории — подсказка и тот же шаг без смены состояния."""
    data = await state.get_data()
    subject_id = data.get("subject_id")
    await answer_with_active_ui(message, wrong_input_use_inline_buttons())
    await answer_with_active_ui(
        message,
        pack_html("📂 Выберите категорию работы:"),
        parse_mode="HTML",
        reply_markup=get_category_keyboard(subject_id),
    )


@router.callback_query(TaskStates.waiting_for_category, lambda c: c.data.startswith("cat_"))
async def select_category(callback: types.CallbackQuery, state: FSMContext):
    """Выбор категории работы → возврат к вводу названия."""
    category = callback.data.split("cat_", 1)[1]
    data = await state.get_data()
    subject_id = data.get("subject_id")

    await state.update_data(category=category)
    await callback.message.edit_text(
        _task_name_prompt_text(category),
        parse_mode="HTML",
        reply_markup=get_add_task_flow_cancel_keyboard(subject_id),
    )
    await track_edited_ui_message(
        callback.from_user.id,
        callback.message.chat.id,
        callback.message.message_id,
    )
    await state.set_state(TaskStates.waiting_for_task_name)
    await callback.answer()


@router.callback_query(lambda c: c.data.startswith("add_task_abort_"))
async def add_task_abort(callback: types.CallbackQuery, state: FSMContext):
    await state.clear()
    subject_id = int(callback.data.removeprefix("add_task_abort_"))
    await render_subject_tasks_for_callback(callback, subject_id)
    await callback.answer()


@router.message(TaskStates.waiting_for_task_name)
async def save_task(message: types.Message, state: FSMContext):
    """Сохранение работы"""
    data = await state.get_data()
    subject_id = data.get("subject_id")
    category = data.get("category", "Упражнение")
    prompt = _task_name_prompt_text(category)
    kb = get_add_task_flow_cancel_keyboard(subject_id) if subject_id else None
    try:
        task_name = get_message_name_input(message)
        if not task_name:
            await send_input_flow_failure(
                message, prompt, kb, parse_mode="HTML"
            )
            return

        session = SessionLocal()
        try:
            user = session.query(User).filter_by(telegram_id=message.from_user.id).first()
            if not user:
                await answer_with_active_ui(
                    message, pack_html("❌ Пользователь не найден. Нажмите /start.")
                )
                await state.clear()
                return

            if not subject_id:
                await answer_with_active_ui(
                    message,
                    pack_html(
                        "❌ Сессия добавления устарела. "
                        "Откройте предмет и добавьте работу снова."
                    ),
                )
                await state.clear()
                return

            subject = session.query(Subject).filter_by(
                id=subject_id, user_id=user.id
            ).first()
            if not subject:
                await answer_with_active_ui(
                    message,
                    pack_html("❌ Предмет не найден. Пожалуйста, добавьте предмет сначала."),
                    reply_markup=InlineKeyboardMarkup(
                        inline_keyboard=[
                            [
                                btn(
                                    text="📚 Предметы", callback_data="my_subjects"
                                )
                            ],
                            [
                                btn(
                                    text="🔙 К предметам", callback_data="back_to_main"
                                )
                            ],
                        ]
                    ),
                )
                await state.clear()
                return

            task = Task(
                name=task_name,
                category=category,
                task_type="homework",
                user_id=user.id,
                subject_id=subject_id,
                status="not_done",
            )
            session.add(task)
            session.commit()
        except Exception:
            session.rollback()
            await send_input_flow_failure(
                message, prompt, kb, note=SAVE_ERROR_GENERIC, parse_mode="HTML"
            )
            return
        finally:
            session.close()

        session = SessionLocal()
        try:
            user = session.query(User).filter_by(telegram_id=message.from_user.id).first()
            subject = (
                session.query(Subject).filter_by(id=subject_id, user_id=user.id).first()
                if user
                else None
            )
            if not subject:
                await answer_with_active_ui(
                    message, pack_html("❌ Предмет не найден. Откройте список снова.")
                )
                await state.clear()
                return
            all_tasks = session.query(Task).filter_by(subject_id=subject_id).all()
            text, keyboard = build_subject_tasks_view(subject, all_tasks)
            await answer_with_active_ui(
                message, text, parse_mode="HTML", reply_markup=keyboard
            )
        finally:
            session.close()
        await state.clear()
    except Exception:
        await send_input_flow_failure(
            message, prompt, kb, parse_mode="HTML"
        )


@router.callback_query(lambda c: c.data.startswith("cycle_task_"))
async def cycle_task_status(callback: types.CallbackQuery, state: FSMContext):
    """Один тап — следующий статус работы (🔴 → 🟡 → ✅ → 🔴)."""
    await state.clear()
    parts = callback.data.removeprefix("cycle_task_").split("_")
    if len(parts) < 2:
        await callback.answer("Ошибка формата", show_alert=True)
        return
    task_id, subject_id = int(parts[0]), int(parts[1])

    from handlers.subject_ui import next_status

    session = SessionLocal()
    task = owned_task(session, callback.from_user.id, task_id)
    if not task:
        session.close()
        await callback.answer("Работа не найдена", show_alert=True)
        return
    task.status = next_status(task.status)
    new_status = task.status
    session.commit()
    session.close()

    await render_subject_tasks_for_callback(callback, subject_id)
    labels = {"not_done": "Не выполнена", "not_submitted": "Не сдана", "submitted": "Сдана"}
    await callback.answer(labels.get(new_status, "Статус обновлён"))


@router.callback_query(lambda c: c.data.startswith("select_task_"))
async def show_task_status_options(callback: types.CallbackQuery, state: FSMContext):
    """Мини-меню работы: статус / переименовать / удалить."""
    await state.clear()
    parts = callback.data.split("_")
    task_id = int(parts[2])
    subject_id = int(parts[3])

    session = SessionLocal()
    task = owned_task(session, callback.from_user.id, task_id)
    if not task:
        session.close()
        await callback.answer("Работа не найдена", show_alert=True)
        return
    task_name = html_escape(task.name)
    task_status = task.status
    category = html_escape((task.category or "Упражнение").strip())
    session.close()

    from keyboards.inline import get_task_status_keyboard
    await callback.message.edit_text(
        pack_html(
            f"{status_char(task_status)}<b>{task_name}</b> ({category.lower()})\n"
            f"👇 <b>Выберите новый статус</b>"
        ),
        parse_mode="HTML",
        reply_markup=get_task_status_keyboard(task_id, subject_id, task_status),
    )
    await track_edited_ui_message(
        callback.from_user.id,
        callback.message.chat.id,
        callback.message.message_id,
    )
    await callback.answer()


@router.callback_query(lambda c: c.data.startswith("status_"))
async def update_task_status(callback: types.CallbackQuery):
    """Обновление статуса работы"""
    callback_data = callback.data
    parts = callback_data.split("_")
    
    if len(parts) < 4:
        await callback.answer("Ошибка формата данных", show_alert=True)
        return
    
    try:
        task_id = int(parts[1])
        subject_id = int(parts[2])
        # Статусы могут содержать "_" (например, not_submitted),
        # поэтому собираем хвост callback_data целиком.
        status_key = "_".join(parts[3:])
    except (IndexError, ValueError) as e:
        await callback.answer(f"Ошибка разбора данных: {e}", show_alert=True)
        return
    
    # Расширенный маппинг статусов
    STATUS_MAP = {
        "not_done": "not_done",
        "not_submitted": "not_submitted",
        "submitted": "submitted",
        # Обратная совместимость со старыми callback_data
        "done_not_submitted": "not_submitted",
        "need_redo": "not_submitted",
        "done": "not_submitted",
        "need": "not_submitted",
        "submit": "submitted",
        "not": "not_done",
    }
    
    status = STATUS_MAP.get(status_key)
    
    if not status:
        await callback.answer(f"Неизвестный статус: {status_key}", show_alert=True)
        return
    
    session = SessionLocal()
    task = owned_task(session, callback.from_user.id, task_id)
    
    if not task:
        await callback.answer("Работа не найдена", show_alert=True)
        session.close()
        return
    
    task.status = status
    session.commit()
    session.close()
    await render_subject_tasks_for_callback(callback, subject_id)
    await callback.answer("Статус обновлён")


@router.callback_query(lambda c: c.data.startswith("ask_del_task_"))
async def ask_delete_task(callback: types.CallbackQuery):
    parts = callback.data.removeprefix("ask_del_task_").split("_")
    if len(parts) < 2:
        await callback.answer("Ошибка формата данных", show_alert=True)
        return
    task_id, subject_id = int(parts[0]), int(parts[1])
    session = SessionLocal()
    task = owned_task(session, callback.from_user.id, task_id)
    if not task:
        session.close()
        await callback.answer("Работа не найдена", show_alert=True)
        return
    name = task.name
    session.close()
    await callback.message.edit_text(
        pack_html(
            f"⚠️ Удалить работу «{html_escape(name)}»?\n\n"
            f"Это действие нельзя отменить."
        ),
        parse_mode="HTML",
        reply_markup=InlineKeyboardMarkup(inline_keyboard=[
            [btn(
                text="✅ Да, удалить",
                callback_data=f"yes_del_task_{task_id}_{subject_id}",
            )],
            [btn(
                text="❌ Отмена",
                callback_data=f"select_task_{task_id}_{subject_id}",
            )],
        ]),
    )
    await callback.answer()


@router.callback_query(lambda c: c.data.startswith("yes_del_task_"))
async def delete_task(callback: types.CallbackQuery):
    """Удаление работы после подтверждения"""
    parts = callback.data.removeprefix("yes_del_task_").split("_")
    if len(parts) < 2:
        await callback.answer("Ошибка формата данных", show_alert=True)
        return
    task_id, subject_id = int(parts[0]), int(parts[1])

    session = SessionLocal()
    task = owned_task(session, callback.from_user.id, task_id)
    if task:
        task_name = task.name
        session.delete(task)
        session.commit()
        session.close()
        await render_subject_tasks_for_callback(callback, subject_id)
        await callback.answer(f"«{task_name}» удалена")
        return
    session.close()
    await callback.answer("Работа не найдена", show_alert=True)


@router.callback_query(lambda c: c.data.startswith("rename_task_"))
async def rename_task_start(callback: types.CallbackQuery, state: FSMContext):
    parts = callback.data.removeprefix("rename_task_").split("_")
    if len(parts) < 2:
        await callback.answer("Ошибка формата", show_alert=True)
        return
    task_id, subject_id = int(parts[0]), int(parts[1])
    session = SessionLocal()
    task = owned_task(session, callback.from_user.id, task_id)
    if not task:
        session.close()
        await callback.answer("Работа не найдена", show_alert=True)
        return
    old_name = task.name
    session.close()
    await state.update_data(
        rename_task_id=task_id,
        rename_subject_id=subject_id,
        rename_old_name=old_name,
    )
    await callback.message.edit_text(
        rename_task_prompt(old_name),
        parse_mode="HTML",
        reply_markup=InlineKeyboardMarkup(inline_keyboard=[
            [btn(
                text="❌ Отмена",
                callback_data=f"select_task_{task_id}_{subject_id}",
            )],
        ]),
    )
    await track_edited_ui_message(
        callback.from_user.id,
        callback.message.chat.id,
        callback.message.message_id,
    )
    await state.set_state(TaskStates.waiting_for_rename)
    await callback.answer()


@router.message(TaskStates.waiting_for_rename)
async def rename_task_save(message: types.Message, state: FSMContext):
    data = await state.get_data()
    task_id = data.get("rename_task_id")
    subject_id = data.get("rename_subject_id")
    prompt = rename_task_prompt(data.get("rename_old_name") or "работы")
    cancel_kb = InlineKeyboardMarkup(inline_keyboard=[
        [btn(
            text="❌ Отмена",
            callback_data=f"select_task_{task_id}_{subject_id}",
        )],
    ]) if task_id and subject_id else None
    try:
        new_name = get_message_name_input(message)
        if not new_name:
            await send_input_flow_failure(
                message, prompt, cancel_kb, parse_mode="HTML"
            )
            return
        session = SessionLocal()
        try:
            task = owned_task(session, message.from_user.id, task_id)
            if not task:
                await answer_with_active_ui(message, pack_html("❌ Работа не найдена."))
                await state.clear()
                return
            task.name = new_name
            session.commit()
            user = session.query(User).filter_by(telegram_id=message.from_user.id).first()
            subject = (
                session.query(Subject).filter_by(id=subject_id, user_id=user.id).first()
                if user
                else None
            )
            if not subject:
                await answer_with_active_ui(
                    message, pack_html("❌ Предмет не найден. Откройте список снова.")
                )
                await state.clear()
                return
            tasks = session.query(Task).filter_by(subject_id=subject_id).all()
            text, keyboard = build_subject_tasks_view(subject, tasks)
        except Exception:
            session.rollback()
            await send_input_flow_failure(
                message, prompt, cancel_kb, note=SAVE_ERROR_GENERIC, parse_mode="HTML"
            )
            return
        finally:
            session.close()
        await answer_with_active_ui(
            message, text, parse_mode="HTML", reply_markup=keyboard
        )
        await state.clear()
    except Exception:
        await send_input_flow_failure(
            message, prompt, cancel_kb, parse_mode="HTML"
        )
