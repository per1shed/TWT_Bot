from aiogram import Router, types
from aiogram.fsm.context import FSMContext
from aiogram.fsm.state import State, StatesGroup
from aiogram.types import InlineKeyboardMarkup, InlineKeyboardButton
from models import SessionLocal, User, Team, Subject, TeamTask
from datetime import datetime
from keyboards.inline import get_team_task_status_keyboard, get_main_keyboard, get_teams_keyboard, get_teams_menu_keyboard
import secrets
import string
from bot import bot

router = Router()

class TeamStates(StatesGroup):
    waiting_for_team_name = State()
    waiting_for_invite_code = State()
    waiting_for_task_name = State()
    waiting_for_task_category = State()

def generate_invite_code():
    alphabet = string.ascii_uppercase + string.digits
    return ''.join(secrets.choice(alphabet) for _ in range(16))

STATUS_EMOJI = {
    "not_done": "❌",
    "done_not_submitted": "✅⏳",
    "need_redo": "🔄",
    "submitted": "🎉"
}

STATUS_TEXT = {
    "not_done": "❌ Не выполнена",
    "done_not_submitted": "✅⏳ Выполнена, но не сдана",
    "need_redo": "🔄 Нужно переделать",
    "submitted": "🎉 Сдана"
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

def get_category_keyboard():
    buttons = []
    for cat in PRESET_CATEGORIES:
        buttons.append([InlineKeyboardButton(text=cat, callback_data=f"cat_{cat}")])
    buttons.append([InlineKeyboardButton(text="🔙 Назад", callback_data="my_subjects")])
    return InlineKeyboardMarkup(inline_keyboard=buttons)

def get_team_actions_keyboard(team_id, team_name):
    return InlineKeyboardMarkup(inline_keyboard=[
        [InlineKeyboardButton(text="📋 Командные работы", callback_data=f"team_tasks_{team_id}")],
        [InlineKeyboardButton(text="👥 Участники", callback_data=f"team_members_{team_id}")],
        [InlineKeyboardButton(text="🔑 Код приглашения", callback_data=f"team_code_{team_id}")],
        [InlineKeyboardButton(text="➕ Добавить командную работу", callback_data=f"add_team_task_{team_id}")],
        [InlineKeyboardButton(text="📁 Файлы", callback_data=f"team_files_{team_id}_0")],  # ← ЭТА СТРОКА
        [InlineKeyboardButton(text="🚪 Покинуть бригаду", callback_data=f"leave_team_{team_id}")],
        [InlineKeyboardButton(text="🔙 Назад", callback_data="my_teams")]
    ])

def get_team_tasks_keyboard(tasks, team_id):
    buttons = []
    for task in tasks:
        status_emoji = STATUS_EMOJI.get(task.status, "❌")
        cat_emoji = CATEGORY_EMOJI.get(task.category, "📌")
        buttons.append([InlineKeyboardButton(text=f"{status_emoji} {cat_emoji} {task.name}", callback_data=f"team_task_edit_{team_id}_{task.id}")])
    buttons.append([InlineKeyboardButton(text="➕ Добавить работу", callback_data=f"add_team_task_{team_id}")])
    buttons.append([InlineKeyboardButton(text="🔙 Назад", callback_data=f"team_select_{team_id}")])
    return InlineKeyboardMarkup(inline_keyboard=buttons)

def get_after_action_keyboard(team_id):
    return InlineKeyboardMarkup(inline_keyboard=[
        [InlineKeyboardButton(text="📋 Командные работы", callback_data=f"team_tasks_{team_id}")],
        [InlineKeyboardButton(text="👥 Мои бригады", callback_data="my_teams")],
        [InlineKeyboardButton(text="🔙 В главное меню", callback_data="back_to_main")]
    ])

async def send_team_task_list(team_id, user_id, message_text):
    session = SessionLocal()
    team_tasks = session.query(TeamTask).filter_by(team_id=team_id).all()
    team = session.query(Team).filter_by(id=team_id).first()
    
    team_name = team.name if team else "Неизвестная бригада"
    
    if not team_tasks:
        text = f"📭 Нет командных работ в бригаде '{team_name}'"
    else:
        text = f"📚 Командные работы бригады '{team_name}':\n\n"
        for i, task in enumerate(team_tasks, 1):
            status_emoji = STATUS_EMOJI.get(task.status, "❌")
            cat_emoji = CATEGORY_EMOJI.get(task.category, "📌")
            text += f"{i}. {status_emoji} {cat_emoji} {task.name}\n"
    
    keyboard = get_team_tasks_keyboard(team_tasks, team_id)
    
    # Используем единого бота
    await bot.send_message(user_id, message_text, parse_mode="Markdown")
    await bot.send_message(user_id, text, reply_markup=keyboard)
    # НЕ закрываем сессию
    session.close()

async def notify_team_members(team_id, message_text, exclude_user_id=None):
    """Уведомление всех участников бригады, кроме exclude_user_id"""
    session = SessionLocal()
    team = session.query(Team).filter_by(id=team_id).first()
    if team:
        for member in team.members:
            # Пропускаем только указанного пользователя
            if exclude_user_id and member.telegram_id == exclude_user_id:
                continue
            try:
                await bot.send_message(member.telegram_id, message_text, parse_mode="Markdown")
            except Exception as e:
                print(f"Не удалось отправить сообщение пользователю {member.telegram_id}: {e}")
    session.close()

@router.callback_query(lambda c: c.data == "my_teams")
async def show_my_teams(callback: types.CallbackQuery, state: FSMContext):
    await state.clear()
    
    session = SessionLocal()
    user = session.query(User).filter_by(telegram_id=callback.from_user.id).first()
    
    if not user.teams:
        text = "👥 У вас пока нет бригад.\n\nВы можете:\n• Создать новую бригаду\n• Вступить в существующую по коду"
    else:
        text = "👥 Ваши бригады:\n\n"
        for team in user.teams:
            members_count = len(team.members)
            tasks_count = session.query(TeamTask).filter_by(team_id=team.id).count()
            text += f"• {team.name}\n   👥 {members_count} участников | 📚 {tasks_count} работ\n\n"
    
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
            f"👥 Бригада: *{team.name}*\n\nВыберите действие:",
            parse_mode="Markdown",
            reply_markup=get_team_actions_keyboard(team_id, team.name)
        )
    session.close()
    await callback.answer()

