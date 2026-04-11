# handlers/reminder.py
from datetime import datetime, timedelta
import asyncio
from aiogram.types import InlineKeyboardMarkup, InlineKeyboardButton
from models import SessionLocal, Task, Subject, User
from bot import bot

def get_reminder_keyboard(task_id: int):
    """Клавиатура для напоминания"""
    return InlineKeyboardMarkup(inline_keyboard=[
        [InlineKeyboardButton(text="✅ Выполнена", callback_data=f"reminder_done_{task_id}")],
        [InlineKeyboardButton(text="🎉 Сдана", callback_data=f"reminder_submit_{task_id}")],
        [InlineKeyboardButton(text="⏰ Отложить на 1 час", callback_data=f"reminder_snooze_{task_id}")],
        [InlineKeyboardButton(text="🔕 Не напоминать", callback_data=f"reminder_disable_{task_id}")]
    ])

async def check_reminders():
    """Фоновый процесс проверки напоминаний ТОЛЬКО для индивидуальных работ"""
    while True:
        try:
            now = datetime.now()
            session = SessionLocal()
            
            tasks = session.query(Task).filter(
                Task.deadline.isnot(None),
                Task.remind_minutes.isnot(None),
                Task.reminder_sent == False,
                Task.status != "submitted"
            ).all()
            
            for task in tasks:
                remind_time = task.deadline - timedelta(minutes=task.remind_minutes)
                if now >= remind_time:
                    task.reminder_sent = True
                    session.commit()
                    
                    subject = session.query(Subject).filter_by(id=task.subject_id).first()
                    
                    user = session.query(User).filter_by(id=task.user_id).first()
                    if not user:
                        continue
                    
                    await bot.send_message(
                        user.telegram_id,
                        f"⏰ *НАПОМИНАНИЕ!*\n\n"
                        f"📝 *{task.name}*\n"
                        f"📚 Предмет: {subject.name if subject else 'Неизвестно'}\n"
                        f"📋 Категория: {task.category}\n"
                        f"📅 Дедлайн: {task.deadline.strftime('%d.%m.%Y %H:%M')}\n\n"
                        f"⚠️ Осталось меньше {task.remind_minutes} минут до сдачи!\n\n"
                        f"Что хотите сделать?",
                        parse_mode="Markdown",
                        reply_markup=get_reminder_keyboard(task.id)
                    )
            
            session.close()
        except Exception as e:
            print(f"Ошибка в напоминаниях: {e}")
        
        await asyncio.sleep(60)

# Обработчики кнопок напоминаний
from aiogram import Router, types
reminder_router = Router()

@reminder_router.callback_query(lambda c: c.data.startswith("reminder_done_"))
async def reminder_done(callback: types.CallbackQuery):
    task_id = int(callback.data.split("_")[2])
    session = SessionLocal()
    task = session.query(Task).filter_by(id=task_id).first()
    if task:
        task.status = "done_not_submitted"
        session.commit()
        await callback.message.edit_text(
            f"✅ Задача *{task.name}* отмечена как выполненная!\n\n"
            f"Не забудьте сдать её преподавателю.",
            parse_mode="Markdown"
        )
    session.close()
    await callback.answer()

@reminder_router.callback_query(lambda c: c.data.startswith("reminder_submit_"))
async def reminder_submit(callback: types.CallbackQuery):
    task_id = int(callback.data.split("_")[2])
    session = SessionLocal()
    task = session.query(Task).filter_by(id=task_id).first()
    if task:
        task.status = "submitted"
        session.commit()
        await callback.message.edit_text(
            f"🎉 Поздравляю! Задача *{task.name}* отмечена как сданная!\n\n"
            f"Отличная работа!",
            parse_mode="Markdown"
        )
    session.close()
    await callback.answer()

@reminder_router.callback_query(lambda c: c.data.startswith("reminder_snooze_"))
async def reminder_snooze(callback: types.CallbackQuery):
    task_id = int(callback.data.split("_")[2])
    session = SessionLocal()
    task = session.query(Task).filter_by(id=task_id).first()
    if task:
        task.reminder_sent = False
        # Увеличиваем время напоминания на 60 минут
        if task.remind_minutes:
            task.remind_minutes += 60
        session.commit()
        await callback.message.edit_text(
            f"⏰ Напоминание о задаче *{task.name}* отложено на 1 час.\n\n"
            f"Я напомню вам позже!",
            parse_mode="Markdown"
        )
    session.close()
    await callback.answer()

@reminder_router.callback_query(lambda c: c.data.startswith("reminder_view_"))
async def reminder_view(callback: types.CallbackQuery):
    task_id = int(callback.data.split("_")[2])
    session = SessionLocal()
    task = session.query(Task).filter_by(id=task_id).first()
    subject = session.query(Subject).filter_by(id=task.subject_id).first() if task else None
    
    if task:
        status_emoji = {"not_done": "❌", "done_not_submitted": "✅⏳", "need_redo": "🔄", "submitted": "🎉"}.get(task.status, "❌")
        status_text = {"not_done": "Не выполнена", "done_not_submitted": "Выполнена, но не сдана", "need_redo": "Нужно переделать", "submitted": "Сдана"}.get(task.status, "Неизвестно")
        
        text = f"📄 *{task.name}*\n\n"
        text += f"📚 Предмет: {subject.name if subject else 'Неизвестно'}\n"
        text += f"📋 Категория: {task.category}\n"
        text += f"📅 Дедлайн: {task.deadline.strftime('%d.%m.%Y %H:%M') if task.deadline else 'Не установлен'}\n"
        text += f"📊 Статус: {status_emoji} {status_text}\n"
        
        await callback.message.edit_text(text, parse_mode="Markdown")
    session.close()
    await callback.answer()

@reminder_router.callback_query(lambda c: c.data.startswith("reminder_disable_"))
async def reminder_disable(callback: types.CallbackQuery):
    task_id = int(callback.data.split("_")[2])
    session = SessionLocal()
    task = session.query(Task).filter_by(id=task_id).first()
    if task:
        task.remind_minutes = None
        session.commit()
        await callback.message.edit_text(
            f"🔕 Напоминания для задачи *{task.name}* отключены.\n\n"
            f"Вы можете включить их снова при редактировании задачи.",
            parse_mode="Markdown"
        )
    session.close()
    await callback.answer()
