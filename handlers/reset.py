from aiogram import Router, types
from aiogram.fsm.context import FSMContext
from aiogram.fsm.state import State, StatesGroup
from aiogram.types import InlineKeyboardMarkup, InlineKeyboardButton
from models import SessionLocal, User, Subject, Task, Team, TeamTask

router = Router()


class ResetStates(StatesGroup):
    waiting_confirmation = State()


def get_reset_keyboard():
    return InlineKeyboardMarkup(
        inline_keyboard=[
            [
                InlineKeyboardButton(
                    text="⚠️ ДА, СБРОСИТЬ ВСЕ ДАННЫЕ", callback_data="reset_confirm"
                )
            ],
            [InlineKeyboardButton(text="❌ НЕТ, ОТМЕНА", callback_data="back_to_main")],
        ]
    )


@router.callback_query(lambda c: c.data == "reset_data")
async def reset_data_start(callback: types.CallbackQuery, state: FSMContext):
    await callback.message.edit_text(
        "⚠️ *ВНИМАНИЕ!*\n\n"
        "Вы собираетесь сбросить ВСЕ ваши данные:\n"
        "• Все предметы\n"
        "• Все работы (индивидуальные и командные)\n"
        "• Все бригады, в которых вы состоите\n\n"
        "Это действие НЕЛЬЗЯ отменить!\n\n"
        "Вы уверены?",
        parse_mode="Markdown",
        reply_markup=get_reset_keyboard(),
    )
    await callback.answer()


@router.callback_query(lambda c: c.data == "reset_confirm")
async def reset_data_confirm(callback: types.CallbackQuery, state: FSMContext):
    session = SessionLocal()
    user = session.query(User).filter_by(telegram_id=callback.from_user.id).first()

    if user:
        # Удаляем все бригады пользователя
        for team in user.teams[:]:  # Используем срез для копии списка
            if len(team.members) == 1:
                session.delete(team)
            else:
                user.teams.remove(team)

        # Удаляем все предметы и связанные работы (каскадно)
        subjects = session.query(Subject).filter_by(user_id=user.id).all()
        for subject in subjects:
            session.delete(subject)

        session.commit()

        await callback.message.edit_text(
            "✅ *Все ваши данные успешно сброшены!*\n\n"
            "Вы можете начать использовать бота заново.\n\n"
            "Отправьте /start для перезапуска.",
            parse_mode="Markdown",
        )

    session.close()
    await state.clear()
    await callback.answer()
