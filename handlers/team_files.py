import os
from aiogram import Router, types
from aiogram.fsm.context import FSMContext
from aiogram.fsm.state import State, StatesGroup
from aiogram.types import InlineKeyboardMarkup, InlineKeyboardButton
from datetime import datetime
from models import SessionLocal, File, Team, User
from config import ADMIN_IDS
from bot import bot

router = Router()

class TeamFileStates(StatesGroup):
    waiting_for_file = State()

def is_admin(user_id: int) -> bool:
    return user_id in ADMIN_IDS

def get_cancel_upload_keyboard():
    return InlineKeyboardMarkup(inline_keyboard=[
        [InlineKeyboardButton(text="❌ Отменить загрузку", callback_data="team_cancel_upload")]
    ])

def get_team_files_keyboard(team_id: int, page: int = 0, total_pages: int = 1, files=None):
    buttons = []
    if files:
        for file in files:
            # Обрезаем длинные имена
            display_name = file.file_name[:30] + "..." if len(file.file_name) > 30 else file.file_name
            buttons.append([InlineKeyboardButton(text=f"📄 {display_name}", callback_data=f"team_view_file_{file.id}_{team_id}")])
    if total_pages > 1:
        nav_buttons = []
        if page > 0:
            nav_buttons.append(InlineKeyboardButton(text="◀️", callback_data=f"team_files_page_{team_id}_{page-1}"))
        nav_buttons.append(InlineKeyboardButton(text=f"{page+1}/{total_pages}", callback_data="ignore"))
        if page < total_pages - 1:
            nav_buttons.append(InlineKeyboardButton(text="▶️", callback_data=f"team_files_page_{team_id}_{page+1}"))
        if nav_buttons:
            buttons.append(nav_buttons)
    buttons.append([InlineKeyboardButton(text="📎 Загрузить файл", callback_data=f"team_upload_file_{team_id}")])
    buttons.append([InlineKeyboardButton(text="◀️ Назад", callback_data=f"team_select_{team_id}")])
    return InlineKeyboardMarkup(inline_keyboard=buttons)

def get_file_view_keyboard(file_id: int, team_id: int):
    buttons = []
    buttons.append([InlineKeyboardButton(text="📥 Скачать файл", callback_data=f"team_download_file_{file_id}_{team_id}")])
    buttons.append([InlineKeyboardButton(text="🗑 Удалить файл", callback_data=f"team_delete_file_{team_id}_{file_id}")])
    buttons.append([InlineKeyboardButton(text="◀️ Назад к файлам", callback_data=f"team_files_{team_id}_0")])
    return InlineKeyboardMarkup(inline_keyboard=buttons)

@router.callback_query(lambda c: c.data.startswith("team_files_") and not c.data.startswith("team_files_page_"))
async def show_team_files(callback: types.CallbackQuery):
    parts = callback.data.split("_")
    team_id = int(parts[2])
    page = int(parts[3]) if len(parts) > 3 else 0
    
    session = SessionLocal()
    team = session.query(Team).filter_by(id=team_id).first()
    if not team:
        await callback.answer("Бригада не найдена!", show_alert=True)
        session.close()
        return
    
    per_page = 5
    files = session.query(File).filter_by(team_id=team_id).order_by(File.uploaded_at.desc()).offset(page * per_page).limit(per_page).all()
    total_files = session.query(File).filter_by(team_id=team_id).count()
    total_pages = (total_files + per_page - 1) // per_page if total_files > 0 else 1
    
    if not files:
        text = f"📁 Файлы бригады: {team.name}\n\n📭 Нет загруженных файлов.\n\nНажмите кнопку ниже, чтобы загрузить файл."
    else:
        text = f"📁 Файлы бригады: {team.name}\n\n"
        for i, file in enumerate(files, start=page * per_page + 1):
            uploader = session.query(User).filter_by(id=file.uploaded_by).first()
            uploader_name = f"@{uploader.username}" if uploader and uploader.username else f"ID:{file.uploaded_by}"
            file_size_kb = file.file_size / 1024 if file.file_size else 0
            size_str = f"{file_size_kb:.1f} KB" if file_size_kb < 1024 else f"{file_size_kb/1024:.1f} MB"
            text += f"{i}. 📄 {file.file_name}\n   👤 {uploader_name} | 📅 {file.uploaded_at.strftime('%d.%m.%Y %H:%M')} | 📦 {size_str}\n\n"
    
    session.close()
    await callback.message.edit_text(text, reply_markup=get_team_files_keyboard(team_id, page, total_pages, files if files else None))
    await callback.answer()

