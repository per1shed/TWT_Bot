from aiogram import Router, types
from aiogram.fsm.context import FSMContext
from aiogram.fsm.state import State, StatesGroup
from aiogram.types import InlineKeyboardMarkup, InlineKeyboardButton
from models import SessionLocal, User, Team, Subject, TeamTask
from datetime import datetime
from keyboards.inline import get_teams_keyboard, get_teams_menu_keyboard, get_after_action_keyboard, get_team_tasks_keyboard, get_team_task_status_keyboard
import secrets
import string
from bot import bot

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

# ✅ ТОЛЬКО 2 КАТЕГОРИИ (как в личных задачах)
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
    """Клавиатура выбора категории для командных задач"""
    buttons = []
    for cat in PRESET_CATEGORIES:
        buttons.append([InlineKeyboardButton(text=cat, callback_data=f"team_cat_{cat}")])
    buttons.append([InlineKeyboardButton(text="◀️ Назад", callback_data="my_teams")])
    return InlineKeyboardMarkup(inline_keyboard=buttons)


async def notify_team_members(team_id, message_text, exclude_user_id=None, send_menu=False):
    """Уведомление всех участников бригады, кроме exclude_user_id"""
    session = SessionLocal()
    team = session.query(Team).filter_by(id=team_id).first()
    
    if not team:
        session.close()
        return
    
    for member in team.members:
        if exclude_user_id and member.telegram_id == exclude_user_id:
            continue
        try:
            await bot.send_message(member.telegram_id, message_text, parse_mode="Markdown")
            
            if send_menu:
                from keyboards.inline import get_team_actions_keyboard
                await bot.send_message(
                    member.telegram_id,
                    f"👥 БРИГАДА: *{team.name}*\n\nВыберите действие:",
                    parse_mode="Markdown",
                    reply_markup=get_team_actions_keyboard(team.id, team.name)
                )
        except Exception as e:
            print(f"Не удалось отправить сообщение пользователю {member.telegram_id}: {e}")
    
    session.close()


@router.callback_query(lambda c: c.data == "my_teams")
async def show_my_teams(callback: types.CallbackQuery, state: FSMContext):
    """Показать список бригад пользователя"""
    await state.clear()
    
    session = SessionLocal()
    user = session.query(User).filter_by(telegram_id=callback.from_user.id).first()
    
    if not user.teams:
        text = "👥 У вас пока нет бригад.\n\nВы можете:\n• Создать новую бригаду\n• Вступить в существующую по коду"
    else:
        text = "👥 ВАШИ БРИГАДЫ:\n\n"
        for team in user.teams:
            members_count = len(team.members)
            tasks_count = session.query(TeamTask).filter_by(team_id=team.id).count()
            text += f"• {team.name}\n   👥 {members_count} участников | 📚 {tasks_count} задач\n\n"
    
    await callback.message.edit_text(text, reply_markup=get_teams_keyboard(user.teams))
    await callback.answer()
    session.close()


@router.callback_query(lambda c: c.data.startswith("team_select_"))
async def select_team(callback: types.CallbackQuery):
    """Выбор бригады для просмотра"""
    team_id = int(callback.data.split("_")[2])
    session = SessionLocal()
    team = session.query(Team).filter_by(id=team_id).first()
    
    if team:
        from keyboards.inline import get_team_actions_keyboard
        await callback.message.edit_text(
            f"👥 БРИГАДА: *{team.name}*\n\nВыберите действие:",
            parse_mode="Markdown",
            reply_markup=get_team_actions_keyboard(team_id, team.name)
        )
    session.close()
    await callback.answer()


@router.callback_query(lambda c: c.data == "create_team")
async def create_team_start(callback: types.CallbackQuery, state: FSMContext):
    """Начать создание бригады"""
    await callback.message.edit_text("📝 Введите название бригады:")
    await state.set_state(TeamStates.waiting_for_team_name)
    await callback.answer()


