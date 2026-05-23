import logging

from aiogram import Router, types
from aiogram.fsm.context import FSMContext
from aiogram.fsm.state import State, StatesGroup
from aiogram.types import InlineKeyboardMarkup, InlineKeyboardButton
from sqlalchemy.exc import IntegrityError, OperationalError

from models import SessionLocal, User, Team, TeamTask
from handlers.postgres_save import integrity_constraint_name, run_with_pkey_sequence_retry
from datetime import datetime
from keyboards.inline import get_teams_keyboard, get_teams_menu_keyboard, get_after_action_keyboard, get_team_task_status_keyboard, get_team_actions_keyboard, get_new_team_keyboard
from main_menu_tracking import clear_main_menu_message_id
import secrets
import string
from handlers.text_utils import get_message_name_input, escape_markdown
from handlers.input_feedback import (
    TEAM_NAME_PROMPT,
    INVITE_CODE_PROMPT,
    CUSTOM_CATEGORY_PROMPT,
    TEAM_TASK_NAME_PROMPT,
    CATEGORY_LENGTH_ERROR,
    INVITE_CODE_FORMAT_ERROR,
    INVITE_CODE_WRONG_ERROR,
    SAVE_ERROR_GENERIC,
    send_input_flow_failure,
    WRONG_INPUT_USE_INLINE_BUTTONS,
)

router = Router()
logger = logging.getLogger(__name__)


class TeamStates(StatesGroup):
    waiting_for_team_name = State()
    waiting_for_invite_code = State()
    waiting_for_task_name = State()
    waiting_for_task_category = State()
    waiting_for_custom_category = State()

def generate_invite_code():
    alphabet = string.ascii_uppercase + string.digits
    return ''.join(secrets.choice(alphabet) for _ in range(16))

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

CATEGORY_EMOJI = {
    "Упражнение": "📝",
    "Лабораторная работа": "🔬"
}

PRESET_CATEGORIES = [
    "Упражнение",
    "Лабораторная работа",
    "➕ Своя категория"
]

def get_category_keyboard(team_id: int | None = None):
    buttons = []
    for cat in PRESET_CATEGORIES:
        buttons.append([InlineKeyboardButton(text=cat, callback_data=f"team_cat_{cat}")])
    back_callback = f"team_select_{team_id}" if team_id else "my_teams"
    buttons.append([InlineKeyboardButton(text="◀️ Назад", callback_data=back_callback)])
    return InlineKeyboardMarkup(inline_keyboard=buttons)


def get_team_task_flow_cancel_keyboard(team_id: int) -> InlineKeyboardMarkup:
    return InlineKeyboardMarkup(inline_keyboard=[
        [InlineKeyboardButton(text="❌ Отмена", callback_data=f"team_add_task_abort_{team_id}")],
    ])


def build_team_detail_text(team: Team, team_tasks: list) -> str:
    safe_team_name = escape_markdown(team.name)
    members_lines = []
    for i, member in enumerate(team.members, 1):
        member_name = f"@{member.username}" if member.username else f"id{member.telegram_id}"
        members_lines.append(f"{i}. {escape_markdown(member_name)}")
    members_text = "\n".join(members_lines) if members_lines else "Нет участников"

    text = (
        f"{STATUS_HINT}\n\n\n"
        f"БРИГАДА: *{safe_team_name}*\n\n"
        f"Участники:\n{members_text}\n\n"
        f"Код приглашения:\n`{team.invite_code}`\n\n"
    )

    safe_team_name_upper = escape_markdown(team.name.upper())
    text += f"👥 РАБОТЫ БРИГАДЫ {safe_team_name_upper}:\n\n"
    if not team_tasks:
        text += "📭 Нет работ.\n\n"
    else:
        for i, task in enumerate(team_tasks, 1):
            status_emoji = STATUS_EMOJI.get(task.status, "❌")
            safe_task_name = escape_markdown(task.name)
            safe_task_category = escape_markdown(task.category or "Без категории")
            text += f"{i}. {status_emoji} {safe_task_name} ({safe_task_category})\n"
        text += "\n"
    return text


