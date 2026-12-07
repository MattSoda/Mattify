from aiogram import Dispatcher, Router
from aiogram.filters import CommandStart
from aiogram.types import Message, WebAppInfo
from aiogram.utils.keyboard import InlineKeyboardBuilder

from app.config import get_settings
from app.workers.queue import get_queue

router = Router(name="mattify")


@router.message(CommandStart())
async def start(message: Message) -> None:
    settings = get_settings()
    keyboard = InlineKeyboardBuilder()
    if settings.webapp_url:
        keyboard.button(text="Open Mattify", web_app=WebAppInfo(url=settings.webapp_url))
    await message.answer(
        "Welcome to Mattify. Search, recognize, and discover music.",
        reply_markup=keyboard.as_markup() if settings.webapp_url else None,
    )


@router.message(lambda message: message.audio is not None)
async def forwarded_audio(message: Message) -> None:
    if message.audio is None or message.from_user is None:
        return
    metadata = {
        "title": message.audio.title or message.audio.file_name or "Unknown Track",
        "artist": message.audio.performer or "Unknown Artist",
        "duration_sec": message.audio.duration,
    }
    queue = await get_queue()
    await queue.enqueue_job(
        "ingest_track",
        telegram_file_id=message.audio.file_id,
        metadata=metadata,
        owner_id=message.from_user.id,
        owner_username=message.from_user.username,
        owner_first_name=message.from_user.first_name,
    )
    await queue.close()
    await message.answer("Added to the ingestion queue.")


@router.message(lambda message: message.voice is not None)
async def voice_note(message: Message) -> None:
    if message.voice is None:
        return
    queue = await get_queue()
    await queue.enqueue_job(
        "recognize_audio",
        telegram_file_id=message.voice.file_id,
    )
    await queue.close()
    await message.answer("Listening... identifying this audio.")


def create_dispatcher() -> Dispatcher:
    dispatcher = Dispatcher()
    dispatcher.include_router(router)
    return dispatcher
