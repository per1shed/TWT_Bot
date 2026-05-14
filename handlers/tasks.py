from aiogram import Router, types
from aiogram.fsm.context import FSMContext
from aiogram.fsm.state import State, StatesGroup
from aiogram.types import InlineKeyboardMarkup, InlineKeyboardButton
from models import SessionLocal, User, Subject, Task, File, Team, TeamTask
from bot import bot
from handlers.text_utils import get_message_name_input, escape_markdown
from handlers.subjects import render_subject_tasks_for_callback
from handlers.input_feedback import (
    CUSTOM_CATEGORY_PROMPT,
    TASK_NAME_PROMPT,
    CATEGORY_LENGTH_ERROR,
    SAVE_ERROR_GENERIC,
    send_input_flow_failure,
    WRONG_INPUT_USE_INLINE_BUTTONS,
)
from main_menu_tracking import (
    MAIN_MENU_MESSAGE_TEXT,
    clear_main_menu_message_id,
    replace_main_menu_message,
)

router = Router()

class TaskStates(StatesGroup):
    waiting_for_task_name = State()
    waiting_for_category = State()
    waiting_for_custom_category = State()

# ✅ ВСЕ 4 СТАТУСА
STATUS_EMOJI = {
    "not_done": "🔴",
    "not_submitted": "🟡",
    "submitted": "🟢"
}

STATUS_TEXT = {
    "not_done": "Не выполнена",
    "not_submitted": "Не сдана",
    "submitted": "Сдана"
}
STATUS_HINT = "🔴 — не выполнена | 🟡 — не сдана | 🟢 — сдана"

_AFTER_FILE_DOWNLOAD_BACK_KB = InlineKeyboardMarkup(
    inline_keyboard=[
        [InlineKeyboardButton(text="◀️ Назад", callback_data="my_files_and_tasks")]
    ]
)
_AFTER_FILE_DOWNLOAD_HINT = (
    "Файл отправлен выше. Нажмите «◀️ Назад», чтобы снова открыть раздел «Работы и файлы»."
)

# ✅ ТОЛЬКО 2 КАТЕГОРИИ (Упражнение, Лабораторная работа)
CATEGORY_EMOJI = {
    "Упражнение": "📝",
    "Лабораторная работа": "🔬"
}

PRESET_CATEGORIES = [
    "Упражнение",
    "Лабораторная работа",
    "➕ Своя категория"
]

def get_category_keyboard():
    """Клавиатура выбора категории (упрощённая)"""
    buttons = []
    for cat in PRESET_CATEGORIES:
        buttons.append([InlineKeyboardButton(text=cat, callback_data=f"cat_{cat}")])
    buttons.append([InlineKeyboardButton(text="◀️ Назад", callback_data="my_subjects")])
    return InlineKeyboardMarkup(inline_keyboard=buttons)


def get_add_task_flow_cancel_keyboard(subject_id: int) -> InlineKeyboardMarkup:
    return InlineKeyboardMarkup(inline_keyboard=[
        [InlineKeyboardButton(text="❌ Отмена", callback_data=f"add_task_abort_{subject_id}")],
    ])


async def send_task_list(user_id, subject_id, message_text):
    """Отправить список работ (все сразу)"""
    session = SessionLocal()
    tasks = session.query(Task).filter_by(subject_id=subject_id).all()
    subject = session.query(Subject).filter_by(id=subject_id).first()
    
    subject_name = subject.name if subject else "Неизвестный предмет"
    
    if not tasks:
        text = f"📭 Нет работ по предмету '{subject_name}'"
    else:
        text = f"📋 ВАШИ РАБОТЫ ПО ПРЕДМЕТУ '{subject_name}':\n\n"
        for i, task in enumerate(tasks, 1):
            status_emoji = STATUS_EMOJI.get(task.status, "❌")
            text += f"{i}. {status_emoji} {task.name} ({task.category or 'Без категории'})\n"
        text += "\n"
    text = f"{STATUS_HINT}\n\n\n{text}"
    
    keyboard = InlineKeyboardMarkup(inline_keyboard=[
        [InlineKeyboardButton(text="➕ Добавить работу", callback_data=f"add_task_to_subject_{subject_id}")],
        [InlineKeyboardButton(text="✏️ Изменить статус", callback_data=f"edit_task_{subject_id}")],
        [
            InlineKeyboardButton(text="◀️ Назад", callback_data=f"my_subjects"),
            InlineKeyboardButton(text="🏠 Главное меню", callback_data="back_to_main"),
        ]
    ])
    
    await bot.send_message(user_id, message_text, parse_mode="Markdown")
    await bot.send_message(user_id, text, reply_markup=keyboard)
    session.close()