async def render_team_detail_for_callback(callback: types.CallbackQuery, team_id: int) -> bool:
    """Экран бригады: информация + список работ (как у предмета)."""
    session = SessionLocal()
    team = session.query(Team).filter_by(id=team_id).first()
    if not team:
        await callback.message.edit_text(
            "❌ Бригада не найдена!",
            reply_markup=InlineKeyboardMarkup(inline_keyboard=[
                [InlineKeyboardButton(text="👥 Бригады", callback_data="my_teams")],
                [InlineKeyboardButton(text="🏠 Главное меню", callback_data="back_to_main")],
            ]),
        )
        session.close()
        return False

    team_tasks = session.query(TeamTask).filter_by(team_id=team_id).all()
    text = build_team_detail_text(team, team_tasks)
    await callback.message.edit_text(
        text,
        parse_mode="Markdown",
        reply_markup=get_team_actions_keyboard(team_id, team.name),
    )
    session.close()
    return True


@router.callback_query(lambda c: c.data == "my_teams")
async def show_my_teams(callback: types.CallbackQuery, state: FSMContext):
    await state.clear()
    session = SessionLocal()
    user = session.query(User).filter_by(telegram_id=callback.from_user.id).first()
    if not user.teams:
        text = (
            "У вас пока нет бригад.\n\n"
            "Вы можете:\n"
            "• Создать новую бригаду\n"
            "• Вступить в существующую по коду\n\n"
            "Чтобы создать бригаду или вступить по коду, вернитесь на шаг назад "
            "(кнопка «◀️ Назад») и нажмите «Новая бригада»."
        )
    else:
        text = "ВАШИ БРИГАДЫ:"
    await callback.message.edit_text(text, reply_markup=get_teams_keyboard(user.teams))
    await callback.answer()
    session.close()


@router.callback_query(lambda c: c.data.startswith("team_select_"))
async def select_team(callback: types.CallbackQuery):
    team_id = int(callback.data.split("_")[2])
    await render_team_detail_for_callback(callback, team_id)
    await callback.answer()


def _new_team_menu_cancel_kb():
    return InlineKeyboardMarkup(inline_keyboard=[
        [InlineKeyboardButton(text="❌ Отмена", callback_data="new_team_menu")],
    ])


@router.callback_query(lambda c: c.data == "create_team")
async def create_team_start(callback: types.CallbackQuery, state: FSMContext):
    await callback.message.edit_text(
        TEAM_NAME_PROMPT,
        reply_markup=_new_team_menu_cancel_kb(),
    )
    await state.set_state(TeamStates.waiting_for_team_name)
    await callback.answer()


def _insert_team(telegram_id: int, team_name: str) -> tuple[int, str]:
    """Создать бригаду; при коллизии invite_code — новый код (до 3 попыток)."""
    last_error: IntegrityError | None = None
    for _ in range(3):
        invite_code = generate_invite_code()
        session = SessionLocal()
        try:
            user = session.query(User).filter_by(telegram_id=telegram_id).first()
            if not user:
                raise LookupError("user_not_found")
            team = Team(name=team_name, invite_code=invite_code, created_by=user.id)
            session.add(team)
            session.flush()
            team_id = team.id
            user.teams.append(team)
            session.commit()
            return team_id, invite_code
        except IntegrityError as exc:
            session.rollback()
            last_error = exc
            if "invite_code" in integrity_constraint_name(exc):
                continue
            raise
        except Exception:
            session.rollback()
            raise
        finally:
            session.close()
    if last_error:
        raise last_error
    raise RuntimeError("team insert failed")


