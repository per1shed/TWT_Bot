from aiogram import Router, types
from aiogram.fsm.context import FSMContext
from aiogram.fsm.state import State, StatesGroup
from aiogram.types import InlineKeyboardMarkup, InlineKeyboardButton
from models import SessionLocal, User, Team, Subject, TeamTask
from datetime import datetime
from keyboards.inline import get_teams_keyboard, get_teams_menu_keyboard, get_after_action_keyboard, get_team_tasks_keyboard, get_team_task_status_keyboard, get_team_actions_keyboard, get_new_team_keyboard
import secrets
import string
from bot import bot
from handlers.text_utils import get_message_name_input, escape_markdown

router = Router()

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


def build_team_overview_text(team: Team) -> str:
    safe_team_name = escape_markdown(team.name)
    members_lines = []
    for i, member in enumerate(team.members, 1):
        member_name = f"@{member.username}" if member.username else f"id{member.telegram_id}"
        members_lines.append(f"{i}. {escape_markdown(member_name)}")
    members_text = "\n".join(members_lines) if members_lines else "Нет участников"
    return (
        f"БРИГАДА: *{safe_team_name}*\n\n"
        f"Участники:\n{members_text}\n\n"
        f"Код приглашения:\n`{team.invite_code}`\n\n"
        f"Выберите действие:"
    )


async def notify_team_members(team_id, message_text, exclude_user_id=None, send_menu=False):
    session = SessionLocal()
    team = session.query(Team).filter_by(id=team_id).first()
    if team:
        for member in team.members:
            if exclude_user_id and member.telegram_id == exclude_user_id:
                continue
            try:
                await bot.send_message(member.telegram_id, message_text, parse_mode="Markdown")
                if send_menu:
                    await bot.send_message(
                        member.telegram_id,
                        build_team_overview_text(team),
                        parse_mode="Markdown",
                        reply_markup=get_team_actions_keyboard(team.id, team.name)
                    )
            except Exception as e:
                print(f"Не удалось отправить сообщение пользователю {member.telegram_id}: {e}")
    session.close()


@router.callback_query(lambda c: c.data == "my_teams")
async def show_my_teams(callback: types.CallbackQuery, state: FSMContext):
    await state.clear()
    session = SessionLocal()
    user = session.query(User).filter_by(telegram_id=callback.from_user.id).first()
    if not user.teams:
        text = "У вас пока нет бригад.\n\nВы можете:\n• Создать новую бригаду\n• Вступить в существующую по коду"
    else:
        text = "ВАШИ БРИГАДЫ:"
    await callback.message.edit_text(text, reply_markup=get_teams_keyboard(user.teams))
    await callback.answer()
    session.close()


@router.callback_query(lambda c: c.data.startswith("team_select_"))
async def select_team(callback: types.CallbackQuery):
    team_id = int(callback.data.split("_")[2])
    session = SessionLocal()
    team = session.query(Team).filter_by(id=team_id).first()
    if team:
        await callback.message.edit_text(
            build_team_overview_text(team),
            parse_mode="Markdown",
            reply_markup=get_team_actions_keyboard(team_id, team.name)
        )
    session.close()
    await callback.answer()


@router.callback_query(lambda c: c.data == "create_team")
async def create_team_start(callback: types.CallbackQuery, state: FSMContext):
    await callback.message.edit_text(
        "Введите название бригады:",
        reply_markup=InlineKeyboardMarkup(inline_keyboard=[
            [InlineKeyboardButton(text="❌ Отмена", callback_data="new_team_menu")]
        ])
    )
    await state.set_state(TeamStates.waiting_for_team_name)
    await callback.answer()


