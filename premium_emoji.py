"""Custom emoji / stickers from SFSymbols (+ fixed status circles).

Status circles 🔴🟡🟢 use hardcoded custom_emoji_id.
All other UI icons come from EMOJI_SET_NAME (SF Symbols).
Welcome sticker is a separate regular sticker (SarcasticPolarBear).
"""

from __future__ import annotations

import logging
import random
import re
from typing import Any, Optional

from aiogram import Bot
from aiogram.types import InlineKeyboardButton

logger = logging.getLogger(__name__)

EMOJI_SET_NAME = "SFSymbols"

STATUS_EMOJI = {
    "not_done": "🔴",
    "not_submitted": "🟡",
    "submitted": "🟢",
}

STATUS_LABELS = {
    "not_done": "Не выполнена",
    "not_submitted": "Не сдана",
    "submitted": "Сдана",
}

# Статусы работ — фиксированные кружки (не из SFSymbols).
STATUS_CIRCLE_CUSTOM_IDS: dict[str, str] = {
    "🔴": "5337017423906226569",
    "🟡": "5339082633160703625",
    "🟢": "5339112148175959615",
}

# Символы, которых нет в SFSymbols → ближайшие из того же пака.
EMOJI_ALIASES: dict[str, tuple[str, ...]] = {
    "📝": ("📄", "✏️", "📖", "📋"),
    "📚": ("📖", "📄", "🎓"),
    "📘": ("📖", "📄"),
    "📗": ("📖", "📄"),
    "📕": ("📖", "📄"),
    "📊": ("📈", "📋", "📄"),
    "🔙": ("⬅️", "↩️", "◀️"),
    "◀️": ("⬅️", "↩️"),
    "◀": ("⬅️", "↩️"),
    "✉️": ("📨", "📩", "📥"),
    "✉": ("📨", "📩", "📥"),
    "📧": ("📨", "📩"),
    "📢": ("📣", "🔔", "💬"),
    "🔍": ("🔎",),
    "🚪": ("➡️", "⬅️", "🏠"),
    "📭": ("📥", "📨", "📦"),
    "📂": ("📁", "🗂", "📄"),
    "🔗": ("📎", "📌"),
    "⛔": ("❌", "🚫", "⚠️"),
    "🚫": ("❌", "⚠️"),
    "⏳": ("⏰", "⏲", "⏱️"),
    "📋": ("📄", "🗂", "📖"),
    "📑": ("🗂", "📄", "📋"),
    "🗒": ("📋", "📄"),
    "🔖": ("📌", "🗂"),
    "🆘": ("❓", "❗️", "ℹ️"),
    "⚙️": ("⚙",),
    "⚠": ("⚠️",),
    "🔬": ("🧪", "💻", "🛠"),
    "📩": ("📨", "📥"),
    "🔄": ("🔁", "🔃"),
    "▶️": ("➡️", "⏩"),
    "▶": ("➡️", "⏩"),
    "👇": ("⬇️", "🔽", "➡️"),
    "⬇": ("⬇️", "🔽", "➡️"),
    "⬇️": ("🔽", "➡️"),
}

WELCOME_STICKER_ALIASES = ("👋", "🤖", "🎓", "🎉", "⭐️", "⭐", "😀", "😄", "👍")

# Приветственный стикер (SarcasticPolarBear, 👋) — только для /start
DEFAULT_WELCOME_STICKER_FILE_ID = (
    "CAACAgIAAxkBAAFSUbJqh5omo5yGGB7gjG6d15Bzuhr2-wACdAADECECEMkKd7yRB0F1PQQ"
)

# Стикеры при возврате в главное меню (SarcasticPolarBear); переопределяются MAIN_MENU_STICKERS
DEFAULT_MAIN_MENU_STICKER_FILE_IDS: tuple[str, ...] = (
    "CAACAgIAAxkBAAFSUbJqh5omo5yGGB7gjG6d15Bzuhr2-wACdAADECECEMkKd7yRB0F1PQQ",  # 👋
    "CAACAgIAAxkBAAFSUulqh6johM5qinjPYupldR4TWQrFCwACSwADECECEEm6cogXhRgwPQQ",  # 😘
    "CAACAgIAAxkBAAFSUutqh6jtfxM-hVCJCbNSAazYRmamoAACUgADECECEHpLsZTjGhsfPQQ",  # 😤
    "CAACAgIAAxkBAAFSUu1qh6jwXR7Eg4EED7xyEw8Y3swVzgACTwADECECEF8G1Efr7z6zPQQ",  # 🌹
    "CAACAgIAAxkBAAFSUvFqh6kAAQV4SKkLX23kca9aAAEiCdg3AAJbAAMQIQIQn6ELF05I3949BA",  # 👌
    "CAACAgIAAxkBAAFSUvNqh6kRe10M3C9O7DtAISswxF7NVQACbgADECECEBn48Z5ZXBZyPQQ",  # ☕
)