@router.callback_query(lambda c: c.data == "my_tasks")
async def show_all_tasks(callback: types.CallbackQuery):
    """Показать все работы пользователя"""
    session = SessionLocal()
    user = session.query(User).filter_by(telegram_id=callback.from_user.id).first()
    all_tasks = session.query(Task).filter_by(user_id=user.id).all()
    
    if not all_tasks:
        text = f"{STATUS_HINT}\n\n\n📭 У вас пока нет работ.\n\nДобавьте их через раздел 'Предметы'"
        keyboard = InlineKeyboardMarkup(inline_keyboard=[
            [InlineKeyboardButton(text="📚 Предметы", callback_data="my_subjects")],
            [InlineKeyboardButton(text="🏠 Главное меню", callback_data="back_to_main")]
        ])
        await callback.message.edit_text(text, reply_markup=keyboard)
    else:
        text = f"{STATUS_HINT}\n\n\n📚 ВСЕ ВАШИ РАБОТЫ:\n\n"
        for i, task in enumerate(all_tasks, 1):
            subject = session.query(Subject).filter_by(id=task.subject_id).first()
            status_emoji = STATUS_EMOJI.get(task.status, "❌")
            cat_emoji = CATEGORY_EMOJI.get(task.category, "📌")
            subject_name = subject.name if subject else "Неизвестный предмет"
            text += f"{i}. {status_emoji} {cat_emoji} *{task.name}*\n"
            text += f"   📚 {subject_name}\n"
            text += f"   📋 {task.category}\n\n"
        
        keyboard = InlineKeyboardMarkup(inline_keyboard=[
            [InlineKeyboardButton(text="📚 Предметы", callback_data="my_subjects")],
            [InlineKeyboardButton(text="🏠 Главное меню", callback_data="back_to_main")]
        ])
        await callback.message.edit_text(text, parse_mode="Markdown", reply_markup=keyboard)
    
    await callback.answer()
    session.close()


@router.callback_query(lambda c: c.data.startswith("add_task_to_subject_"))
async def add_task_start(callback: types.CallbackQuery, state: FSMContext):
    """Начать добавление работы"""
    subject_id = int(callback.data.split("_")[4])
    await state.update_data(subject_id=subject_id)
    
    await callback.message.edit_text(
        "Выберите категорию работы:",
        reply_markup=get_category_keyboard()
    )
    await state.set_state(TaskStates.waiting_for_category)
    await callback.answer()


@router.message(TaskStates.waiting_for_category)
async def task_category_wrong_kind(message: types.Message, state: FSMContext):
    """Текст/медиа вместо выбора категории — подсказка и тот же шаг без смены состояния."""
    await message.answer(WRONG_INPUT_USE_INLINE_BUTTONS)
    await message.answer(
        "Выберите категорию работы:",
        reply_markup=get_category_keyboard(),
    )


@router.callback_query(TaskStates.waiting_for_category, lambda c: c.data.startswith("cat_"))
async def select_category(callback: types.CallbackQuery, state: FSMContext):
    """Выбор категории работы"""
    category = callback.data.split("cat_")[1]
    data = await state.get_data()
    subject_id = data.get("subject_id")

    if category == "➕ Своя категория":
        await callback.message.edit_text(
            CUSTOM_CATEGORY_PROMPT,
            reply_markup=get_add_task_flow_cancel_keyboard(subject_id),
        )
        await state.set_state(TaskStates.waiting_for_custom_category)
        await callback.answer()
        return
    
    # Убираем эмодзи из названия категории
    clean_category = category.replace("📝 ", "").replace("🔬 ", "")
    await state.update_data(category=clean_category)
    await callback.message.edit_text(
        TASK_NAME_PROMPT,
        reply_markup=get_add_task_flow_cancel_keyboard(subject_id),
    )
    await state.set_state(TaskStates.waiting_for_task_name)
    await callback.answer()


@router.callback_query(lambda c: c.data.startswith("add_task_abort_"))
async def add_task_abort(callback: types.CallbackQuery, state: FSMContext):
    await state.clear()
    subject_id = int(callback.data.removeprefix("add_task_abort_"))
    await render_subject_tasks_for_callback(callback, subject_id)
    await callback.answer()