@router.callback_query(lambda c: c.data.startswith("team_view_file_"))
async def view_team_file(callback: types.CallbackQuery):
    parts = callback.data.split("_")
    file_id = int(parts[3])
    team_id = int(parts[4])
    
    session = SessionLocal()
    file = session.query(File).filter_by(id=file_id, team_id=team_id).first()
    session.close()
    
    if not file:
        await callback.answer("Файл не найден!", show_alert=True)
        return
    
    file_size_kb = file.file_size / 1024 if file.file_size else 0
    size_str = f"{file_size_kb:.1f} KB" if file_size_kb < 1024 else f"{file_size_kb/1024:.1f} MB"
    
    # Получаем информацию о загрузившем
    session = SessionLocal()
    uploader = session.query(User).filter_by(id=file.uploaded_by).first()
    uploader_name = f"@{uploader.username}" if uploader and uploader.username else f"ID:{uploader.telegram_id}"
    session.close()
    
    text = f"📄 *{file.file_name}*\n\n"
    text += f"👤 Загрузил: {uploader_name}\n"
    text += f"📦 Размер: {size_str}\n"
    text += f"📅 Загружен: {file.uploaded_at.strftime('%d.%m.%Y %H:%M')}\n"
    text += f"🆔 ID: {file.id}\n\n"
    text += f"Нажмите кнопку ниже, чтобы скачать файл."
    
    await callback.message.edit_text(text, parse_mode="Markdown", reply_markup=get_file_view_keyboard(file_id, team_id))
    await callback.answer()

@router.callback_query(lambda c: c.data.startswith("team_download_file_"))
async def download_team_file(callback: types.CallbackQuery):
    parts = callback.data.split("_")
    file_id = int(parts[3])
    team_id = int(parts[4])
    
    session = SessionLocal()
    file = session.query(File).filter_by(id=file_id, team_id=team_id).first()
    session.close()
    
    if not file:
        await callback.answer("Файл не найден!", show_alert=True)
        return
    
    try:
        await bot.send_document(callback.from_user.id, file.file_id, caption=f"📄 {file.file_name}")
        
        keyboard = InlineKeyboardMarkup(inline_keyboard=[
            [InlineKeyboardButton(text="📁 К списку файлов", callback_data=f"team_files_{team_id}_0")],
            [InlineKeyboardButton(text="🏠 Главное меню", callback_data="back_to_main")]
        ])
        await callback.message.answer(
            "✅ Файл успешно отправлен!\n\nЧто хотите сделать дальше?",
            reply_markup=keyboard
        )
        await callback.answer()
    except Exception as e:
        await callback.answer(f"❌ Ошибка: {e}", show_alert=True)

@router.callback_query(lambda c: c.data.startswith("team_delete_file_"))
async def delete_team_file(callback: types.CallbackQuery):
    parts = callback.data.split("_")
    team_id = int(parts[3])
    file_id = int(parts[4])
    
    session = SessionLocal()
    file = session.query(File).filter_by(id=file_id, team_id=team_id).first()
    if not file:
        await callback.answer("Файл не найден!", show_alert=True)
        session.close()
        return
    
    user = session.query(User).filter_by(telegram_id=callback.from_user.id).first()
    team = session.query(Team).filter_by(id=team_id).first()
    
    # Проверка прав: админ, автор файла или член бригады
    can_delete = False
    if is_admin(callback.from_user.id):
        can_delete = True
    elif file.uploaded_by == user.id:
        can_delete = True
    elif team and user in team.members:
        can_delete = True
    
    if not can_delete:
        await callback.answer("⛔ У вас нет прав на удаление этого файла!", show_alert=True)
        session.close()
        return
    
    file_name = file.file_name
    session.delete(file)
    session.commit()
    session.close()
    
    await callback.answer(f"✅ Файл '{file_name}' удален!")
    await show_team_files(callback)

@router.callback_query(lambda c: c.data.startswith("team_upload_file_"))
async def upload_file_to_team_start(callback: types.CallbackQuery, state: FSMContext):
    team_id = int(callback.data.split("_")[3])
    await state.update_data(team_id=team_id, source_type="team")
    
    session = SessionLocal()
    team = session.query(Team).filter_by(id=team_id).first()
    team_name = team.name if team else "бригаду"
    session.close()
    
    await callback.message.edit_text(
        f"📎 Загрузка файла в бригаду: *{team_name}*\n\n"
        f"Отправьте файл для загрузки.\n\n"
        f"Нажмите кнопку отмены, чтобы вернуться назад:",
        parse_mode="Markdown",
        reply_markup=get_cancel_upload_keyboard()
    )
    await state.set_state(TeamFileStates.waiting_for_file)
    await callback.answer()