@router.message(TeamStates.waiting_for_team_name)
async def create_team_name(message: types.Message, state: FSMContext):
    team_name = get_message_name_input(message)
    if not team_name:
        await message.answer("❌ Отправьте текст или стикер (emoji) для названия бригады.")
        return

    session = SessionLocal()
    team_id = None
    invite_code = None
    try:
        user = session.query(User).filter_by(telegram_id=message.from_user.id).first()
        if not user:
            await message.answer("❌ Пользователь не найден. Нажмите /start.")
            return

        invite_code = generate_invite_code()
        team = Team(name=team_name, invite_code=invite_code, created_by=user.id)
        session.add(team)
        session.flush()
        team_id = team.id
        user.teams.append(team)
        session.commit()
    except Exception as e:
        session.rollback()
        await message.answer(f"❌ Не удалось создать бригаду: {e}")
        return
    finally:
        session.close()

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
        "🔑 Введите код приглашения для вступления в бригаду:\n\n"
        "Код должен быть скопирован полностью, включая все буквы и цифры.",
        reply_markup=InlineKeyboardMarkup(inline_keyboard=[
            [InlineKeyboardButton(text="❌ Отмена", callback_data="new_team_menu")]
        ])
    )
    await state.set_state(TeamStates.waiting_for_invite_code)
    await callback.answer()


@router.message(TeamStates.waiting_for_invite_code)
async def join_team_with_code(message: types.Message, state: FSMContext):
    invite_code = message.text.strip().upper()
    session = SessionLocal()
    team = session.query(Team).filter_by(invite_code=invite_code).first()
    if not team:
        await message.answer(
            "❌ Неверный код приглашения!\n\n"
            "Проверьте код и попробуйте снова.",
            reply_markup=get_teams_keyboard([])
        )
        await state.clear()
        session.close()
        return
    user = session.query(User).filter_by(telegram_id=message.from_user.id).first()
    safe_team_name = escape_markdown(team.name)
    if team in user.teams:
        await message.answer(
            f"❌ Вы уже состоите в бригаде '{team.name}'!",
            reply_markup=get_after_action_keyboard(team.id)
        )
        await state.clear()
        session.close()
        return
    user.teams.append(team)
    session.commit()
    username = user.username or f"id{user.telegram_id}"
    safe_username = escape_markdown(username)
    notification_text = f"👋 *{safe_username}* присоединился(ась) к бригаде *{safe_team_name}*!\n\n👥 Теперь в бригаде {len(team.members)} участников."
    for member in team.members:
        if member.telegram_id == message.from_user.id:
            continue
        try:
            await bot.send_message(member.telegram_id, notification_text, parse_mode="Markdown")
            await bot.send_message(
                member.telegram_id,
                f"👥 БРИГАДА: *{safe_team_name}*\n\nВыберите действие:",
                parse_mode="Markdown",
                reply_markup=get_team_actions_keyboard(team.id, team.name)
            )
        except Exception as e:
            print(f"Не удалось отправить сообщение пользователю {member.telegram_id}: {e}")
    await message.answer(
        f"✅ Вы вступили в бригаду *{safe_team_name}*!\n\n"
        f"👥 Теперь вы можете:\n"
        f"• Добавлять командные работы\n"
        f"• Отслеживать статус работ\n"
        f"• Видеть прогресс всей бригады",
        parse_mode="Markdown"
    )
    await message.answer(
        build_team_overview_text(team),
        parse_mode="Markdown",
        reply_markup=get_team_actions_keyboard(team.id, team.name)
    )
    await state.clear()
    session.close()


@router.callback_query(lambda c: c.data.startswith("team_tasks_"))
async def show_team_tasks(callback: types.CallbackQuery):
    team_id = int(callback.data.split("_")[2])
    session = SessionLocal()
    team_tasks = session.query(TeamTask).filter_by(team_id=team_id).all()
    team = session.query(Team).filter_by(id=team_id).first()
    team_name = team.name if team else "Неизвестная бригада"
    if not team_tasks:
        text = f"📭 Нет командных работ в бригаде '{team_name}'"
    else:
        text = f"{STATUS_HINT}\n\n\nКОМАНДНЫЕ РАБОТЫ '{team_name}':\n\n"
        for i, task in enumerate(team_tasks, 1):
            status_emoji = STATUS_EMOJI.get(task.status, "❌")
            task_category = task.category or "Без категории"
            text += f"{i}. {status_emoji} {task.name} ({task_category})\n"
    if not team_tasks:
        text = f"{STATUS_HINT}\n\n\n{text}"
    await callback.message.edit_text(
        text,
        reply_markup=get_team_tasks_keyboard(team_tasks, team_id)
    )
    session.close()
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