@router.message(TeamStates.waiting_for_team_name)
async def create_team_name(message: types.Message, state: FSMContext):
    cancel_kb = _new_team_menu_cancel_kb()
    team_id = None
    invite_code = None
    try:
        team_name = get_message_name_input(message)
        if not team_name:
            await send_input_flow_failure(message, TEAM_NAME_PROMPT, cancel_kb)
            return

        try:
            team_id, invite_code = run_with_pkey_sequence_retry(
                "teams",
                lambda: _insert_team(message.from_user.id, team_name),
                log_label=f"создание бригады «{team_name}»",
            )
        except LookupError:
            await message.answer("❌ Пользователь не найден. Нажмите /start.")
            return
        except IntegrityError:
            await send_input_flow_failure(
                message, TEAM_NAME_PROMPT, cancel_kb, note=SAVE_ERROR_GENERIC
            )
            return
        except OperationalError:
            logger.exception("Не удалось создать бригаду (БД недоступна)")
            await send_input_flow_failure(
                message,
                TEAM_NAME_PROMPT,
                cancel_kb,
                note="❌ База данных временно недоступна. Попробуйте через минуту.",
            )
            return
        except Exception:
            logger.exception("Не удалось создать бригаду")
            await send_input_flow_failure(
                message, TEAM_NAME_PROMPT, cancel_kb, note=SAVE_ERROR_GENERIC
            )
            return
    except Exception:
        await send_input_flow_failure(message, TEAM_NAME_PROMPT, cancel_kb)
        return

    await message.answer(
        f"✅ Бригада *{team_name}* создана!\n\n"
        f"🔑 Код приглашения: `{invite_code}`\n\n"
        f"📋 Поделитесь этим кодом с участниками.\n"
        f"⚠️ Код чувствителен к регистру!\n\n"
        f"Что дальше?",
        parse_mode="Markdown",
        reply_markup=get_after_action_keyboard(team_id)
    )
    await state.clear()


@router.callback_query(lambda c: c.data == "join_team")
async def join_team_start(callback: types.CallbackQuery, state: FSMContext):
    await callback.message.edit_text(
        INVITE_CODE_PROMPT,
        reply_markup=_new_team_menu_cancel_kb(),
    )
    await state.set_state(TeamStates.waiting_for_invite_code)
    await callback.answer()


@router.message(TeamStates.waiting_for_invite_code)
async def join_team_with_code(message: types.Message, state: FSMContext):
    invite_kb = _new_team_menu_cancel_kb()
    try:
        if not message.text or not message.text.strip():
            await send_input_flow_failure(
                message, INVITE_CODE_PROMPT, invite_kb, note=INVITE_CODE_FORMAT_ERROR
            )
            return

        invite_code = message.text.strip().upper()
        session = SessionLocal()
        try:
            team = session.query(Team).filter_by(invite_code=invite_code).first()
            if not team:
                await send_input_flow_failure(
                    message, INVITE_CODE_PROMPT, invite_kb, note=INVITE_CODE_WRONG_ERROR
                )
                return

            user = session.query(User).filter_by(telegram_id=message.from_user.id).first()
            if not user:
                await message.answer("❌ Пользователь не найден. Нажмите /start.")
                await state.clear()
                return

            if team in user.teams:
                await message.answer(
                    f"❌ Вы уже состоите в бригаде '{team.name}'!",
                    reply_markup=get_after_action_keyboard(team.id),
                )
                await state.clear()
                return

            user.teams.append(team)
            session.commit()
            safe_team_name = escape_markdown(team.name)
            await message.answer(
                f"✅ Вы вступили в бригаду *{safe_team_name}*!\n\n"
                f"👥 Теперь вы можете:\n"
                f"• Добавлять командные работы\n"
                f"• Отслеживать статус работ\n"
                f"• Видеть прогресс всей бригады",
                parse_mode="Markdown",
            )
            team_tasks = session.query(TeamTask).filter_by(team_id=team.id).all()
            await message.answer(
                build_team_detail_text(team, team_tasks),
                parse_mode="Markdown",
                reply_markup=get_team_actions_keyboard(team.id, team.name),
            )
            await state.clear()
        except Exception:
            session.rollback()
            await send_input_flow_failure(
                message, INVITE_CODE_PROMPT, invite_kb, note=SAVE_ERROR_GENERIC
            )
        finally:
            session.close()
    except Exception:
        await send_input_flow_failure(message, INVITE_CODE_PROMPT, invite_kb)