@router.message(TeamStates.waiting_for_team_name)
async def create_team_name(message: types.Message, state: FSMContext):
    """Создание бригады"""
    session = SessionLocal()
    user = session.query(User).filter_by(telegram_id=message.from_user.id).first()
    
    invite_code = generate_invite_code()
    team = Team(name=message.text, invite_code=invite_code, created_by=user.id)
    session.add(team)
    session.flush()
    
    user.teams.append(team)
    session.commit()
    
    await message.answer(
        f"✅ Бригада *{message.text}* создана!\n\n"
        f"🔑 Код приглашения: `{invite_code}`\n\n"
        f"📋 Поделитесь этим кодом с участниками.\n"
        f"⚠️ Код чувствителен к регистру!\n\n"
        f"Что дальше?",
        parse_mode="Markdown",
        reply_markup=get_after_action_keyboard(team.id)
    )
    await state.clear()
    session.close()


@router.callback_query(lambda c: c.data == "join_team")
async def join_team_start(callback: types.CallbackQuery, state: FSMContext):
    """Начать вступление в бригаду по коду"""
    await callback.message.edit_text(
        "🔑 Введите код приглашения для вступления в бригаду:\n\n"
        "Код должен быть скопирован полностью, включая все буквы и цифры."
    )
    await state.set_state(TeamStates.waiting_for_invite_code)
    await callback.answer()


@router.message(TeamStates.waiting_for_invite_code)
async def join_team_with_code(message: types.Message, state: FSMContext):
    """Вступление в бригаду по коду"""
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
    
    if team in user.teams:
        await message.answer(
            f"❌ Вы уже состоите в бригаде '{team.name}'!",
            reply_markup=get_after_action_keyboard(team.id)
        )
        await state.clear()
        session.close()
        return
    
    # Добавляем пользователя в бригаду
    user.teams.append(team)
    session.commit()
    
    username = user.username or f"id{user.telegram_id}"
    
    # Уведомляем всех участников
        # Уведомляем всех участников бригады о новом пользователе
    notification_text = f"👋 *{username}* присоединился(ась) к бригаде *{team.name}*!\n\n👥 Теперь в бригаде {len(team.members)} участников."
    
    for member in team.members:
        if member.telegram_id == message.from_user.id:
            continue
        try:
            await bot.send_message(member.telegram_id, notification_text, parse_mode="Markdown")
            
            # ✅ После уведомления отправляем меню бригады
            from keyboards.inline import get_team_actions_keyboard
            await bot.send_message(
                member.telegram_id,
                f"👥 БРИГАДА: *{team.name}*\n\nВыберите действие:",
                parse_mode="Markdown",
                reply_markup=get_team_actions_keyboard(team.id, team.name)
            )
        except Exception as e:
            print(f"Не удалось отправить сообщение пользователю {member.telegram_id}: {e}")
    
    # Ответ новому пользователю (сразу с меню бригады)
    from keyboards.inline import get_team_actions_keyboard
    await message.answer(
        f"✅ Вы вступили в бригаду *{team.name}*!\n\n"
        f"👥 Теперь вы можете:\n"
        f"• Добавлять командные задачи\n"
        f"• Отслеживать статус задач\n"
        f"• Видеть прогресс всей бригады",
        parse_mode="Markdown"
    )
    
    # ✅ Отправляем меню бригады новому пользователю
    await message.answer(
        f"👥 БРИГАДА: *{team.name}*\n\nВыберите действие:",
        parse_mode="Markdown",
        reply_markup=get_team_actions_keyboard(team.id, team.name)
    )
    
    await state.clear()
    session.close()


@router.callback_query(lambda c: c.data.startswith("team_tasks_"))
async def show_team_tasks(callback: types.CallbackQuery):
    """Показать список командных задач"""
    team_id = int(callback.data.split("_")[2])
    
    session = SessionLocal()
    team_tasks = session.query(TeamTask).filter_by(team_id=team_id).all()
    team = session.query(Team).filter_by(id=team_id).first()
    
    team_name = team.name if team else "Неизвестная бригада"
    
    if not team_tasks:
        text = f"📭 Нет командных задач в бригаде '{team_name}'"
    else:
        text = f"📚 КОМАНДНЫЕ ЗАДАЧИ БРИГАДЫ '{team_name}':\n\n"
        for i, task in enumerate(team_tasks, 1):
            status_emoji = STATUS_EMOJI.get(task.status, "❌")
            cat_emoji = CATEGORY_EMOJI.get(task.category, "📌")
            text += f"{i}. {status_emoji} {cat_emoji} {task.name}\n"
    
    await callback.message.edit_text(
        text,
        reply_markup=get_team_tasks_keyboard(team_tasks, team_id)
    )
    session.close()
    await callback.answer()