@router.callback_query(TeamStates.waiting_for_task_category, lambda c: c.data.startswith("team_cat_"))
async def select_team_task_category(callback: types.CallbackQuery, state: FSMContext):
    category = callback.data.split("team_cat_")[1]
    if category == "➕ Своя категория":
        await callback.message.edit_text(
            "📝 Введите название своей категории:\n\n"
            "Например: 'Презентация', 'Тест', 'Экзамен' и т.д."
        )
        await state.set_state(TeamStates.waiting_for_custom_category)
        await callback.answer()
        return
    clean_category = category.replace("📝 ", "").replace("🔬 ", "")
    await state.update_data(category=clean_category)
    await callback.message.edit_text("Введите название командной работы:")
    await state.set_state(TeamStates.waiting_for_task_name)
    await callback.answer()


@router.message(TeamStates.waiting_for_custom_category)
async def save_team_custom_category(message: types.Message, state: FSMContext):
    custom_category = get_message_name_input(message)
    if not custom_category:
        await message.answer("❌ Отправьте текст или стикер (emoji) для названия категории.")
        return

    if len(custom_category) > 30:
        await message.answer("❌ Название категории не должно превышать 30 символов. Попробуйте снова:")
        return
    await state.update_data(category=custom_category)
    await message.answer("Введите название командной работы:")
    await state.set_state(TeamStates.waiting_for_task_name)


@router.message(TeamStates.waiting_for_task_name)
async def save_team_task(message: types.Message, state: FSMContext):
    task_name = get_message_name_input(message)
    if not task_name:
        await message.answer("❌ Отправьте текст или стикер (emoji) для названия работы.")
        return

    data = await state.get_data()
    team_id = data.get('team_id')
    category = data.get('category', 'Упражнение')
    session = SessionLocal()
    user = session.query(User).filter_by(telegram_id=message.from_user.id).first()
    team = session.query(Team).filter_by(id=team_id).first()
    subject = session.query(Subject).filter_by(user_id=user.id).first()
    if not subject:
        await message.answer(
            "❌ У вас нет ни одного предмета.\n\n"
            "Сначала создайте предмет через раздел 'Предметы'.",
            reply_markup=InlineKeyboardMarkup(inline_keyboard=[
                [InlineKeyboardButton(text="📚 Предметы", callback_data="my_subjects")],
                [InlineKeyboardButton(text="🏠 Главное меню", callback_data="back_to_main")]
            ])
        )
        session.close()
        await state.clear()
        return
    team_name = team.name if team else "Неизвестная бригада"
    username = user.username or f"id{user.telegram_id}"
    safe_team_name = escape_markdown(team_name)
    safe_category = escape_markdown(category)
    safe_task_name = escape_markdown(task_name)
    safe_username = escape_markdown(username)
    team_task = TeamTask(
        name=task_name,
        category=category,
        team_id=team_id,
        subject_id=subject.id,
        created_by=user.id,
        status="not_done"
    )
    session.add(team_task)
    session.commit()
    team_tasks = session.query(TeamTask).filter_by(team_id=team_id).all()
    session.close()
    cat_emoji = CATEGORY_EMOJI.get(category, "📌")
    await notify_team_members(
        team_id,
        f"📢 *{safe_username}* добавил(а) новую командную работу в бригаду *{safe_team_name}*!\n\n"
        f"{cat_emoji} *{safe_category}*\n"
        f"{safe_task_name}\n\n"
        f"Статус: {STATUS_EMOJI['not_done']} {STATUS_TEXT['not_done']}",
        exclude_user_id=message.from_user.id,
        send_menu=True
    )
    text = f"{STATUS_HINT}\n\n\nКОМАНДНЫЕ РАБОТЫ '{team_name}':\n\n"
    for i, task in enumerate(team_tasks, 1):
        status_emoji = STATUS_EMOJI.get(task.status, "❌")
        task_category = task.category or "Без категории"
        text += f"{i}. {status_emoji} {task.name} ({task_category})\n"
    await message.answer(
        text,
        reply_markup=get_team_tasks_keyboard(team_tasks, team_id)
    )
    await state.clear()


