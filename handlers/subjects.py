import logging

from aiogram import Router, types
from aiogram.fsm.context import FSMContext
from aiogram.fsm.state import State, StatesGroup
from aiogram.types import InlineKeyboardMarkup
from premium_emoji import btn, pack_html, random_main_menu_sticker_file_id
from sqlalchemy.exc import IntegrityError, OperationalError

from models import SessionLocal, User, Subject, Task
from bot import bot
from handlers.postgres_save import (
    is_pkey_integrity_error,
    run_with_pkey_sequence_retry,
)
from handlers.text_utils import get_message_name_input
from handlers.input_feedback import (
    subject_name_prompt,
    rename_subject_prompt,
    SAVE_ERROR_GENERIC,
    SUBJECT_DUPLICATE_NAME_ERROR,
    send_input_flow_failure,
)
from main_menu_tracking import (
    answer_with_active_ui,
    set_active_ui_message,
    track_edited_ui_message,
    EMPTY_INLINE_KEYBOARD,
)
from handlers.subject_ui import build_subject_tasks_view, build_subjects_hub
from html import escape as html_escape

router = Router()
logger = logging.getLogger(__name__)


class SubjectStates(StatesGroup):
    waiting_for_subject_name = State()
    waiting_for_rename = State()


def owned_subject(session, telegram_id: int, subject_id: int) -> Subject | None:
    user = session.query(User).filter_by(telegram_id=telegram_id).first()
    if not user:
        return None
    return session.query(Subject).filter_by(id=subject_id, user_id=user.id).first()


def _tasks_by_subject(session, subject_ids: list[int]) -> dict[int, list]:
    if not subject_ids:
        return {}
    tasks = session.query(Task).filter(Task.subject_id.in_(subject_ids)).all()
    by_id: dict[int, list] = {sid: [] for sid in subject_ids}
    for task in tasks:
        by_id.setdefault(task.subject_id, []).append(task)
    return by_id


def build_hub_for_user(
    telegram_id: int,
    display_name: str | None = None,
) -> tuple[str, InlineKeyboardMarkup] | None:
    """Текст + клавиатура хаба предметов. None — пользователь не найден."""
    session = SessionLocal()
    try:
        user = session.query(User).filter_by(telegram_id=telegram_id).first()
        if not user:
            return None
        subjects = session.query(Subject).filter_by(user_id=user.id).order_by(Subject.id).all()
        by_subj = _tasks_by_subject(session, [s.id for s in subjects])
        name = (display_name or "").strip() or None
        return build_subjects_hub(subjects, by_subj, display_name=name)
    finally:
        session.close()


def _live_display_name(from_user, telegram_id: int) -> str | None:
    """Только Telegram first_name; username не используем."""
    if not from_user or from_user.id != telegram_id:
        return None
    return (from_user.first_name or "").strip() or None


async def send_subjects_hub(
    message: types.Message,
    telegram_id: int,
    *,
    edit: bool = False,
) -> types.Message | None:
    """Показать хаб предметов (новое сообщение или edit)."""
    built = build_hub_for_user(
        telegram_id,
        display_name=_live_display_name(message.from_user, telegram_id),
    )
    if built is None:
        text = pack_html("❌ Профиль не найден. Нажмите /start.")
        if edit:
            await message.edit_text(text, parse_mode="HTML")
            return message
        return await answer_with_active_ui(message, text, parse_mode="HTML")

    text, keyboard = built
    if edit:
        await message.edit_text(text, parse_mode="HTML", reply_markup=keyboard)
        return message
    return await answer_with_active_ui(
        message, text, parse_mode="HTML", reply_markup=keyboard
    )


async def return_to_subjects_hub_from_callback(
    callback: types.CallbackQuery,
    *,
    display_name: str | None = None,
) -> None:
    """Случайный стикер + хаб предметов (возврат «назад» с inline-кнопки)."""
    uid = callback.from_user.id
    chat_id = callback.message.chat.id
    name = display_name
    if name is None:
        name = _live_display_name(callback.from_user, uid)

    try:
        await callback.message.delete()
    except Exception:
        try:
            await callback.message.edit_reply_markup(reply_markup=EMPTY_INLINE_KEYBOARD)
        except Exception:
            pass

    sticker = random_main_menu_sticker_file_id(uid)
    if sticker:
        try:
            await bot.send_sticker(chat_id, sticker)
        except Exception:
            logger.debug("main menu sticker failed", exc_info=True)

    built = build_hub_for_user(uid, display_name=name)
    if built is None:
        sent = await bot.send_message(
            chat_id,
            pack_html("❌ Профиль не найден. Нажмите /start."),
            parse_mode="HTML",
        )
        await set_active_ui_message(uid, chat_id, sent.message_id)
        return

    text, keyboard = built
    sent = await bot.send_message(
        chat_id, text, parse_mode="HTML", reply_markup=keyboard
    )
    await set_active_ui_message(uid, chat_id, sent.message_id)