_ids: dict[str, str] = {}
_file_ids: dict[str, str] = {}
_welcome_file_id: Optional[str] = DEFAULT_WELCOME_STICKER_FILE_ID
_main_menu_sticker_ids: list[str] = list(DEFAULT_MAIN_MENU_STICKER_FILE_IDS)
_last_main_menu_sticker_by_user: dict[int, str] = {}
_known_sorted: list[str] = []

_SUPPORTS_BUTTON_ICON = "icon_custom_emoji_id" in getattr(
    InlineKeyboardButton, "model_fields", {}
)

_TG_EMOJI_SPLIT = re.compile(r"(<tg-emoji[^>]*>.*?</tg-emoji>)", re.DOTALL)


def is_ready() -> bool:
    return bool(_ids)


def welcome_sticker_file_id() -> Optional[str]:
    """file_id приветственного стикера (фиксированный или из .env WELCOME_STICKER)."""
    from config import WELCOME_STICKER

    if WELCOME_STICKER:
        return WELCOME_STICKER
    return _welcome_file_id or DEFAULT_WELCOME_STICKER_FILE_ID


def main_menu_sticker_ids() -> list[str]:
    """Список file_id стикеров для возврата в главное меню."""
    return list(_main_menu_sticker_ids) if _main_menu_sticker_ids else list(
        DEFAULT_MAIN_MENU_STICKER_FILE_IDS
    )


def random_main_menu_sticker_file_id(user_id: int | None = None) -> Optional[str]:
    """Случайный стикер главного меню (не тот же, что у пользователя в прошлый раз)."""
    ids = main_menu_sticker_ids()
    if not ids:
        return None
    pool = ids
    if user_id is not None and len(ids) > 1:
        prev = _last_main_menu_sticker_by_user.get(user_id)
        if prev:
            filtered = [s for s in ids if s != prev]
            if filtered:
                pool = filtered
    chosen = random.choice(pool)
    if user_id is not None:
        _last_main_menu_sticker_by_user[user_id] = chosen
    return chosen


def _load_main_menu_stickers_from_env() -> list[str]:
    from config import MAIN_MENU_STICKERS

    raw = (MAIN_MENU_STICKERS or "").strip()
    if not raw:
        return list(DEFAULT_MAIN_MENU_STICKER_FILE_IDS)
    parts = [p.strip() for p in raw.replace(";", ",").split(",") if p.strip()]
    return parts or list(DEFAULT_MAIN_MENU_STICKER_FILE_IDS)


def _normalize_emoji(raw: str | None) -> str | None:
    if not raw:
        return None
    return raw.replace("\ufe0f", "").replace("\ufe0e", "") or raw


def _lookup_raw(char: str) -> Optional[str]:
    if not char:
        return None
    if char in _ids:
        return _ids[char]
    norm = _normalize_emoji(char)
    if norm and norm in _ids:
        return _ids[norm]
    return None


def emoji_id(char: str) -> Optional[str]:
    """custom_emoji_id: статусы-кружки зафиксированы, остальное — из пака/алиасов."""
    if not char:
        return None
    if char in STATUS_CIRCLE_CUSTOM_IDS:
        return STATUS_CIRCLE_CUSTOM_IDS[char]
    norm = _normalize_emoji(char)
    if norm and norm in STATUS_CIRCLE_CUSTOM_IDS:
        return STATUS_CIRCLE_CUSTOM_IDS[norm]
    if not _ids:
        return None
    found = _lookup_raw(char)
    if found:
        return found
    for alias in EMOJI_ALIASES.get(char, ()):
        found = _lookup_raw(alias)
        if found:
            return found
    if norm and norm != char:
        for alias in EMOJI_ALIASES.get(norm, ()):
            found = _lookup_raw(alias)
            if found:
                return found
    return None


