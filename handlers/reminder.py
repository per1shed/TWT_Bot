# handlers/reminder.py
from datetime import datetime, timedelta
import asyncio
from models import SessionLocal, Task, Subject
from bot import bot

async def check_reminders():
    """Фоновый процесс проверки напоминаний ТОЛЬКО для индивидуальных работ"""
    while True:
        try:
            now = datetime.now()
            session = SessionLocal()
            
            # Проверяем только индивидуальные работы (у командных нет дедлайнов)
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
                    
                    await bot.send_message(
                        task.user_id,
                        f"⏰ *НАПОМИНАНИЕ!*\n\n"
                        f"📝 *{task.name}*\n"
                        f"📚 Предмет: {subject.name if subject else 'Неизвестно'}\n"
                        f"📋 Категория: {task.category}\n"
                        f"📅 Дедлайн: {task.deadline.strftime('%d.%m.%Y %H:%M')}\n\n"
                        f"⚠️ Осталось меньше {task.remind_minutes} минут до сдачи!\n\n"
                        f"Не забудьте выполнить и сдать работу!",
                        parse_mode="Markdown"
                    )
                    # НЕ закрываем сессию бота - она общая!
            
            session.close()
        except Exception as e:
            print(f"Ошибка в напоминаниях: {e}")
        
        await asyncio.sleep(60)  # Проверяем каждую минуту