@router.callback_query(lambda c: c.data.startswith("add_team_task_"))
async def add_team_task_start(callback: types.CallbackQuery, state: FSMContext):
    """Начать добавление командной задачи"""
    team_id = int(callback.data.split("_")[3])
    await state.update_data(team_id=team_id)
    
    await callback.message.edit_text(
        "📋 Выберите тип задачи:",
        reply_markup=get_category_keyboard()
    )
    await state.set_state(TeamStates.waiting_for_task_category)
    await callback.answer()


@router.callback_query(TeamStates.waiting_for_task_category, lambda c: c.data.startswith("team_cat_"))
async def select_team_task_category(callback: types.CallbackQuery, state: FSMContext):
    """Выбор категории командной задачи"""
    category = callback.data.split("team_cat_")[1]
    
    if category == "➕ Своя категория":
        await callback.message.edit_text(
            "📝 Введите название своей категории:\n\n"
            "Например: 'Презентация', 'Тест', 'Экзамен' и т.д."
        )
        await state.set_state(TeamStates.waiting_for_custom_category)
        await callback.answer()
        return
    
    # Убираем эмодзи из названия категории
    clean_category = category.replace("📝 ", "").replace("🔬 ", "")
    await state.update_data(category=clean_category)
    await callback.message.edit_text("📝 Введите название командной задачи:")
    await state.set_state(TeamStates.waiting_for_task_name)
    await callback.answer()


@router.message(TeamStates.waiting_for_custom_category)
async def save_team_custom_category(message: types.Message, state: FSMContext):
    """Сохранение своей категории для командной задачи"""
    custom_category = message.text.strip()
    if len(custom_category) > 30:
        await message.answer("❌ Название категории не должно превышать 30 символов. Попробуйте снова:")
        return
    
    await state.update_data(category=custom_category)
    await message.answer("📝 Введите название командной задачи:")
    await state.set_state(TeamStates.waiting_for_task_name)


@router.message(TeamStates.waiting_for_task_name)
async def save_team_task(message: types.Message, state: FSMContext):
    """Сохранение командной задачи"""
    data = await state.get_data()
    team_id = data.get('team_id')
    category = data.get('category', 'Упражнение')
    
    session = SessionLocal()
    user = session.query(User).filter_by(telegram_id=message.from_user.id).first()
    team = session.query(Team).filter_by(id=team_id).first()
    
    # ✅ ИСПРАВЛЕНО: Не привязываем к личным предметам пользователя
    # Вместо этого создаём общий предмет для бригады или используем null
    # Вариант 1: Используем null (рекомендуется)
    subject_id = None
    
    # Вариант 2: Создаём общий предмет для бригады (если нужен)
    # subject = session.query(Subject).filter_by(name=f"Бригада: {team.name}", user_id=user.id).first()
    # if not subject:
    #     subject = Subject(name=f"Бригада: {team.name}", user_id=user.id)
    #     session.add(subject)
    #     session.flush()
    # subject_id = subject.id
    
    team_name = team.name if team else "Неизвестная бригада"
    username = user.username or f"id{user.telegram_id}"
    
    team_task = TeamTask(
        name=message.text,
        category=category,
        team_id=team_id,
        subject_id=subject_id,  # ← теперь может быть None
        created_by=user.id,
        status="not_done"
    )
    session.add(team_task)
    session.commit()
    session.close()
    
    cat_emoji = CATEGORY_EMOJI.get(category, "📌")
    
    # Отправляем подтверждение создателю с меню
    await message.answer(
        f"✅ Командная задача добавлена в бригаду *{team_name}*!\n\n"
        f"{cat_emoji} *{category}*\n"
        f"📝 {message.text}\n\n"
        f"Статус: {STATUS_EMOJI['not_done']} {STATUS_TEXT['not_done']}",
        parse_mode="Markdown",
        reply_markup=get_after_action_keyboard(team_id)
    )
    
    # Уведомляем участников бригады с меню
    await notify_team_members(
        team_id,
        f"📢 *{username}* добавил(а) новую командную задачу в бригаду *{team_name}*!\n\n"
        f"{cat_emoji} *{category}*\n"
        f"📝 {message.text}\n\n"
        f"Статус: {STATUS_EMOJI['not_done']} {STATUS_TEXT['not_done']}",
        exclude_user_id=message.from_user.id,
        send_menu=True,  # ← отправляем меню после уведомления
        team_id=team_id,
        team_name=team_name
    )
    
    await state.clear()