def wrap(char: str) -> str:
    """HTML <tg-emoji> из пака; иначе тот же Unicode-символ."""
    if not char:
        return ""
    eid = emoji_id(char)
    if eid:
        return f'<tg-emoji emoji-id="{eid}">{char}</tg-emoji>'
    return char


def pack_html(text: str) -> str:
    """Заменить известные эмодзи в тексте на <tg-emoji> из TgAndroidIcons."""
    if not text or not _ids or not _known_sorted:
        return text

    def _replace_plain(chunk: str) -> str:
        out = chunk
        for char in _known_sorted:
            eid = emoji_id(char)
            if not eid or char not in out:
                continue
            out = out.replace(char, f'<tg-emoji emoji-id="{eid}">{char}</tg-emoji>')
        return out

    parts = _TG_EMOJI_SPLIT.split(text)
    rebuilt: list[str] = []
    for i, part in enumerate(parts):
        if i % 2 == 1:
            rebuilt.append(part)
        else:
            rebuilt.append(_replace_plain(part))
    return "".join(rebuilt)


def status_char(status: str) -> str:
    return STATUS_EMOJI.get(status, "❌")


def status_html(status: str) -> str:
    return wrap(status_char(status))


def status_hint() -> str:
    return (
        f"{status_html('not_done')} — не выполнена\n"
        f"{status_html('not_submitted')} — не сдана\n"
        f"{status_html('submitted')} — сдана"
    )


def _split_leading_emoji(text: str) -> tuple[Optional[str], str]:
    stripped = (text or "").strip()
    if not stripped:
        return None, text or ""
    candidates = _known_sorted or sorted(
        set(EMOJI_ALIASES.keys())
        | {
            "🏠", "➕", "❌", "✅", "◀️", "➡️", "🗑", "✏️", "📝", "👑", "⚠️", "❓",
            "📞", "📄", "👤", "🔴", "📊", "👥", "💻", "📢", "📈", "🔑", "🚪", "📍",
            "📌", "⚙", "⚙️", "🔎", "👋", "✉️", "📥", "📤", "💬", "📖", "🗒", "🔖",
            "❗️", "ℹ️", "🚫", "⚪", "❤️", "✔", "✔️", "⭐️", "🤖", "🎓", "🎉", "😀",
            "👍", "⏩", "⬅️", "🆕", "🔔", "🔒", "🔓", "📁", "📂", "📅", "📱", "🔁",
            "🔊", "🔋", "🔗", "🔥", "🛠", "🧹", "🪪", "✉",
        },
        key=len,
        reverse=True,
    )
    for emoji in candidates:
        if stripped.startswith(emoji):
            rest = stripped[len(emoji) :].lstrip(" \u00a0·•●")
            return emoji, rest if rest else stripped
    return None, stripped


def btn(
    text: str,
    *,
    icon: Optional[str] = None,
    callback_data: Optional[str] = None,
    url: Optional[str] = None,
    **kwargs: Any,
) -> InlineKeyboardButton:
    """Inline-кнопка с иконкой из TgAndroidIcons (icon_custom_emoji_id)."""
    emoji = icon
    label = text
    if emoji is None:
        emoji, label = _split_leading_emoji(text)
    else:
        parsed, rest = _split_leading_emoji(text)
        if parsed == emoji or (parsed and _normalize_emoji(parsed) == _normalize_emoji(emoji)):
            label = rest

    params: dict[str, Any] = dict(kwargs)
    if callback_data is not None:
        params["callback_data"] = callback_data
    if url is not None:
        params["url"] = url

    eid = emoji_id(emoji) if emoji else None
    if eid and _SUPPORTS_BUTTON_ICON:
        return InlineKeyboardButton(text=label, icon_custom_emoji_id=eid, **params)
    if emoji:
        if text.strip().startswith(emoji):
            return InlineKeyboardButton(text=text.strip(), **params)
        return InlineKeyboardButton(text=f"{emoji} {label}".strip(), **params)
    return InlineKeyboardButton(text=text, **params)


def status_button(status_key: str, callback_data: str) -> InlineKeyboardButton:
    return btn(STATUS_LABELS[status_key], icon=STATUS_EMOJI[status_key], callback_data=callback_data)


def labeled_status_button(
    text: str,
    status: str,
    callback_data: str,
) -> InlineKeyboardButton:
    return btn(text, icon=status_char(status), callback_data=callback_data)