@router.callback_query(lambda c: c.data.startswith("team_task_edit_"))
async def show_team_task_status(callback: types.CallbackQuery):
    parts = callback.data.split("_")
    team_id = int(parts[3])
    task_id = int(parts[4])
    await callback.message.edit_text(
        f"{STATUS_HINT}\n\n\nВыберите новый статус для командной работы:",
        reply_markup=get_team_task_status_keyboard(task_id, team_id)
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
    user = session.query(User).filter_by(telegram_id=callback.from_user.id).first()
    team = session.query(Team).filter_by(id=team_id).first()
    if not task:
        await callback.answer("Работа не найдена", show_alert=True)
        session.close()
        return
    task_name = task.name
    task_category = task.category
    old_status_emoji = STATUS_EMOJI.get(task.status, "❌")
    old_status_text = STATUS_TEXT.get(task.status, "Неизвестно")
    username = user.username if user.username else f"id{user.telegram_id}"
    team_name = team.name if team else "Неизвестная бригада"
    safe_username = escape_markdown(username)
    safe_team_name = escape_markdown(team_name)
    safe_task_name = escape_markdown(task_name)
    safe_task_category = escape_markdown(task_category)
    task.status = status
    session.commit()
    session.close()
    status_emoji = STATUS_EMOJI.get(status, "❌")
    status_text = STATUS_TEXT.get(status, "Неизвестно")
    await callback.message.edit_text(
        f"{STATUS_HINT}\n\n\n✅ Статус работы '*{safe_task_name}*' обновлен на: {status_emoji} {status_text}",
        parse_mode="Markdown",
        reply_markup=get_after_action_keyboard(team_id)
    )
    notification_text = (
        f"🔄 *{safe_username}* изменил(а) статус командной работы в бригаде *{safe_team_name}*!\n\n"
        f"📝 *{safe_task_name}*\n"
        f"📋 Категория: {safe_task_category}\n\n"
        f"Статус изменен с: {old_status_emoji} {old_status_text}\n\n"
        f"на: {status_emoji} {status_text}"
    )
    await notify_team_members(
        team_id,
        notification_text,
        exclude_user_id=callback.from_user.id,
        send_menu=True
    )
    await callback.answer()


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
    user = session.query(User).filter_by(telegram_id=callback.from_user.id).first()
    if not task:
        await callback.answer("Работа не найдена", show_alert=True)
        session.close()
        return
    task_name = task.name
    username = user.username if user.username else f"id{user.telegram_id}"
    team = session.query(Team).filter_by(id=team_id).first()
    team_name = team.name if team else "Неизвестная бригада"
    safe_task_name = escape_markdown(task_name)
    safe_username = escape_markdown(username)
    safe_team_name = escape_markdown(team_name)
    session.delete(task)
    session.commit()
    session.close()
    await callback.message.edit_text(
        f"🗑 Командная работа '*{safe_task_name}*' удалена!",
        parse_mode="Markdown",
        reply_markup=get_after_action_keyboard(team_id)
    )
    notification_text = (
        f"🗑 *{safe_username}* удалил(а) командную работу в бригаде *{safe_team_name}*!\n\n"
        f"📝 *{safe_task_name}*"
    )
    await notify_team_members(
        team_id,
        notification_text,
        exclude_user_id=callback.from_user.id,
        send_menu=True
    )
    await callback.answer()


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
    team_members = list(team.members)
    username = user.username or f"id{user.telegram_id}"
    user.teams.remove(team)
    remaining_members = len(team.members)
    for member in team_members:
        if member.telegram_id != callback.from_user.id:
            try:
                await bot.send_message(
                    member.telegram_id,
                    f"👋 *{username}* покинул(а) бригаду *{team_name}*!\n\n"
                    f"👥 Теперь в бригаде {remaining_members} участников.",
                    parse_mode="Markdown"
                )
                if remaining_members > 0:
                    await bot.send_message(
                        member.telegram_id,
                        f"👥 БРИГАДА: *{team_name}*\n\nВыберите действие:",
                        parse_mode="Markdown",
                        reply_markup=get_team_actions_keyboard(team_id, team_name)
                    )
            except Exception as e:
                print(f"Не удалось отправить сообщение {member.telegram_id}: {e}")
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