@router.callback_query(lambda c: c.data.startswith("team_task_edit_"))
async def show_team_task_status(callback: types.CallbackQuery):
    """Показать варианты статусов для командной задачи"""
    parts = callback.data.split("_")
    team_id = int(parts[3])
    task_id = int(parts[4])
    
    await callback.message.edit_text(
        "Выберите новый статус для командной задачи:",
        reply_markup=get_team_task_status_keyboard(task_id, team_id)
    )
    await callback.answer()


@router.callback_query(lambda c: c.data.startswith("team_status_"))
async def update_team_task_status(callback: types.CallbackQuery):
    """Обновление статуса командной задачи"""
    callback_data = callback.data
    parts = callback_data.split("_")
    
    print(f"DEBUG team: callback.data = {callback_data}")
    
    if len(parts) < 5:
        await callback.answer("Ошибка формата данных", show_alert=True)
        return
    
    try:
        task_id = int(parts[2])
        team_id = int(parts[3])
        status_key = parts[4]
    except (IndexError, ValueError) as e:
        await callback.answer(f"Ошибка разбора данных: {e}", show_alert=True)
        return
    
    print(f"DEBUG team: status_key = {status_key}")
    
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
    task = session.query(TeamTask).filter_by(id=task_id).first()
    user = session.query(User).filter_by(telegram_id=callback.from_user.id).first()
    team = session.query(Team).filter_by(id=team_id).first()
    
    if not task:
        await callback.answer("Задача не найдена", show_alert=True)
        session.close()
        return
    
    # ✅ Сохраняем все данные ДО закрытия сессии
    task_name = task.name
    task_category = task.category
    old_status = task.status
    old_status_emoji = STATUS_EMOJI.get(old_status, "❌")
    old_status_text = STATUS_TEXT.get(old_status, "Неизвестно")
    
    username = user.username if user.username else f"id{user.telegram_id}"
    team_name = team.name if team else "Неизвестная бригада"
    
    # Обновляем статус
    task.status = status
    session.commit()
    session.close()
    
    status_emoji = STATUS_EMOJI.get(status, "❌")
    status_text = STATUS_TEXT.get(status, "Неизвестно")
    
    # Ответ пользователю, который изменил статус
    await callback.message.edit_text(
        f"✅ Статус задачи '*{task_name}*' обновлен на: {status_emoji} {status_text}",
        parse_mode="Markdown",
        reply_markup=get_after_action_keyboard(team_id)
    )
    
    # Формируем уведомление для остальных участников
    notification_text = (
        f"🔄 *{username}* изменил(а) статус командной задачи в бригаде *{team_name}*!\n\n"
        f"📝 *{task_name}*\n"
        f"📋 Категория: {task_category}\n\n"
        f"Статус изменен с: {old_status_emoji} {old_status_text}\n\n"
        f"на: {status_emoji} {status_text}"
    )
    
    # Уведомляем участников бригады (кроме того, кто изменил) и отправляем меню
    await notify_team_members(
        team_id,
        notification_text,
        exclude_user_id=callback.from_user.id,
        send_menu=True
    )
    
    await callback.answer()