@router.callback_query(lambda c: c.data.startswith("team_add_task_abort_"))
async def team_add_task_abort(callback: types.CallbackQuery, state: FSMContext):
    await state.clear()
    team_id = int(callback.data.removeprefix("team_add_task_abort_"))
    await render_team_detail_for_callback(callback, team_id)
    await callback.answer()


@router.callback_query(lambda c: c.data.startswith("team_tasks_"))
async def show_team_tasks(callback: types.CallbackQuery):
    """Обратная совместимость: открыть экран бригады."""
    team_id = int(callback.data.split("_")[2])
    await render_team_detail_for_callback(callback, team_id)
    await callback.answer()


@router.callback_query(lambda c: c.data.startswith("add_team_task_"))
async def add_team_task_start(callback: types.CallbackQuery, state: FSMContext):
    team_id = int(callback.data.split("_")[3])
    await state.update_data(team_id=team_id)
    await callback.message.edit_text(
        "Выберите тип работы:",
        reply_markup=get_category_keyboard(team_id)
    )
    await state.set_state(TeamStates.waiting_for_task_category)
    await callback.answer()


@router.message(TeamStates.waiting_for_task_category)
async def team_task_category_wrong_kind(message: types.Message, state: FSMContext):
    data = await state.get_data()
    team_id = data.get("team_id")
    if not team_id:
        await message.answer("❌ Сессия устарела. Нажмите «Бригады» в меню или /start.")
        await state.clear()
        return
    await message.answer(WRONG_INPUT_USE_INLINE_BUTTONS)
    await message.answer(
        "Выберите тип работы:",
        reply_markup=get_category_keyboard(team_id),
    )


@router.callback_query(TeamStates.waiting_for_task_category, lambda c: c.data.startswith("team_cat_"))
async def select_team_task_category(callback: types.CallbackQuery, state: FSMContext):
    category = callback.data.split("team_cat_")[1]
    data = await state.get_data()
    team_id = data.get("team_id")
    if category == "➕ Своя категория":
        await callback.message.edit_text(
            CUSTOM_CATEGORY_PROMPT,
            reply_markup=get_team_task_flow_cancel_keyboard(team_id),
        )
        await state.set_state(TeamStates.waiting_for_custom_category)
        await callback.answer()
        return
    clean_category = category.replace("📝 ", "").replace("🔬 ", "")
    await state.update_data(category=clean_category)
    await callback.message.edit_text(
        TEAM_TASK_NAME_PROMPT,
        reply_markup=get_team_task_flow_cancel_keyboard(team_id),
    )
    await state.set_state(TeamStates.waiting_for_task_name)
    await callback.answer()


@router.message(TeamStates.waiting_for_custom_category)
async def save_team_custom_category(message: types.Message, state: FSMContext):
    data = await state.get_data()
    team_id = data.get("team_id")
    kb = get_team_task_flow_cancel_keyboard(team_id)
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
            TEAM_TASK_NAME_PROMPT,
            reply_markup=kb,
        )
        await state.set_state(TeamStates.waiting_for_task_name)
    except Exception:
        await send_input_flow_failure(message, CUSTOM_CATEGORY_PROMPT, kb)


