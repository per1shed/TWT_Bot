from aiogram import Router, types
from aiogram.filters import Command, BaseFilter
from aiogram.fsm.context import FSMContext
from aiogram.fsm.state import State, StatesGroup
from aiogram.types import InlineKeyboardMarkup, InlineKeyboardButton
from models import SessionLocal, User, Subject, Task, Team, TeamTask, File
from bot import bot
from keyboards.inline import get_settings_keyboard, get_main_keyboard
from handlers.input_feedback import WRONG_INPUT_USE_INLINE_BUTTONS
from main_menu_tracking import clear_main_menu_message_id

router = Router()

class ResetStates(StatesGroup):
    waiting_confirmation = State()


class NotSlashCommandText(BaseFilter):
    """Сообщения без текстовой команды /... — чтобы /cancel и др. обрабатывались отдельно."""

    async def __call__(self, message: types.Message) -> bool:
        if message.text is None:
            return True
        return not message.text.startswith("/")


def get_reset_confirmation_keyboard():
    """Клавиатура подтверждения сброса данных (с inline-отменой)"""
    return InlineKeyboardMarkup(inline_keyboard=[
        [InlineKeyboardButton(text="✅ ДА, СБРОСИТЬ ВСЁ", callback_data="reset_confirm")],
        [InlineKeyboardButton(text="❌ ОТМЕНА", callback_data="reset_cancel")]
    ])


@router.callback_query(lambda c: c.data == "settings_menu")
async def settings_menu(callback: types.CallbackQuery):
    """Показать меню настроек"""
    clear_main_menu_message_id(callback.from_user.id)
    await callback.message.edit_text(
        "⚙️ НАСТРОЙКИ\n\n"
        "Здесь вы можете настроить бота под себя.\n\n"
        "⚠️ ВНИМАНИЕ: сброс данных удалит ВСЮ вашу информацию без возможности восстановления!",
        reply_markup=get_settings_keyboard()
    )
    await callback.answer()


@router.callback_query(lambda c: c.data == "reset_data")
async def reset_data_start(callback: types.CallbackQuery, state: FSMContext):
    """Начать процесс сброса данных (защита от случайного нажатия)"""
    await callback.message.edit_text(
        "⚠️ *ПОДТВЕРЖДЕНИЕ СБРОСА ДАННЫХ*\n\n"
        "Вы собираетесь НАВСЕГДА удалить:\n"
        "• 📚 Все предметы и их работы\n"
        "• 👥 Все бригады, в которых вы состоите\n"
        "• 📁 Все загруженные файлы\n\n"
        "Это действие НЕЛЬЗЯ отменить!\n\n"
        "Вы уверены?",
        parse_mode="Markdown",
        reply_markup=get_reset_confirmation_keyboard()
    )
    await state.set_state(ResetStates.waiting_confirmation)
    await callback.answer()


@router.message(ResetStates.waiting_confirmation, NotSlashCommandText())
async def reset_confirmation_wrong_input(message: types.Message, state: FSMContext):
    """Ввод текста вместо кнопок подтверждения сброса — повтор того же экрана."""
    await message.answer(WRONG_INPUT_USE_INLINE_BUTTONS)
    await message.answer(
        "⚠️ *ПОДТВЕРЖДЕНИЕ СБРОСА ДАННЫХ*\n\n"
        "Вы собираетесь НАВСЕГДА удалить:\n"
        "• 📚 Все предметы и их работы\n"
        "• 👥 Все бригады, в которых вы состоите\n"
        "• 📁 Все загруженные файлы\n\n"
        "Это действие НЕЛЬЗЯ отменить!\n\n"
        "Вы уверены?",
        parse_mode="Markdown",
        reply_markup=get_reset_confirmation_keyboard(),
    )