@router.callback_query(lambda c: c.data == "team_cancel_upload")
async def cancel_team_upload(callback: types.CallbackQuery, state: FSMContext):
    data = await state.get_data()
    team_id = data.get("team_id")
    
    await state.clear()
    
    await callback.message.edit_text(
        "❌ Загрузка файла отменена!",
        reply_markup=InlineKeyboardMarkup(inline_keyboard=[
            [InlineKeyboardButton(text="◀️ Вернуться к файлам", callback_data=f"team_files_{team_id}_0")]
        ])
    )
    await callback.answer()

@router.message(TeamFileStates.waiting_for_file, lambda m: m.document)
async def save_team_file(message: types.Message, state: FSMContext):
    data = await state.get_data()
    team_id = data.get("team_id")
    document = message.document
    
    if not team_id:
        await message.answer("❌ Ошибка: бригада не найдена")
        await state.clear()
        return
    
    session = SessionLocal()
    user = session.query(User).filter_by(telegram_id=message.from_user.id).first()
    team = session.query(Team).filter_by(id=team_id).first()
    
    if not team:
        await message.answer("❌ Бригада не найдена!")
        session.close()
        await state.clear()
        return
    
    file = File(
        file_id=document.file_id,
        file_name=document.file_name,
        file_size=document.file_size,
        mime_type=document.mime_type,
        uploaded_by=user.id,
        team_id=team_id,
        uploaded_at=datetime.now()
    )
    
    session.add(file)
    session.commit()
    file_id = file.id
    team_name = team.name
    
    # Отправляем уведомление всем участникам бригады
    uploader_name = f"@{user.username}" if user.username else f"ID:{user.telegram_id}"
    await notify_team_about_file(team_id, document.file_name, uploader_name)
    
    session.close()
    
    file_size_kb = document.file_size / 1024 if document.file_size else 0
    size_str = f"{file_size_kb:.1f} KB" if file_size_kb < 1024 else f"{file_size_kb/1024:.1f} MB"
    
    await message.answer(
        f"✅ Файл успешно загружен в бригаду {team_name}!\n\n"
        f"📄 Имя: {document.file_name}\n"
        f"📦 Размер: {size_str}\n"
        f"🆔 ID: {file_id}\n\n"
        f"Найти его можно в списке файлов.",
        reply_markup=InlineKeyboardMarkup(inline_keyboard=[
            [InlineKeyboardButton(text="◀️ Вернуться к файлам", callback_data=f"team_files_{team_id}_0")]
        ])
    )
    await state.clear()

@router.message(TeamFileStates.waiting_for_file)
async def invalid_team_file(message: types.Message, state: FSMContext):
    await message.answer(
        "❌ Пожалуйста, отправьте файл (документ), а не текст или другой тип сообщения.\n\n"
        "Отправьте файл или нажмите кнопку отмены:",
        reply_markup=get_cancel_upload_keyboard()
    )

@router.callback_query(lambda c: c.data.startswith("team_files_page_"))
async def team_files_page(callback: types.CallbackQuery):
    parts = callback.data.split("_")
    team_id = int(parts[3])
    page = int(parts[4])
    await show_team_files(callback)

async def notify_team_about_file(team_id: int, file_name: str, uploader_name: str):
    """Отправляет уведомление в чат бригады о новом файле"""
    session = SessionLocal()
    team = session.query(Team).filter_by(id=team_id).first()
    session.close()
    
    if not team:
        return
    
    # Получаем список участников бригады
    session = SessionLocal()
    members = session.query(User).filter(User.teams.any(id=team_id)).all()
    session.close()
    
    text = f"📢 *Новый файл в бригаде {team.name}!*\n\n"
    text += f"📄 *{file_name}*\n"
    text += f"👤 Загрузил: {uploader_name}\n\n"
    text += f"Найти файл можно в разделе 📁 Файлы бригады."
    
    # Отправляем уведомление всем участникам
    for member in members:
        try:
            await bot.send_message(member.telegram_id, text, parse_mode="Markdown")
        except Exception:
            pass  # Игнорируем ошибки отправки отдельным пользователям
