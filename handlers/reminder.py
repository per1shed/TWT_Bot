from aiogram import Router, types
from aiogram.fsm.context import FSMContext
from aiogram.fsm.state import State, StatesGroup
from datetime import datetime, timedelta
from models import SessionLocal, Task, TeamTask, User, Team, Subject
import asyncio

router = Router()

async def check_reminders():
    """Фоновый процесс проверки напоминаний"""
    while True:
        try:
            now = datetime.now()
            session = SessionLocal()
            
            # Проверяем индивидуальные работы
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
                    from aiogram import Bot
                    from config import BOT_TOKEN
                    bot = Bot(token=BOT_TOKEN)
                    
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
                    await bot.session.close()
            
            # Проверяем командные работы
            team_tasks = session.query(TeamTask).filter(
                TeamTask.deadline.isnot(None),
                TeamTask.remind_minutes.isnot(None),
                TeamTask.reminder_sent == False,
                TeamTask.status != "submitted"
            ).all()
            
            for task in team_tasks:
                remind_time = task.deadline - timedelta(minutes=task.remind_minutes)
                if now >= remind_time:
                    task.reminder_sent = True
                    session.commit()
                    
                    team = session.query(Team).filter_by(id=task.team_id).first()
                    subject = session.query(Subject).filter_by(id=task.subject_id).first()
                    from aiogram import Bot
                    from config import BOT_TOKEN
                    bot = Bot(token=BOT_TOKEN)
                    
                    for member in team.members:
                        await bot.send_message(
                            member.telegram_id,
                            f"⏰ *НАПОМИНАНИЕ ДЛЯ БРИГАДЫ!*\n\n"
                            f"👥 Бригада: *{team.name}*\n"
                            f"📝 *{task.name}*\n"
                            f"📚 Предмет: {subject.name if subject else 'Неизвестно'}\n"
                            f"📋 Категория: {task.category}\n"
                            f"📅 Дедлайн: {task.deadline.strftime('%d.%m.%Y %H:%M')}\n\n"
                            f"⚠️ Осталось меньше {task.remind_minutes} минут до сдачи!\n\n"
                            f"Не забудьте выполнить и сдать работу!",
                            parse_mode="Markdown"
                        )
                    await bot.session.close()
            
            session.close()
        except Exception as e:
            print(f"Ошибка в напоминаниях: {e}")
        
        await asyncio.sleep(60)