@router.message(TeamStates.waiting_for_task_name)
async def save_team_task(message: types.Message, state: FSMContext):
    data = await state.get_data()
    team_id = data.get("team_id")
    kb = get_team_task_flow_cancel_keyboard(team_id)
    try:
        task_name = get_message_name_input(message)
        if not task_name:
            await send_input_flow_failure(message, TEAM_TASK_NAME_PROMPT, kb)
            return

        category = data.get("category", "Упражнение")

        def _save() -> tuple[str, str]:
            session = SessionLocal()
            try:
                user = session.query(User).filter_by(telegram_id=message.from_user.id).first()
                if not user or not team_id:
                    raise LookupError("bad_session")
                team = session.query(Team).filter_by(id=team_id).first()
                if not team:
                    raise LookupError("team_not_found")
                team_task = TeamTask(
                    name=task_name,
                    category=category,
                    team_id=team_id,
                    subject_id=None,
                    created_by=user.id,
                    status="not_done",
                )
                session.add(team_task)
                session.commit()
                team_tasks = session.query(TeamTask).filter_by(team_id=team_id).all()
                return build_team_detail_text(team, team_tasks), team.name
            except Exception:
                session.rollback()
                raise
            finally:
                session.close()

        try:
            detail_text, team_name = run_with_pkey_sequence_retry(
                "team_tasks",
                _save,
                log_label=f"добавление работы бригады «{task_name}»",
            )
        except LookupError as exc:
            if str(exc) == "team_not_found":
                await message.answer("❌ Бригада не найдена. Откройте бригаду снова.")
            else:
                await message.answer(
                    "❌ Ошибка: откройте бригаду снова и повторите добавление работы."
                )
            await state.clear()
            return
        except IntegrityError:
            await send_input_flow_failure(
                message, TEAM_TASK_NAME_PROMPT, kb, note=SAVE_ERROR_GENERIC
            )
            return
        except OperationalError:
            logger.exception("Не удалось добавить работу бригады (БД недоступна)")
            await send_input_flow_failure(
                message,
                TEAM_TASK_NAME_PROMPT,
                kb,
                note="❌ База данных временно недоступна. Попробуйте через минуту.",
            )
            return
        except Exception:
            logger.exception("Не удалось добавить работу бригады")
            await send_input_flow_failure(
                message, TEAM_TASK_NAME_PROMPT, kb, note=SAVE_ERROR_GENERIC
            )
            return

        await message.answer(
            detail_text,
            parse_mode="Markdown",
            reply_markup=get_team_actions_keyboard(team_id, team_name),
        )
        await state.clear()
    except Exception:
        await send_input_flow_failure(message, TEAM_TASK_NAME_PROMPT, kb)


@router.callback_query(lambda c: c.data.startswith("edit_team_task_"))
async def edit_team_task_status(callback: types.CallbackQuery):
    """Выбор работы для изменения статуса (как у предмета)."""
    team_id = int(callback.data.split("_")[3])
    session = SessionLocal()
    tasks = session.query(TeamTask).filter_by(team_id=team_id).all()
    if not tasks:
        await callback.message.edit_text(
            "❌ Нет работ для изменения статуса.",
            reply_markup=InlineKeyboardMarkup(inline_keyboard=[
                [InlineKeyboardButton(text="Добавить новую работу", callback_data=f"add_team_task_{team_id}")],
                [InlineKeyboardButton(text="◀️ Назад", callback_data=f"team_select_{team_id}")],
            ]),
        )
        await callback.answer()
        session.close()
        return

    keyboard = InlineKeyboardMarkup(inline_keyboard=[
        [
            InlineKeyboardButton(
                text=f"{STATUS_EMOJI.get(task.status, '🔴')} {task.name}",
                callback_data=f"select_team_task_{task.id}_{team_id}",
            )
        ]
        for task in tasks
    ] + [[InlineKeyboardButton(text="◀️ Назад", callback_data=f"team_select_{team_id}")]])
    await callback.message.edit_text(
        "Выберите работу для изменения статуса:",
        reply_markup=keyboard,
    )
    session.close()
    await callback.answer()


