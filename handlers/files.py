import os
from aiogram import Router, types
from aiogram.exceptions import TelegramBadRequest
from aiogram.fsm.context import FSMContext
from aiogram.fsm.state import State, StatesGroup
from aiogram.types import InlineKeyboardMarkup, InlineKeyboardButton
from datetime import datetime
from models import SessionLocal, File, Subject, Team, User
from config import ADMIN_IDS
from bot import bot

router = Router()

class FileStates(StatesGroup):
    waiting_for_file = State()

def is_admin(user_id: int) -> bool:
    return user_id in ADMIN_IDS

def get_cancel_upload_keyboard():
    return InlineKeyboardMarkup(inline_keyboard=[
        [InlineKeyboardButton(text="❌ Отменить загрузку", callback_data="cancel_upload")]
    ])

def get_subject_files_keyboard(subject_id: int, page: int = 0, total_pages: int = 1, files=None):
    buttons = []
    if files:
        for file in files:
            buttons.append([InlineKeyboardButton(text=f"📄 {file.file_name[:35]}", callback_data=f"view_file_{file.id}_subject_{subject_id}")])
    if total_pages > 1:
        nav_buttons = []
        if page > 0:
            nav_buttons.append(InlineKeyboardButton(text="◀️", callback_data=f"subject_files_page_{subject_id}_{page-1}"))
        nav_buttons.append(InlineKeyboardButton(text=f"{page+1}/{total_pages}", callback_data="ignore"))
        if page < total_pages - 1:
            nav_buttons.append(InlineKeyboardButton(text="▶️", callback_data=f"subject_files_page_{subject_id}_{page+1}"))
        if nav_buttons:
            buttons.append(nav_buttons)
    buttons.append([InlineKeyboardButton(text="📎 Загрузить файл", callback_data=f"upload_file_subject_{subject_id}")])
    buttons.append([InlineKeyboardButton(text="◀️ Назад", callback_data=f"subject_{subject_id}")])
    return InlineKeyboardMarkup(inline_keyboard=buttons)

def get_team_files_keyboard(team_id: int, page: int = 0, total_pages: int = 1, files=None):
    buttons = []
    if files:
        for file in files:
            buttons.append([InlineKeyboardButton(text=f"📄 {file.file_name[:35]}", callback_data=f"view_file_{file.id}_team_{team_id}")])
    if total_pages > 1:
        nav_buttons = []
        if page > 0:
            nav_buttons.append(InlineKeyboardButton(text="◀️", callback_data=f"team_files_page_{team_id}_{page-1}"))
        nav_buttons.append(InlineKeyboardButton(text=f"{page+1}/{total_pages}", callback_data="ignore"))
        if page < total_pages - 1:
            nav_buttons.append(InlineKeyboardButton(text="▶️", callback_data=f"team_files_page_{team_id}_{page+1}"))
        if nav_buttons:
            buttons.append(nav_buttons)
    buttons.append([InlineKeyboardButton(text="📎 Загрузить файл", callback_data=f"upload_file_team_{team_id}")])
    buttons.append([InlineKeyboardButton(text="◀️ Назад", callback_data=f"team_select_{team_id}")])
    return InlineKeyboardMarkup(inline_keyboard=buttons)

def get_file_view_keyboard(file_id: int, source_type: str, source_id: int):
    buttons = []
    buttons.append([InlineKeyboardButton(text="📥 Скачать файл", callback_data=f"download_file_{file_id}_{source_type}_{source_id}")])
    buttons.append([InlineKeyboardButton(text="🗑 Удалить файл", callback_data=f"delete_file_{source_type}_{source_id}_{file_id}")])
    if source_type == "subject":
        buttons.append([InlineKeyboardButton(text="◀️ Назад к файлам", callback_data=f"subject_files_{source_id}_0")])
    else:
        buttons.append([InlineKeyboardButton(text="◀️ Назад к файлам", callback_data=f"team_files_{source_id}_0")])
    return InlineKeyboardMarkup(inline_keyboard=buttons)