@router.callback_query(lambda c: c.data == "create_team")
async def create_team_start(callback: types.CallbackQuery, state: FSMContext):
    await callback.message.edit_text("📝 Введите название бригады:")
    await state.set_state(TeamStates.waiting_for_team_name)
    await callback.answer()

@router.message(TeamStates.waiting_for_team_name)
async def create_team_name(message: types.Message, state: FSMContext):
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
    await callback.message.edit_text(
        "🔑 Введите код приглашения для вступления в бригаду:\n\n"
        "Код должен быть скопирован полностью, включая все буквы и цифры."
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
    
    # Получаем имя пользователя для уведомлений
    username = user.username or f"id{user.telegram_id}"
    
    # Уведомление для ВСЕХ участников, КРОМЕ нового пользователя
    notification_text = f"👋 *{username}* присоединился(ась) к бригаде *{team.name}*!\n\n👥 Теперь в бригаде {len(team.members)} участников."
    
    
    
    for member in team.members:
        # Пропускаем нового пользователя - ему не нужно это уведомление
        if member.telegram_id == message.from_user.id:
            continue
        
        try:
            # Отправляем уведомление
            await bot.send_message(member.telegram_id, notification_text, parse_mode="Markdown")
            
            # Сразу после уведомления отправляем главное меню
            await bot.send_message(
                member.telegram_id,
                "📋 Главное меню:",
                reply_markup=get_main_keyboard(member.telegram_id)
            )
        except Exception as e:
            print(f"Не удалось отправить сообщение пользователю {member.telegram_id}: {e}")
    
    # Ответ новому пользователю (его главное меню)
    await message.answer(
        f"✅ Вы вступили в бригаду *{team.name}*!\n\n"
        f"👥 Теперь вы можете:\n"
        f"• Добавлять командные работы\n"
        f"• Отслеживать статус командных работ\n"
        f"• Видеть прогресс всей бригады\n\n"
        f"Что дальше?",
        parse_mode="Markdown",
        reply_markup=get_after_action_keyboard(team.id)
    )
    
    await state.clear()
    session.close()

@router.callback_query(lambda c: c.data.startswith("team_tasks_"))
async def show_team_tasks(callback: types.CallbackQuery):
    team_id = int(callback.data.split("_")[2])
    await send_team_task_list(team_id, callback.from_user.id, "📋 *Актуальный список командных работ:*")
    await callback.answer()

@router.callback_query(lambda c: c.data.startswith("add_team_task_"))
async def add_team_task_start(callback: types.CallbackQuery, state: FSMContext):
    team_id = int(callback.data.split("_")[3])
    await state.update_data(team_id=team_id)
    
    await callback.message.edit_text(
        "📋 Выберите тип работы:",
        reply_markup=get_category_keyboard()
    )
    await state.set_state(TeamStates.waiting_for_task_category)
    await callback.answer()

@router.callback_query(TeamStates.waiting_for_task_category, lambda c: c.data.startswith("cat_"))
async def select_team_task_category(callback: types.CallbackQuery, state: FSMContext):
    category = callback.data.split("cat_")[1]
    
    if category == "➕ Своя категория":
        await callback.message.edit_text("📝 Введите название своей категории:")
        await state.set_state(TeamStates.waiting_for_task_name)
        await callback.answer()
        return
    
    clean_category = category.replace("📝 ", "").replace("🔬 ", "").replace("📖 ", "").replace("📊 ", "").replace("✏️ ", "").replace("🎓 ", "").replace("📹 ", "")
    await state.update_data(category=clean_category)
    await callback.message.edit_text("📝 Введите название командной работы:")
    await state.set_state(TeamStates.waiting_for_task_name)
    await callback.answer()

@router.message(TeamStates.waiting_for_task_name)
async def save_team_task(message: types.Message, state: FSMContext):
    data = await state.get_data()
    team_id = data.get('team_id')
    category = data.get('category', 'Командная работа')
    
    session = SessionLocal()
    user = session.query(User).filter_by(telegram_id=message.from_user.id).first()
    team = session.query(Team).filter_by(id=team_id).first()
    
    subject = session.query(Subject).filter_by(user_id=user.id).first()
    subject_id = subject.id if subject else 1
    
    team_name = team.name if team else "Неизвестная бригада"
    username = user.username if user.username else f"id{user.telegram_id}"
    
    team_task = TeamTask(
        name=message.text,
        category=category,
        team_id=team_id,
        subject_id=subject_id,
        created_by=user.id,
        status="not_done"
    )
    session.add(team_task)
    session.commit()
    task_id = team_task.id
    session.close()
    
    cat_emoji = CATEGORY_EMOJI.get(category, "📌")
    
    # Отправляем подтверждение создателю
    await message.answer(
        f"✅ Командная работа добавлена в бригаду *{team_name}*!\n\n"
        f"{cat_emoji} *{category}*\n"
        f"📝 {message.text}\n\n"
        f"Статус: {STATUS_EMOJI['not_done']} Не выполнена\n\n"
        f"Что дальше?",
        parse_mode="Markdown",
        reply_markup=get_after_action_keyboard(team_id)
    )
    
    # Уведомляем всех участников бригады о новой работе
    await notify_team_members(
        team_id,
        f"📢 *{username}* добавил(а) новую командную работу в бригаду *{team_name}*!\n\n"
        f"{cat_emoji} *{category}*\n"
        f"📝 {message.text}\n\n"
        f"Статус: {STATUS_EMOJI['not_done']} Не выполнена\n\n"
        f"📋 Посмотреть все работы можно в разделе 'Командные работы'.",
        exclude_user_id=message.from_user.id
    )
    
    await state.clear()

@router.callback_query(lambda c: c.data.startswith("team_task_edit_"))
async def show_team_task_status(callback: types.CallbackQuery):
    parts = callback.data.split("_")
    team_id = int(parts[3])
    task_id = int(parts[4])
    
    await callback.message.edit_text(
        "Выберите новый статус для командной работы:",
        reply_markup=get_team_task_status_keyboard(task_id, team_id)
    )
    await callback.answer()

@router.callback_query(lambda c: c.data.startswith("team_status_"))
async def update_team_task_status(callback: types.CallbackQuery):
    parts = callback.data.split("_")
    if len(parts) >= 4:
        task_id = int(parts[2])
        team_id = int(parts[3])
        callback_key = parts[4]
    else:
        await callback.answer("Ошибка формата данных", show_alert=True)
        return
    
    STATUS_MAP = {
        "not_done": "not_done",
        "done_not_submitted": "done_not_submitted",
        "need_redo": "need_redo",
        "submitted": "submitted",
        "done": "done_not_submitted",
        "need": "need_redo",
    }
    
    status = STATUS_MAP.get(callback_key)
    
    if not status:
        await callback.answer(f"Неизвестный статус: {callback_key}", show_alert=True)
        return
    
    status_emoji = {"not_done": "❌", "done_not_submitted": "✅⏳", "need_redo": "🔄", "submitted": "🎉"}.get(status, "❌")
    status_text = {"not_done": "Не выполнена", "done_not_submitted": "Выполнена, но не сдана", "need_redo": "Нужно переделать", "submitted": "Сдана"}.get(status, "Неизвестно")
    
    session = SessionLocal()
    task = session.query(TeamTask).filter_by(id=task_id).first()
    user = session.query(User).filter_by(telegram_id=callback.from_user.id).first()
    
    if task:
        old_status_text = {"not_done": "Не выполнена", "done_not_submitted": "Выполнена, но не сдана", "need_redo": "Нужно переделать", "submitted": "Сдана"}.get(task.status, "Неизвестно")
        task.status = status
        session.commit()
        
        username = user.username if user.username else f"id{user.telegram_id}"
        team = session.query(Team).filter_by(id=team_id).first()
        
        # Отправляем подтверждение пользователю
        await callback.message.edit_text(
            f"✅ Статус работы '{task.name}' обновлен на: {status_emoji} {status_text}",
            reply_markup=get_after_action_keyboard(team_id)
        )
        
        # Уведомляем всех участников бригады об изменении статуса
        await notify_team_members(
            team_id,
            f"🔄 *{username}* изменил(а) статус командной работы в бригаде *{team.name}*!\n\n"
            f"📝 *{task.name}*\n"
            f"📋 Категория: {task.category}\n\n"
            f"Статус изменен с:\n"
            f"{old_status_text}\n\n"
            f"на:\n"
            f"{status_emoji} {status_text}",
            exclude_user_id=callback.from_user.id
        )
    
    session.close()
    await callback.answer()

@router.callback_query(lambda c: c.data.startswith("team_delete_task_"))
async def delete_team_task(callback: types.CallbackQuery):
    parts = callback.data.split("_")
    task_id = int(parts[3])
    team_id = int(parts[4])
    
    session = SessionLocal()
    task = session.query(TeamTask).filter_by(id=task_id).first()
    user = session.query(User).filter_by(telegram_id=callback.from_user.id).first()
    
    if task:
        task_name = task.name
        username = user.username if user.username else f"id{user.telegram_id}"
        team = session.query(Team).filter_by(id=team_id).first()
        
        session.delete(task)
        session.commit()
        
        await callback.message.edit_text(
            f"🗑 Командная работа '{task_name}' удалена!",
            reply_markup=get_after_action_keyboard(team_id)
        )
        
        # Уведомляем всех участников бригады об удалении работы
        await notify_team_members(
            team_id,
            f"🗑 *{username}* удалил(а) командную работу в бригаде *{team.name}*!\n\n"
            f"📝 *{task_name}*",
            exclude_user_id=callback.from_user.id
        )
    
    session.close()
    await callback.answer()

@router.callback_query(lambda c: c.data.startswith("team_members_"))
async def show_team_members(callback: types.CallbackQuery):
    team_id = int(callback.data.split("_")[2])
    session = SessionLocal()
    team = session.query(Team).filter_by(id=team_id).first()
    
    members_text = "👥 Участники бригады:\n\n"
    for i, member in enumerate(team.members, 1):
        name = member.username or f"id{member.telegram_id}"
        members_text += f"{i}. @{name}\n"
    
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
    
    await callback.message.edit_text(
        f"🔑 Код приглашения для бригады *{team.name}*:\n\n"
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
    
    if team in user.teams:
        username = user.username or f"id{user.telegram_id}"
        user.teams.remove(team)
        session.commit()
        
        # Уведомляем участников о выходе
        for member in team.members:
            if member.telegram_id != callback.from_user.id:
                try:
                    await bot.send_message(
                        member.telegram_id,
                        f"👋 *{username}* покинул(а) бригаду *{team.name}!*",
                        parse_mode="Markdown"
                    )
                    # ✅ Отправляем главное меню после уведомления
                    from keyboards.inline import get_main_keyboard
                    await bot.send_message(
                        member.telegram_id,
                        "📋 Главное меню:",
                        reply_markup=get_main_keyboard(member.telegram_id)
                    )
                except Exception as e:
                    print(f"Не удалось отправить сообщение {member.telegram_id}: {e}")
        
        if len(team.members) == 0:
            session.delete(team)
            session.commit()
            await callback.message.edit_text(
                f"✅ Вы покинули бригаду '{team.name}'.\n"
                "Бригада была удалена, так как стала пустой.\n\nЧто дальше?",
                reply_markup=get_teams_keyboard(user.teams)
            )
        else:
            await callback.message.edit_text(
                f"✅ Вы покинули бригаду '{team.name}'.\n\nЧто дальше?",
                reply_markup=get_teams_keyboard(user.teams)
            )
    
    session.close()
    await callback.answer()

@router.callback_query(lambda c: c.data == "teams_menu")
async def show_teams_menu(callback: types.CallbackQuery):
    await callback.message.edit_text(
        "👥 *Управление бригадами*\n\n"
        "Выберите действие:",
        parse_mode="Markdown",
        reply_markup=get_teams_menu_keyboard()
    )
    await callback.answer()