@router.callback_query(lambda c: c.data.startswith("select_team_task_"))
async def show_team_task_status_options(callback: types.CallbackQuery):
    parts = callback.data.split("_")
    task_id = int(parts[3])
    team_id = int(parts[4])
    await callback.message.edit_text(
        f"{STATUS_HINT}\n\n\nВыберите новый статус:",
        reply_markup=get_team_task_status_keyboard(task_id, team_id),
    )
    await callback.answer()


@router.callback_query(lambda c: c.data.startswith("team_task_edit_"))
async def show_team_task_status_legacy(callback: types.CallbackQuery):
    """Обратная совместимость со старыми callback."""
    parts = callback.data.split("_")
    team_id = int(parts[3])
    task_id = int(parts[4])
    await callback.message.edit_text(
        f"{STATUS_HINT}\n\n\nВыберите новый статус:",
        reply_markup=get_team_task_status_keyboard(task_id, team_id),
    )
    await callback.answer()


@router.callback_query(lambda c: c.data.startswith("team_status_"))
async def update_team_task_status(callback: types.CallbackQuery):
    parts = callback.data.split("_")
    if len(parts) < 5:
        await callback.answer("Ошибка формата данных", show_alert=True)
        return
    try:
        task_id = int(parts[2])
        team_id = int(parts[3])
        # Статусы могут содержать "_" (например, not_submitted),
        # поэтому собираем хвост callback_data целиком.
        status_key = "_".join(parts[4:])
    except (IndexError, ValueError) as e:
        await callback.answer(f"Ошибка разбора данных: {e}", show_alert=True)
        return
    STATUS_MAP = {
        "not_done": "not_done",
        "not_submitted": "not_submitted",
        "submitted": "submitted",
        # Обратная совместимость со старым форматом callback_data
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
    task = session.query(TeamTask).filter_by(id=task_id).first()
    if not task:
        await callback.answer("Работа не найдена", show_alert=True)
        session.close()
        return
    task.status = status
    session.commit()
    session.close()
    await render_team_detail_for_callback(callback, team_id)
    await callback.answer("Статус обновлён")


@router.callback_query(lambda c: c.data.startswith("team_delete_task_"))
async def delete_team_task(callback: types.CallbackQuery):
    parts = callback.data.split("_")
    if len(parts) < 5:
        await callback.answer("Ошибка формата данных", show_alert=True)
        return
    try:
        task_id = int(parts[3])
        team_id = int(parts[4])
    except (IndexError, ValueError) as e:
        await callback.answer(f"Ошибка разбора данных: {e}", show_alert=True)
        return
    session = SessionLocal()
    task = session.query(TeamTask).filter_by(id=task_id).first()
    if not task:
        await callback.answer("Работа не найдена", show_alert=True)
        session.close()
        return
    task_name = task.name
    session.delete(task)
    session.commit()
    session.close()
    await render_team_detail_for_callback(callback, team_id)
    await callback.answer(f"Работа «{task_name}» удалена")


@router.callback_query(lambda c: c.data.startswith("team_members_"))
async def show_team_members(callback: types.CallbackQuery):
    team_id = int(callback.data.split("_")[2])
    session = SessionLocal()
    team = session.query(Team).filter_by(id=team_id).first()
    if not team:
        await callback.message.edit_text(
            "❌ Бригада не найдена!",
            reply_markup=InlineKeyboardMarkup(inline_keyboard=[
                [InlineKeyboardButton(text="👥 Бригады", callback_data="my_teams")],
                [InlineKeyboardButton(text="🏠 Главное меню", callback_data="back_to_main")]
            ])
        )
        await callback.answer()
        session.close()
        return
    members_text = "👥 УЧАСТНИКИ БРИГАДЫ:\n\n"
    for i, member in enumerate(team.members, 1):
        name = f"@{member.username}" if member.username else f"id{member.telegram_id}"
        members_text += f"{i}. {name}\n"
    await callback.message.edit_text(
        members_text,
        reply_markup=get_team_actions_keyboard(team_id, team.name)
    )
    await callback.answer()
    session.close()


@router.callback_query(lambda c: c.data.startswith("team_code_"))
async def show_team_code(callback: types.CallbackQuery):
    team_id = int(callback.data.split("_")[2])
    session = SessionLocal()
    team = session.query(Team).filter_by(id=team_id).first()
    if not team:
        await callback.message.edit_text(
            "❌ Бригада не найдена!",
            reply_markup=InlineKeyboardMarkup(inline_keyboard=[
                [InlineKeyboardButton(text="👥 Бригады", callback_data="my_teams")],
                [InlineKeyboardButton(text="🏠 Главное меню", callback_data="back_to_main")]
            ])
        )
        await callback.answer()
        session.close()
        return
    await callback.message.edit_text(
        f"🔑 КОД ПРИГЛАШЕНИЯ ДЛЯ БРИГАДЫ *{team.name}*:\n\n"
        f"`{team.invite_code}`\n\n"
        f"📋 Поделитесь этим кодом с новыми участниками!\n"
        f"⚠️ Код чувствителен к регистру.",
        parse_mode="Markdown",
        reply_markup=get_team_actions_keyboard(team_id, team.name)
    )
    await callback.answer()
    session.close()


@router.callback_query(lambda c: c.data.startswith("leave_team_"))
async def leave_team(callback: types.CallbackQuery):
    team_id = int(callback.data.split("_")[2])
    session = SessionLocal()
    user = session.query(User).filter_by(telegram_id=callback.from_user.id).first()
    team = session.query(Team).filter_by(id=team_id).first()
    if not team:
        await callback.message.edit_text(
            "❌ Бригада не найдена!",
            reply_markup=get_teams_keyboard(user.teams)
        )
        session.close()
        await callback.answer()
        return
    if team not in user.teams:
        await callback.message.edit_text(
            "❌ Вы не состоите в этой бригаде!",
            reply_markup=get_teams_keyboard(user.teams)
        )
        session.close()
        await callback.answer()
        return
    team_name = team.name
    user.teams.remove(team)
    remaining_members = len(team.members)
    if remaining_members == 0:
        session.delete(team)
        session.commit()
        await callback.message.edit_text(
            f"✅ Вы покинули бригаду '{team_name}'.\n\n"
            "Бригада была удалена, так как стала пустой.\n\n"
            "Что дальше?",
            reply_markup=get_teams_keyboard(user.teams)
        )
    else:
        session.commit()
        await callback.message.edit_text(
            f"✅ Вы покинули бригаду '{team_name}'.\n\n"
            "Что дальше?",
            reply_markup=get_teams_keyboard(user.teams)
        )
    session.close()
    await callback.answer()

@router.callback_query(lambda c: c.data == "teams_menu")
async def teams_menu(callback: types.CallbackQuery, state: FSMContext):
    """Показать меню бригад"""
    await state.clear()
    clear_main_menu_message_id(callback.from_user.id)
    await callback.message.edit_text(
        "УПРАВЛЕНИЕ БРИГАДАМИ\n\n"
        "Выберите действие:\n\n"
        "• Откройте список бригад, чтобы выбрать нужную\n"
        "• Нажмите «Новая бригада», чтобы создать новую бригаду или вступить в существующую",
        reply_markup=get_teams_menu_keyboard()
    )
    await callback.answer()


@router.callback_query(lambda c: c.data == "new_team_menu")
async def new_team_menu(callback: types.CallbackQuery, state: FSMContext):
    """Показать меню новой бригады"""
    await state.clear()
    await callback.message.edit_text(
        "Выберите действие:\n\n"
        "• «Создать бригаду» — если хотите создать новую\n"
        "• «Вступить в бригаду» — если у вас уже есть код приглашения",
        reply_markup=get_new_team_keyboard()
    )
    await callback.answer()