@router.callback_query(lambda c: c.data.startswith("subject_files_"))
async def show_subject_files(callback: types.CallbackQuery):
    parts = callback.data.split("_")
    try:
        subject_id = int(parts[2])
        page = int(parts[3]) if len(parts) > 3 else 0
    except (IndexError, ValueError):
        await callback.answer("Некорректные данные запроса", show_alert=True)
        return
    
    session = SessionLocal()
    subject = session.query(Subject).filter_by(id=subject_id).first()
    if not subject:
        await callback.answer("Предмет не найден!", show_alert=True)
        session.close()
        return
    
    per_page = 5
    files = session.query(File).filter_by(subject_id=subject_id).order_by(File.uploaded_at.desc()).offset(page * per_page).limit(per_page).all()
    total_files = session.query(File).filter_by(subject_id=subject_id).count()
    total_pages = (total_files + per_page - 1) // per_page if total_files > 0 else 1
    
    if not files:
        text = f"📁 Файлы предмета: {subject.name}\n\n📭 Нет загруженных файлов.\n\nНажмите кнопку ниже, чтобы загрузить файл."
    else:
        text = f"📁 Файлы предмета: {subject.name}\n\n"
        for i, file in enumerate(files, start=page * per_page + 1):
            uploader = session.query(User).filter_by(id=file.uploaded_by).first()
            uploader_name = f"@{uploader.username}" if uploader and uploader.username else f"ID:{file.uploaded_by}"
            file_size_kb = file.file_size / 1024 if file.file_size else 0
            size_str = f"{file_size_kb:.1f} KB" if file_size_kb < 1024 else f"{file_size_kb/1024:.1f} MB"
            text += f"{i}. 📄 {file.file_name}\n   👤 {uploader_name} | 📅 {file.uploaded_at.strftime('%d.%m.%Y')} | 📦 {size_str}\n\n"
    
    session.close()
    kb = get_subject_files_keyboard(subject_id, page, total_pages, files if files else None)
    try:
        await callback.message.edit_text(text, reply_markup=kb)
    except TelegramBadRequest:
        await callback.message.answer(text, reply_markup=kb)
    await callback.answer()

@router.callback_query(lambda c: c.data.startswith("team_files_"))
async def show_team_files(callback: types.CallbackQuery):
    parts = callback.data.split("_")
    try:
        team_id = int(parts[2])
        page = int(parts[3]) if len(parts) > 3 else 0
    except (IndexError, ValueError):
        await callback.answer("Некорректные данные запроса", show_alert=True)
        return
    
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
            text += f"{i}. 📄 {file.file_name}\n   👤 {uploader_name} | 📅 {file.uploaded_at.strftime('%d.%m.%Y')} | 📦 {size_str}\n\n"
    
    session.close()
    kb = get_team_files_keyboard(team_id, page, total_pages, files if files else None)
    try:
        await callback.message.edit_text(text, reply_markup=kb)
    except TelegramBadRequest:
        await callback.message.answer(text, reply_markup=kb)
    await callback.answer()

@router.callback_query(lambda c: c.data.startswith("view_file_"))
async def view_file(callback: types.CallbackQuery):
    parts = callback.data.split("_")
    file_id = int(parts[2])
    source_type = parts[3]
    source_id = int(parts[4])
    
    session = SessionLocal()
    file = session.query(File).filter_by(id=file_id).first()
    session.close()
    
    if not file:
        await callback.answer("Файл не найден!", show_alert=True)
        return
    
    file_size_kb = file.file_size / 1024 if file.file_size else 0
    size_str = f"{file_size_kb:.1f} KB" if file_size_kb < 1024 else f"{file_size_kb/1024:.1f} MB"
    
    text = f"📄 *{file.file_name}*\n\n📦 Размер: {size_str}\n📅 Загружен: {file.uploaded_at.strftime('%d.%m.%Y %H:%M')}\n🆔 ID: {file.id}\n\nНажмите кнопку ниже, чтобы скачать файл."
    
    await callback.message.edit_text(text, parse_mode="Markdown", reply_markup=get_file_view_keyboard(file_id, source_type, source_id))
    await callback.answer()