@router.message(TaskStates.waiting_for_custom_category)
async def save_custom_category(message: types.Message, state: FSMContext):
    """Сохранение своей категории"""
    data = await state.get_data()
    subject_id = data.get("subject_id")
    kb = get_add_task_flow_cancel_keyboard(subject_id) if subject_id else None
    try:
        custom_category = get_message_name_input(message)
        if not custom_category:
            await send_input_flow_failure(message, CUSTOM_CATEGORY_PROMPT, kb)
            return

        if len(custom_category) > 30:
            await send_input_flow_failure(
                message, CUSTOM_CATEGORY_PROMPT, kb, note=CATEGORY_LENGTH_ERROR
            )
            return

        await state.update_data(category=custom_category)
        await message.answer(
            TASK_NAME_PROMPT,
            reply_markup=kb,
        )
        await state.set_state(TaskStates.waiting_for_task_name)
    except Exception:
        await send_input_flow_failure(message, CUSTOM_CATEGORY_PROMPT, kb)


@router.message(TaskStates.waiting_for_task_name)
async def save_task(message: types.Message, state: FSMContext):
    """Сохранение работы"""
    data = await state.get_data()
    subject_id = data.get("subject_id")
    kb = get_add_task_flow_cancel_keyboard(subject_id) if subject_id else None
    try:
        task_name = get_message_name_input(message)
        if not task_name:
            await send_input_flow_failure(message, TASK_NAME_PROMPT, kb)
            return

        category = data.get("category", "Упражнение")

        session = SessionLocal()
        try:
            user = session.query(User).filter_by(telegram_id=message.from_user.id).first()
            if not user:
                await message.answer("❌ Пользователь не найден. Нажмите /start.")
                await state.clear()
                return

            if not subject_id:
                await message.answer(
                    "❌ Сессия добавления устарела. Откройте предмет и добавьте работу снова."
                )
                await state.clear()
                return

            subject = session.query(Subject).filter_by(
                id=subject_id, user_id=user.id
            ).first()
            if not subject:
                await message.answer(
                    "❌ Предмет не найден. Пожалуйста, добавьте предмет сначала.",
                    reply_markup=InlineKeyboardMarkup(
                        inline_keyboard=[
                            [
                                InlineKeyboardButton(
                                    text="📚 Предметы", callback_data="my_subjects"
                                )
                            ],
                            [
                                InlineKeyboardButton(
                                    text="🏠 Главное меню", callback_data="back_to_main"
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
                message, TASK_NAME_PROMPT, kb, note=SAVE_ERROR_GENERIC
            )
            return
        finally:
            session.close()

        session = SessionLocal()
        subject = session.query(Subject).filter_by(id=subject_id).first()
        all_tasks = session.query(Task).filter_by(subject_id=subject_id).all()
        safe_subject_name = escape_markdown(subject.name.upper()) if subject else "ПРЕДМЕТ"
        text = f"{STATUS_HINT}\n\n\n📘 РАБОТЫ ПО ПРЕДМЕТУ {safe_subject_name}:\n\n"

        if not all_tasks:
            text += "📭 Нет работ.\n\n"
        else:
            for i, current_task in enumerate(all_tasks, 1):
                status_emoji = STATUS_EMOJI.get(current_task.status, "❌")
                safe_task_name = escape_markdown(current_task.name)
                safe_task_category = escape_markdown(current_task.category or "Без категории")
                text += f"{i}. {status_emoji} {safe_task_name} ({safe_task_category})\n"
            text += "\n"

        await message.answer(
            text,
            parse_mode="Markdown",
            reply_markup=InlineKeyboardMarkup(
                inline_keyboard=[
                    [
                        InlineKeyboardButton(
                            text="Добавить новую работу",
                            callback_data=f"add_task_to_subject_{subject_id}",
                        )
                    ],
                    [
                        InlineKeyboardButton(
                            text="Изменить статус работы",
                            callback_data=f"edit_task_{subject_id}",
                        )
                    ],
                    [
                        InlineKeyboardButton(
                            text="Файлы предмета",
                            callback_data=f"subject_files_{subject_id}_0",
                        )
                    ],
                    [
                        InlineKeyboardButton(
                            text="Удалить этот предмет",
                            callback_data=f"delete_subject_{subject_id}",
                        )
                    ],
                    [
                        InlineKeyboardButton(text="◀️ Назад", callback_data="my_subjects"),
                        InlineKeyboardButton(text="🏠 Главное меню", callback_data="back_to_main"),
                    ],
                ]
            ),
        )
        session.close()
        await state.clear()
    except Exception:
        await send_input_flow_failure(message, TASK_NAME_PROMPT, kb)


@router.callback_query(lambda c: c.data.startswith("edit_task_"))
async def edit_task_status(callback: types.CallbackQuery):
    """Выбор работы для изменения статуса"""
    subject_id = int(callback.data.split("_")[2])
    
    session = SessionLocal()
    tasks = session.query(Task).filter_by(subject_id=subject_id).all()
    
    if not tasks:
        await callback.message.edit_text(
            f"❌ Нет работ для изменения статуса.",
            reply_markup=InlineKeyboardMarkup(inline_keyboard=[
                [InlineKeyboardButton(text="➕ Добавить работу", callback_data=f"add_task_to_subject_{subject_id}")],
                [InlineKeyboardButton(text="◀️ Назад", callback_data=f"my_subjects")]
            ])
        )
        await callback.answer()
        session.close()
        return
    
    keyboard = InlineKeyboardMarkup(inline_keyboard=[
        [
            InlineKeyboardButton(
                text=f"{STATUS_EMOJI.get(task.status, '🔴')} {task.name}",
                callback_data=f"select_task_{task.id}_{subject_id}"
            )
        ] for task in tasks
    ] + [[InlineKeyboardButton(text="◀️ Назад", callback_data=f"subject_{subject_id}")]])
    
    await callback.message.edit_text(
        "Выберите работу для изменения статуса:",
        reply_markup=keyboard
    )
    session.close()
    await callback.answer()


@router.callback_query(lambda c: c.data.startswith("select_task_"))
async def show_task_status_options(callback: types.CallbackQuery):
    """Показать варианты статусов для работы"""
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
    """Обновление статуса работы"""
    callback_data = callback.data
    parts = callback_data.split("_")
    
    print(f"DEBUG: callback.data = {callback_data}")
    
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
    
    print(f"DEBUG: status_key = {status_key}")
    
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
    task = session.query(Task).filter_by(id=task_id).first()
    
    if not task:
        await callback.answer("Работа не найдена", show_alert=True)
        session.close()
        return
    
    task.status = status
    session.commit()

    subject = session.query(Subject).filter_by(id=subject_id).first()
    if not subject:
        session.close()
        await callback.answer("Предмет не найден", show_alert=True)
        return

    all_tasks = session.query(Task).filter_by(subject_id=subject_id).all()
    safe_subject_name = escape_markdown(subject.name.upper())
    text = f"{STATUS_HINT}\n\n\n📘 РАБОТЫ ПО ПРЕДМЕТУ {safe_subject_name}:\n\n"

    if not all_tasks:
        text += "📭 Нет работ.\n\n"
    else:
        for i, current_task in enumerate(all_tasks, 1):
            status_emoji = STATUS_EMOJI.get(current_task.status, "❌")
            safe_task_name = escape_markdown(current_task.name)
            safe_task_category = escape_markdown(current_task.category or "Без категории")
            text += f"{i}. {status_emoji} {safe_task_name} ({safe_task_category})\n"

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
    await callback.answer()


@router.callback_query(lambda c: c.data.startswith("delete_task_"))
async def delete_task(callback: types.CallbackQuery):
    """Удаление работы"""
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
            f"🗑 Работа '*{task_name}*' удалена!",
            parse_mode="Markdown",
            reply_markup=InlineKeyboardMarkup(inline_keyboard=[
                [InlineKeyboardButton(text="📚 Предметы", callback_data="my_subjects")],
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
            sent = await bot.send_message(
                user_id,
                MAIN_MENU_MESSAGE_TEXT,
                reply_markup=get_main_keyboard(user_id)
            )
            await replace_main_menu_message(user_id, sent.chat.id, sent.message_id)
    except Exception as e:
        print(f"Не удалось отправить сообщение пользователю {user_id}: {e}")


@router.callback_query(lambda c: c.data == "my_files_and_tasks")
async def my_files_and_tasks(callback: types.CallbackQuery):
    """Показать все файлы и работы пользователя (группировка по предметам/бригадам)"""
    clear_main_menu_message_id(callback.from_user.id)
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
    
    # Формируем текст в едином формате
    text = f"{STATUS_HINT}\n\n\nРАБОТЫ ПО ПРЕДМЕТАМ:\n\n"

    # ===== РАБОТЫ ПО ПРЕДМЕТАМ =====
    for subject in subjects:
        subject_tasks = session.query(Task).filter_by(subject_id=subject.id, user_id=user.id).all()
        if not subject_tasks:
            continue

        # Сначала несданные/невыполненные, потом сданные
        not_done = [t for t in subject_tasks if t.status != "submitted"]
        done = [t for t in subject_tasks if t.status == "submitted"]
        sorted_tasks = not_done + done

        text += f"📘 {subject.name}:\n"
        for task in sorted_tasks:
            status_emoji = STATUS_EMOJI.get(task.status, "❌")
            text += f"   {status_emoji} {task.name} ({task.category})\n"
        text += "\n"

    # ===== РАБОТЫ ПО БРИГАДАМ =====
    text += "РАБОТЫ ПО БРИГАДАМ:\n\n"
    for team in teams:
        team_tasks = session.query(TeamTask).filter_by(team_id=team.id).all()
        if not team_tasks:
            continue

        text += f"👥 {team.name}:\n"
        for team_task in team_tasks:
            status_emoji = STATUS_EMOJI.get(team_task.status, "❌")
            text += f"   {status_emoji} {team_task.name} ({team_task.category})\n"
        text += "\n"

    # ===== ВСЕ ФАЙЛЫ =====
    text += "\nФАЙЛЫ:\n\n"

    # Индивидуальные файлы по предметам
    for subject in subjects:
        subject_files = session.query(File).filter_by(subject_id=subject.id, uploaded_by=user.id).all()
        if not subject_files:
            continue

        text += f"📘 {subject.name}:\n"
        for file in subject_files:
            file_size_kb = file.file_size / 1024 if file.file_size else 0
            size_str = f"{file_size_kb:.1f} KB" if file_size_kb < 1024 else f"{file_size_kb/1024:.1f} MB"
            text += f"   📄 {file.file_name} ({size_str})\n"
            text += f"   🔗 /download_{file.id}\n"
        text += "\n"

    # Файлы бригад
    for team in teams:
        team_files = session.query(File).filter_by(team_id=team.id).all()
        if not team_files:
            continue

        text += f"👥 {team.name}:\n"
        for file in team_files:
            uploader = session.query(User).filter_by(id=file.uploaded_by).first()
            uploader_name = uploader.username if uploader and uploader.username else "unknown"
            file_size_kb = file.file_size / 1024 if file.file_size else 0
            size_str = f"{file_size_kb:.1f} KB" if file_size_kb < 1024 else f"{file_size_kb/1024:.1f} MB"
            text += f"   📄 {file.file_name} ({size_str}) от @{uploader_name}\n"
            text += f"   🔗 /download_{file.id}\n"
        text += "\n"
    
    # Клавиатура (без кнопки "◀️ Назад", так как она дублирует "🏠 Главное меню")
    keyboard = InlineKeyboardMarkup(inline_keyboard=[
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
    """Быстрое добавление работы (выбор предмета)"""
    session = SessionLocal()
    user = session.query(User).filter_by(telegram_id=callback.from_user.id).first()
    subjects = session.query(Subject).filter_by(user_id=user.id).all()
    
    if not subjects:
        await callback.message.edit_text(
            "❌ У вас нет предметов.\n\n"
            "Сначала создайте предмет в разделе «Предметы».",
            reply_markup=InlineKeyboardMarkup(inline_keyboard=[
                [InlineKeyboardButton(text="📚 Предметы", callback_data="my_subjects")],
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
    """Предмет выбран, запрашиваем название работы"""
    subject_id = int(callback.data.split("_")[3])
    await state.update_data(subject_id=subject_id)
    
    await callback.message.edit_text(
        TASK_NAME_PROMPT,
        reply_markup=get_add_task_flow_cancel_keyboard(subject_id),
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
        await message.answer(
            _AFTER_FILE_DOWNLOAD_HINT,
            reply_markup=_AFTER_FILE_DOWNLOAD_BACK_KB,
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
        await bot.send_message(
            callback.from_user.id,
            _AFTER_FILE_DOWNLOAD_HINT,
            reply_markup=_AFTER_FILE_DOWNLOAD_BACK_KB,
        )
        await callback.answer("✅ Файл отправлен!")
    except Exception as e:
        await callback.answer(f"❌ Ошибка: {e}", show_alert=True)
    
    session.close()