@router.callback_query(lambda c: c.data.startswith("team_delete_task_"))
async def delete_team_task(callback: types.CallbackQuery):
    """Удаление командной задачи"""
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
        await callback.answer("Задача не найдена", show_alert=True)
        session.close()
        return
    
    task_name = task.name
    username = user.username if user.username else f"id{user.telegram_id}"
    team = session.query(Team).filter_by(id=team_id).first()
    team_name = team.name if team else "Неизвестная бригада"
    
    # Удаляем задачу
    session.delete(task)
    session.commit()
    
    # Ответ пользователю, который удалил
    await callback.message.edit_text(
        f"🗑 Командная задача '*{task_name}*' удалена!",
        parse_mode="Markdown",
        reply_markup=get_after_action_keyboard(team_id)
    )
    
    # Формируем уведомление для остальных участников
    notification_text = (
        f"🗑 *{username}* удалил(а) командную задачу в бригаде *{team_name}*!\n\n"
        f"📝 *{task_name}*"
    )
    
    # Уведомляем участников бригады (кроме того, кто удалил) и отправляем меню
    await notify_team_members(
        team_id,
        notification_text,
        exclude_user_id=callback.from_user.id,
        send_menu=True
    )
    
    session.close()
    await callback.answer()


@router.callback_query(lambda c: c.data.startswith("team_members_"))
async def show_team_members(callback: types.CallbackQuery):
    """Показать список участников бригады"""
    team_id = int(callback.data.split("_")[2])
    session = SessionLocal()
    team = session.query(Team).filter_by(id=team_id).first()
    
    # ✅ Проверка: существует ли бригада
    if not team:
        await callback.message.edit_text(
            "❌ Бригада не найдена!",
            reply_markup=InlineKeyboardMarkup(inline_keyboard=[
                [InlineKeyboardButton(text="👥 Мои бригады", callback_data="my_teams")],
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
    
    from keyboards.inline import get_team_actions_keyboard
    await callback.message.edit_text(
        members_text,
        reply_markup=get_team_actions_keyboard(team_id, team.name)
    )
    await callback.answer()
    session.close()


@router.callback_query(lambda c: c.data.startswith("team_code_"))
async def show_team_code(callback: types.CallbackQuery):
    """Показать код приглашения в бригаду"""
    team_id = int(callback.data.split("_")[2])
    session = SessionLocal()
    team = session.query(Team).filter_by(id=team_id).first()
    
    # ✅ Проверка: существует ли бригада
    if not team:
        await callback.message.edit_text(
            "❌ Бригада не найдена!\n\n"
            "Возможно, она была удалена.",
            reply_markup=InlineKeyboardMarkup(inline_keyboard=[
                [InlineKeyboardButton(text="👥 Мои бригады", callback_data="my_teams")],
                [InlineKeyboardButton(text="🏠 Главное меню", callback_data="back_to_main")]
            ])
        )
        await callback.answer()
        session.close()
        return
    
    from keyboards.inline import get_team_actions_keyboard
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
    """Покинуть бригаду"""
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
    
    # Сохраняем имя бригады и список участников ДО удаления
    team_name = team.name
    team_members = list(team.members)  # копируем список участников
    current_member_count = len(team_members)
    username = user.username or f"id{user.telegram_id}"
    
    # Удаляем пользователя из бригады
    user.teams.remove(team)
    
    # Проверяем, сколько осталось участников ПОСЛЕ удаления
    remaining_members = len(team.members)
    
    # Уведомляем остальных участников (кроме уходящего)
    for member in team_members:
        if member.telegram_id != callback.from_user.id:
            try:
                # Отправляем уведомление
                await bot.send_message(
                    member.telegram_id,
                    f"👋 *{username}* покинул(а) бригаду *{team_name}*!\n\n"
                    f"👥 Теперь в бригаде {remaining_members} участников.",
                    parse_mode="Markdown"
                )
                
                # Если бригада не пуста, отправляем обновлённое меню
                if remaining_members > 0:
                    from keyboards.inline import get_team_actions_keyboard
                    await bot.send_message(
                        member.telegram_id,
                        f"👥 БРИГАДА: *{team_name}*\n\nВыберите действие:",
                        parse_mode="Markdown",
                        reply_markup=get_team_actions_keyboard(team_id, team_name)
                    )
            except Exception as e:
                print(f"Не удалось отправить сообщение {member.telegram_id}: {e}")
    
    # Если бригада опустела, удаляем её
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
        "👥 УПРАВЛЕНИЕ БРИГАДАМИ\n\n"
        "Выберите действие:",
        reply_markup=get_teams_menu_keyboard()
    )
    await callback.answer()