@router.callback_query(lambda c: c.data.startswith("download_file_"))
async def download_file(callback: types.CallbackQuery):
    parts = callback.data.split("_")
    file_id = int(parts[2])
    source_type = parts[3]
    source_id = int(parts[4])
    
    session = SessionLocal()
    file = session.query(File).filter_by(id=file_id).first()
    session.close()
    
    if not file:
        await callback.answer("Файл не найден!", show_alert=True)
        return
    
    try:
        await bot.send_document(callback.from_user.id, file.file_id, caption=f"📄 {file.file_name}")
        
        keyboard = InlineKeyboardMarkup(inline_keyboard=[
            [InlineKeyboardButton(text="📁 К списку файлов", callback_data=f"{source_type}_files_{source_id}_0")],
            [InlineKeyboardButton(text="🏠 Главное меню", callback_data="back_to_main")]
        ])
        await callback.message.answer(
            "✅ Файл успешно отправлен!\n\nЧто хотите сделать дальше?",
            reply_markup=keyboard
        )
        await callback.answer()
    except Exception as e:
        await callback.answer(f"❌ Ошибка: {e}", show_alert=True)

@router.callback_query(lambda c: c.data.startswith("delete_file_subject_"))
async def delete_subject_file(callback: types.CallbackQuery):
    parts = callback.data.split("_")
    subject_id = int(parts[3])
    file_id = int(parts[4])
    session = SessionLocal()
    file = session.query(File).filter_by(id=file_id, subject_id=subject_id).first()
    if not file:
        await callback.answer("Файл не найден!", show_alert=True)
        session.close()
        return
    user = session.query(User).filter_by(telegram_id=callback.from_user.id).first()
    if not is_admin(callback.from_user.id) and file.uploaded_by != user.id:
        await callback.answer("⛔ У вас нет прав на удаление этого файла!", show_alert=True)
        session.close()
        return
    file_name = file.file_name
    session.delete(file)
    session.commit()
    session.close()
    await callback.answer(f"✅ Файл '{file_name}' удален!")
    await callback.message.edit_text(
        "✅ Файл удален",
        reply_markup=InlineKeyboardMarkup(inline_keyboard=[
            [InlineKeyboardButton(text="◀️ Вернуться к файлам", callback_data=f"subject_files_{subject_id}_0")]
        ])
    )

@router.callback_query(lambda c: c.data.startswith("delete_file_team_"))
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
    if not is_admin(callback.from_user.id) and file.uploaded_by != user.id:
        team = session.query(Team).filter_by(id=team_id).first()
        if not team or user not in team.members:
            await callback.answer("⛔ У вас нет прав на удаление этого файла!", show_alert=True)
            session.close()
            return
    file_name = file.file_name
    session.delete(file)
    session.commit()
    session.close()
    await callback.answer(f"✅ Файл '{file_name}' удален!")
    await callback.message.edit_text(
        "✅ Файл удален",
        reply_markup=InlineKeyboardMarkup(inline_keyboard=[
            [InlineKeyboardButton(text="◀️ Вернуться к файлам", callback_data=f"team_files_{team_id}_0")]
        ])
    )

@router.callback_query(lambda c: c.data.startswith("upload_file_subject_"))
async def upload_file_to_subject(callback: types.CallbackQuery, state: FSMContext):
    subject_id = int(callback.data.split("_")[3])
    await state.update_data(subject_id=subject_id, source_type="subject")
    
    session = SessionLocal()
    subject = session.query(Subject).filter_by(id=subject_id).first()
    subject_name = subject.name if subject else "предмет"
    session.close()
    
    await callback.message.edit_text(
        f"📎 Загрузка файла в предмет: *{subject_name}*\n\n"
        f"Отправьте файл для загрузки.\n\n"
        f"Нажмите кнопку отмены, чтобы вернуться назад:",
        parse_mode="Markdown",
        reply_markup=get_cancel_upload_keyboard()
    )
    await state.set_state(FileStates.waiting_for_file)
    await callback.answer()

@router.callback_query(lambda c: c.data.startswith("upload_file_team_"))
async def upload_file_to_team(callback: types.CallbackQuery, state: FSMContext):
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
    await state.set_state(FileStates.waiting_for_file)
    await callback.answer()