@router.callback_query(lambda c: c.data == "reset_confirm")
async def reset_data_confirm(callback: types.CallbackQuery, state: FSMContext):
    """Подтверждение сброса — УДАЛЕНИЕ ВСЕХ ДАННЫХ ПОЛЬЗОВАТЕЛЯ"""
    
    # Отправляем сообщение о начале процесса
    await callback.message.edit_text(
        "🔄 Идёт удаление ваших данных...\n\nПожалуйста, подождите."
    )
    
    session = SessionLocal()
    user = session.query(User).filter_by(telegram_id=callback.from_user.id).first()
    
    if not user:
        await callback.message.edit_text(
            "❌ Пользователь не найден!",
            reply_markup=get_main_keyboard(callback.from_user.id)
        )
        session.close()
        await state.clear()
        return
    
    deleted_count = {
        "subjects": 0,
        "tasks": 0,
        "team_tasks": 0,
        "teams": 0,
        "files": 0
    }
    
    # 1. Получаем все бригады пользователя (до удаления)
    user_teams = user.teams.copy()
    
    # 2. Удаляем все предметы пользователя (каскадно удалятся и работы, и файлы предметов)
    subjects = session.query(Subject).filter_by(user_id=user.id).all()
    deleted_count["subjects"] = len(subjects)
    for subject in subjects:
        # Подсчитываем работы в предмете
        tasks_count = session.query(Task).filter_by(subject_id=subject.id).count()
        deleted_count["tasks"] += tasks_count
        session.delete(subject)
    
    # 3. Удаляем файлы пользователя (которые могли остаться)
    files = session.query(File).filter_by(uploaded_by=user.id).all()
    deleted_count["files"] = len(files)
    for file in files:
        session.delete(file)
    
    # 4. Обрабатываем бригады
    for team in user_teams:
        team_name = team.name
        username = user.username or f"id{user.telegram_id}"
        
        # Уведомляем участников бригады о выходе
        for member in team.members:
            if member.id != user.id:
                try:
                    await bot.send_message(
                        member.telegram_id,
                        f"👋 *{username}* покинул(а) бригаду *{team_name}*",
                        parse_mode="Markdown"
                    )
                except Exception:
                    pass
        
        # Удаляем пользователя из бригады
        user.teams.remove(team)
        
        # Если бригада опустела, удаляем её
        if len(team.members) == 0:
            # Подсчитываем командные работы перед удалением
            team_tasks_count = session.query(TeamTask).filter_by(team_id=team.id).count()
            deleted_count["team_tasks"] += team_tasks_count
            session.delete(team)
            deleted_count["teams"] += 1
        else:
            deleted_count["teams"] += 1
    
    session.commit()
    session.close()
    
    # Формируем сообщение о результате
    result_text = (
        f"✅ *ВСЕ ВАШИ ДАННЫЕ УДАЛЕНЫ!*\n\n"
        f"📊 Статистика удаления:\n"
        f"• 📚 Предметов: {deleted_count['subjects']}\n"
        f"• 📝 Работ: {deleted_count['tasks']}\n"
        f"• 👥 Командных работ: {deleted_count['team_tasks']}\n"
        f"• 🏢 Бригад: {deleted_count['teams']}\n"
        f"• 📁 Файлов: {deleted_count['files']}\n\n"
        f"Вы можете начать использовать бота заново.\n\n"
        f"Отправьте /start для перезапуска."
    )
    
    await callback.message.edit_text(
        result_text,
        parse_mode="Markdown",
        reply_markup=InlineKeyboardMarkup(inline_keyboard=[
            [InlineKeyboardButton(text="🏠 Главное меню", callback_data="back_to_main")]
        ])
    )
    
    await state.clear()
    await callback.answer()


@router.callback_query(lambda c: c.data == "reset_cancel")
async def reset_data_cancel(callback: types.CallbackQuery, state: FSMContext):
    """Отмена сброса данных через inline-кнопку"""
    await state.clear()
    await callback.message.edit_text(
        "❌ Сброс данных отменён.",
        reply_markup=get_settings_keyboard()
    )
    await callback.answer()


# Команда /reset для быстрого доступа
@router.message(Command("reset"))
async def reset_command(message: types.Message, state: FSMContext):
    """Быстрый сброс данных через команду"""
    # Создаём имитацию callback для переиспользования логики
    class FakeCallback:
        def __init__(self, message, from_user):
            self.message = message
            self.from_user = from_user
        
        async def answer(self):
            pass
    
    fake_callback = FakeCallback(message, message.from_user)
    await reset_data_start(fake_callback, state)


# Обработчик отмены для FSM (если пользователь в состоянии подтверждения)
@router.message(Command("cancel"))
async def cancel_reset(message: types.Message, state: FSMContext):
    """Отмена операции сброса через команду /cancel"""
    current_state = await state.get_state()
    if current_state == ResetStates.waiting_confirmation.state:
        await state.clear()
        await message.answer(
            "❌ Сброс данных отменён.",
            reply_markup=get_main_keyboard(message.from_user.id)
        )
    else:
        await message.answer(
            "Нет активной операции для отмены.",
            reply_markup=get_main_keyboard(message.from_user.id)
        )