@router.callback_query(lambda c: c.data == "my_subjects")
async def show_subjects(callback: types.CallbackQuery, state: FSMContext):
    """Возврат в хаб через «назад»: случайный стикер + новое меню."""
    await state.clear()
    await return_to_subjects_hub_from_callback(callback)
    await callback.answer()


async def render_subject_tasks_for_callback(callback: types.CallbackQuery, subject_id: int) -> bool:
    """Отрисовать экран работ предмета. False, если предмет не найден."""
    session = SessionLocal()
    subject = owned_subject(session, callback.from_user.id, subject_id)

    if not subject:
        await callback.message.edit_text(pack_html("❌ Предмет не найден!"))
        session.close()
        return False

    all_tasks = session.query(Task).filter_by(subject_id=subject_id).all()
    text, keyboard = build_subject_tasks_view(subject, all_tasks)
    await callback.message.edit_text(text, parse_mode="HTML", reply_markup=keyboard)
    session.close()
    await track_edited_ui_message(
        callback.from_user.id,
        callback.message.chat.id,
        callback.message.message_id,
    )
    return True


@router.callback_query(lambda c: c.data.startswith("subject_") and not c.data.startswith("subject_tasks_"))
async def show_subject_tasks(callback: types.CallbackQuery, state: FSMContext):
    await state.clear()
    subject_id = int(callback.data.split("_")[1])
    await render_subject_tasks_for_callback(callback, subject_id)
    await callback.answer()


@router.callback_query(lambda c: c.data == "cancel_add_subject")
async def cancel_add_subject(callback: types.CallbackQuery, state: FSMContext):
    await state.clear()
    await send_subjects_hub(callback.message, callback.from_user.id, edit=True)
    await track_edited_ui_message(
        callback.from_user.id,
        callback.message.chat.id,
        callback.message.message_id,
    )
    await callback.answer()


def _subject_name_cancel_kb():
    return InlineKeyboardMarkup(inline_keyboard=[
        [btn(text="❌ Отмена", callback_data="cancel_add_subject")],
    ])


def _subject_integrity_user_message(exc: IntegrityError) -> str | None:
    if is_pkey_integrity_error(exc):
        return None
    constraint = str(exc).lower()
    if "name" in constraint or "subjects" in constraint:
        return SUBJECT_DUPLICATE_NAME_ERROR
    return SAVE_ERROR_GENERIC


def _insert_subject(telegram_id: int, subject_name: str) -> None:
    session = SessionLocal()
    try:
        user = session.query(User).filter_by(telegram_id=telegram_id).first()
        if not user:
            raise LookupError("user_not_found")
        session.add(Subject(name=subject_name, user_id=user.id))
        session.commit()
    except Exception:
        session.rollback()
        raise
    finally:
        session.close()


@router.callback_query(lambda c: c.data == "add_subject")
async def add_subject_start(callback: types.CallbackQuery, state: FSMContext):
    await callback.message.edit_text(
        subject_name_prompt(),
        parse_mode="HTML",
        reply_markup=_subject_name_cancel_kb(),
    )
    await track_edited_ui_message(
        callback.from_user.id,
        callback.message.chat.id,
        callback.message.message_id,
    )
    await state.set_state(SubjectStates.waiting_for_subject_name)
    await callback.answer()


@router.message(SubjectStates.waiting_for_subject_name)
async def add_subject_name(message: types.Message, state: FSMContext):
    cancel_kb = _subject_name_cancel_kb()
    prompt = subject_name_prompt()
    try:
        subject_name = get_message_name_input(message)
        if not subject_name:
            await send_input_flow_failure(
                message, prompt, cancel_kb, parse_mode="HTML"
            )
            return

        try:
            run_with_pkey_sequence_retry(
                "subjects",
                lambda: _insert_subject(message.from_user.id, subject_name),
                log_label=f"добавление предмета «{subject_name}»",
            )
        except LookupError:
            await message.answer(pack_html("❌ Пользователь не найден. Нажмите /start."))
            return
        except IntegrityError as exc:
            user_note = _subject_integrity_user_message(exc) or SAVE_ERROR_GENERIC
            await send_input_flow_failure(
                message, prompt, cancel_kb, note=user_note, parse_mode="HTML"
            )
            return
        except OperationalError:
            logger.exception("Не удалось добавить предмет (БД недоступна)")
            await send_input_flow_failure(
                message,
                prompt,
                cancel_kb,
                note="❌ База данных временно недоступна. Попробуйте через минуту.",
                parse_mode="HTML",
            )
            return
        except Exception:
            logger.exception("Не удалось добавить предмет")
            await send_input_flow_failure(
                message, prompt, cancel_kb, note=SAVE_ERROR_GENERIC, parse_mode="HTML"
            )
            return
    except Exception:
        await send_input_flow_failure(
            message, prompt, cancel_kb, parse_mode="HTML"
        )
        return

    await send_subjects_hub(message, message.from_user.id)
    await state.clear()