@router.callback_query(lambda c: c.data == "cancel_upload")
async def cancel_upload_callback(callback: types.CallbackQuery, state: FSMContext):
    data = await state.get_data()
    source_type = data.get("source_type")
    source_id = data.get("subject_id") or data.get("team_id")
    
    await state.clear()
    
    if source_type == "subject":
        await callback.message.edit_text(
            "❌ Загрузка файла отменена!",
            reply_markup=InlineKeyboardMarkup(inline_keyboard=[
                [InlineKeyboardButton(text="◀️ Вернуться к файлам", callback_data=f"subject_files_{source_id}_0")]
            ])
        )
    else:
        await callback.message.edit_text(
            "❌ Загрузка файла отменена!",
            reply_markup=InlineKeyboardMarkup(inline_keyboard=[
                [InlineKeyboardButton(text="◀️ Вернуться к файлам", callback_data=f"team_files_{source_id}_0")]
            ])
        )
    await callback.answer()

@router.message(FileStates.waiting_for_file, lambda m: m.document)
async def save_file(message: types.Message, state: FSMContext):
    data = await state.get_data()
    document = message.document
    session = SessionLocal()
    user = session.query(User).filter_by(telegram_id=message.from_user.id).first()
    file = File(file_id=document.file_id, file_name=document.file_name, file_size=document.file_size, mime_type=document.mime_type, uploaded_by=user.id, uploaded_at=datetime.now())
    source_type = data.get("source_type")
    if source_type == "subject":
        file.subject_id = data.get("subject_id")
        source_display = session.query(Subject).filter_by(id=file.subject_id).first().name
        source_id = file.subject_id
    elif source_type == "team":
        file.team_id = data.get("team_id")
        source_display = session.query(Team).filter_by(id=file.team_id).first().name
        source_id = file.team_id
    else:
        await message.answer("❌ Ошибка: неизвестный источник")
        session.close()
        await state.clear()
        return
    session.add(file)
    session.commit()
    file_id = file.id
    session.close()
    file_size_kb = document.file_size / 1024 if document.file_size else 0
    size_str = f"{file_size_kb:.1f} KB" if file_size_kb < 1024 else f"{file_size_kb/1024:.1f} MB"
    
    await message.answer(
        f"✅ Файл успешно загружен в {source_display}!\n\n"
        f"📄 Имя: {document.file_name}\n"
        f"📦 Размер: {size_str}\n"
        f"🆔 ID: {file_id}\n\n"
        f"Найти его можно в списке файлов.",
        reply_markup=InlineKeyboardMarkup(inline_keyboard=[
            [InlineKeyboardButton(text="◀️ Вернуться к файлам", callback_data=f"{source_type}_files_{source_id}_0")]
        ])
    )
    await state.clear()

@router.message(FileStates.waiting_for_file)
async def invalid_file(message: types.Message, state: FSMContext):
    await message.answer(
        "❌ Пожалуйста, отправьте файл (документ), а не текст или другой тип сообщения.\n\n"
        "Отправьте файл или нажмите кнопку отмены:",
        reply_markup=get_cancel_upload_keyboard()
    )

@router.message(lambda m: m.text == "/cancel")
async def cancel_upload_command(message: types.Message, state: FSMContext):
    current_state = await state.get_state()
    if current_state:
        data = await state.get_data()
        source_type = data.get("source_type")
        source_id = data.get("subject_id") or data.get("team_id")
        await state.clear()
        
        if source_type == "subject":
            await message.answer(
                "❌ Загрузка файла отменена!",
                reply_markup=InlineKeyboardMarkup(inline_keyboard=[
                    [InlineKeyboardButton(text="◀️ Вернуться к файлам", callback_data=f"subject_files_{source_id}_0")]
                ])
            )
        elif source_type == "team":
            await message.answer(
                "❌ Загрузка файла отменена!",
                reply_markup=InlineKeyboardMarkup(inline_keyboard=[
                    [InlineKeyboardButton(text="◀️ Вернуться к файлам", callback_data=f"team_files_{source_id}_0")]
                ])
            )
        else:
            await message.answer("❌ Загрузка файла отменена!")
    else:
        await message.answer("Нет активной операции для отмены.")

@router.callback_query(lambda c: c.data.startswith("subject_files_page_"))
async def subject_files_page(callback: types.CallbackQuery):
    parts = callback.data.split("_")
    subject_id = int(parts[3])
    page = int(parts[4])
    await show_subject_files(callback)

@router.callback_query(lambda c: c.data.startswith("team_files_page_"))
async def team_files_page(callback: types.CallbackQuery):
    parts = callback.data.split("_")
    team_id = int(parts[3])
    page = int(parts[4])
    await show_team_files(callback)