def _pick_id(raw_ids: dict[str, str], aliases: tuple[str, ...]) -> Optional[str]:
    for alias in aliases:
        if alias in raw_ids:
            return raw_ids[alias]
        norm = _normalize_emoji(alias)
        if norm and norm in raw_ids:
            return raw_ids[norm]
    return None


def _pick_file_id(raw_files: dict[str, str], aliases: tuple[str, ...]) -> Optional[str]:
    for alias in aliases:
        if alias in raw_files:
            return raw_files[alias]
        norm = _normalize_emoji(alias)
        if norm and norm in raw_files:
            return raw_files[norm]
    return None


def _rebuild_known() -> None:
    global _known_sorted
    keys = set(_ids.keys()) | set(EMOJI_ALIASES.keys()) | set(STATUS_CIRCLE_CUSTOM_IDS.keys())
    for aliases in EMOJI_ALIASES.values():
        keys.update(aliases)
    keys.update(STATUS_EMOJI.values())
    _known_sorted = sorted(keys, key=len, reverse=True)


def _apply_status_circle_ids() -> None:
    """Всегда использовать заданные кружки для 🔴🟡🟢 (сообщения и кнопки)."""
    for char, eid in STATUS_CIRCLE_CUSTOM_IDS.items():
        _ids[char] = eid
        norm = _normalize_emoji(char)
        if norm:
            _ids[norm] = eid


def _apply_aliases(raw_ids: dict[str, str]) -> None:
    for source, aliases in EMOJI_ALIASES.items():
        if source in STATUS_CIRCLE_CUSTOM_IDS:
            continue
        if source in _ids or _normalize_emoji(source) in _ids:
            continue
        eid = _pick_id(raw_ids, aliases)
        if eid:
            _ids[source] = eid
            norm = _normalize_emoji(source)
            if norm:
                _ids.setdefault(norm, eid)


async def init_premium_emoji(bot: Bot) -> None:
    """Load TgAndroidIcons — custom emoji ids; welcome + main-menu stickers from .env/defaults."""
    global _ids, _file_ids, _welcome_file_id, _main_menu_sticker_ids
    _ids = {}
    _file_ids = {}
    from config import WELCOME_STICKER

    _welcome_file_id = (WELCOME_STICKER or "").strip() or DEFAULT_WELCOME_STICKER_FILE_ID
    _main_menu_sticker_ids = _load_main_menu_stickers_from_env()
    _apply_status_circle_ids()
    _rebuild_known()

    try:
        sticker_set = await bot.get_sticker_set(EMOJI_SET_NAME)
    except Exception as e:
        logger.warning("Sticker pack unavailable (%s): %s", EMOJI_SET_NAME, e)
        logger.info(
            "Status circles ready without pack: %s; welcome sticker set; menu stickers=%s",
            list(STATUS_CIRCLE_CUSTOM_IDS.keys()),
            len(_main_menu_sticker_ids),
        )
        return

    raw_ids: dict[str, str] = {}
    raw_files: dict[str, str] = {}
    for sticker in sticker_set.stickers:
        emoji = getattr(sticker, "emoji", None)
        custom_id = getattr(sticker, "custom_emoji_id", None)
        file_id = getattr(sticker, "file_id", None)
        if not emoji:
            continue
        if custom_id and emoji not in raw_ids:
            raw_ids[emoji] = custom_id
        if file_id and emoji not in raw_files:
            raw_files[emoji] = file_id
        norm = _normalize_emoji(emoji)
        if norm:
            if custom_id and norm not in raw_ids:
                raw_ids[norm] = custom_id
            if file_id and norm not in raw_files:
                raw_files[norm] = file_id

    _ids.update(raw_ids)
    _file_ids.update(raw_files)
    _apply_aliases(raw_ids)
    # Поверх пака снова фиксируем кружки статусов (не ⚠️/✅ из пака).
    _apply_status_circle_ids()

    logger.info("Welcome sticker: %s…", (_welcome_file_id or "")[:24])
    logger.info("Main menu stickers: %d", len(_main_menu_sticker_ids))

    _rebuild_known()
    logger.info(
        "Emoji pack ready: %s (status circles %s, %d ids)",
        EMOJI_SET_NAME,
        STATUS_CIRCLE_CUSTOM_IDS,
        len(_ids),
    )