@router.callback_query(lambda c: c.data.startswith("ask_del_subj_"))
async def ask_delete_subject(callback: types.CallbackQuery):
    subject_id = int(callback.data.removeprefix("ask_del_subj_"))
    session = SessionLocal()
    subject = owned_subject(session, callback.from_user.id, subject_id)
    if not subject:
        session.close()
        await callback.answer("Предмет не найден", show_alert=True)
        return
    name = subject.name
    session.close()
    await callback.message.edit_text(
        pack_html(
            f"⚠️ Удалить предмет «{html_escape(name)}» и все его работы?\n\n"
            f"Это действие нельзя отменить."
        ),
        parse_mode="HTML",
        reply_markup=InlineKeyboardMarkup(inline_keyboard=[
            [btn(text="✅ Да, удалить", callback_data=f"yes_del_subj_{subject_id}")],
            [btn(text="❌ Отмена", callback_data=f"subject_{subject_id}")],
        ]),
    )
    await track_edited_ui_message(
        callback.from_user.id,
        callback.message.chat.id,
        callback.message.message_id,
    )
    await callback.answer()


@router.callback_query(lambda c: c.data.startswith("yes_del_subj_"))
async def delete_subject(callback: types.CallbackQuery):
    subject_id = int(callback.data.removeprefix("yes_del_subj_"))
    session = SessionLocal()

    subject = owned_subject(session, callback.from_user.id, subject_id)
    if subject:
        session.delete(subject)
        session.commit()
    session.close()

    await send_subjects_hub(callback.message, callback.from_user.id, edit=True)
    await track_edited_ui_message(
        callback.from_user.id,
        callback.message.chat.id,
        callback.message.message_id,
    )
    await callback.answer("Предмет удалён")


@router.callback_query(lambda c: c.data.startswith("rename_subject_"))
async def rename_subject_start(callback: types.CallbackQuery, state: FSMContext):
    subject_id = int(callback.data.removeprefix("rename_subject_"))
    session = SessionLocal()
    subject = owned_subject(session, callback.from_user.id, subject_id)
    session.close()
    if not subject:
        await callback.answer("Предмет не найден", show_alert=True)
        return
    await state.update_data(rename_subject_id=subject_id)
    await callback.message.edit_text(
        rename_subject_prompt(),
        parse_mode="HTML",
        reply_markup=InlineKeyboardMarkup(inline_keyboard=[
            [btn(text="❌ Отмена", callback_data=f"subject_{subject_id}")],
        ]),
    )
    await track_edited_ui_message(
        callback.from_user.id,
        callback.message.chat.id,
        callback.message.message_id,
    )
    await state.set_state(SubjectStates.waiting_for_rename)
    await callback.answer()


@router.message(SubjectStates.waiting_for_rename)
async def rename_subject_save(message: types.Message, state: FSMContext):
    data = await state.get_data()
    subject_id = data.get("rename_subject_id")
    prompt = rename_subject_prompt()
    cancel_kb = InlineKeyboardMarkup(inline_keyboard=[
        [btn(text="❌ Отмена", callback_data=f"subject_{subject_id}")],
    ]) if subject_id else None
    try:
        new_name = get_message_name_input(message)
        if not new_name:
            await send_input_flow_failure(message, prompt, cancel_kb)
            return
        if not subject_id:
            await message.answer(
                pack_html("❌ Сессия устарела. Откройте предмет снова.")
            )
            await state.clear()
            return

        session = SessionLocal()
        try:
            user = session.query(User).filter_by(telegram_id=message.from_user.id).first()
            subject = session.query(Subject).filter_by(id=subject_id, user_id=user.id).first() if user else None
            if not subject:
                await message.answer(pack_html("❌ Предмет не найден."))
                await state.clear()
                return
            subject.name = new_name
            session.commit()
            tasks = session.query(Task).filter_by(subject_id=subject_id).all()
            text, keyboard = build_subject_tasks_view(subject, tasks)
        except IntegrityError:
            session.rollback()
            await send_input_flow_failure(
                message, prompt, cancel_kb, note=SUBJECT_DUPLICATE_NAME_ERROR
            )
            return
        except Exception:
            session.rollback()
            await send_input_flow_failure(
                message, prompt, cancel_kb, note=SAVE_ERROR_GENERIC
            )
            return
        finally:
            session.close()

        sent = await message.answer(text, parse_mode="HTML", reply_markup=keyboard)
        await set_active_ui_message(
            message.from_user.id,
            sent.chat.id,
            sent.message_id,
            old_mode="strip",
        )
        await state.clear()
    except Exception:
        await send_input_flow_failure(message, prompt, cancel_kb)
