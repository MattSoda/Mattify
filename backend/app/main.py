from contextlib import asynccontextmanager

from aiogram import Bot, Dispatcher
from aiogram.types import Update
from fastapi import FastAPI, Request
from fastapi.middleware.cors import CORSMiddleware

from app.api.playlists import router as playlists_router
from app.api.tracks import router as tracks_router
from app.api.users import router as users_router
from app.bot.router import create_dispatcher
from app.config import get_settings

settings = get_settings()
bot = Bot(token=settings.bot_token) if settings.bot_token else None
dispatcher: Dispatcher = create_dispatcher()


@asynccontextmanager
async def lifespan(_: FastAPI):
    try:
        if bot and settings.environment == "production" and settings.bot_webhook_url:
            await bot.delete_webhook(drop_pending_updates=True)
            await bot.set_webhook(settings.bot_webhook_url)
        yield
    finally:
        if bot:
            await bot.session.close()


app = FastAPI(title="Mattify API", lifespan=lifespan)
app.add_middleware(
    CORSMiddleware,
    allow_origins=[settings.webapp_url.rstrip("/")] if settings.webapp_url else [],
    allow_credentials=False,
    allow_methods=["GET", "POST", "PUT", "PATCH", "DELETE", "OPTIONS"],
    allow_headers=["Authorization", "Content-Type", "Range"],
    expose_headers=["Accept-Ranges", "Content-Range", "Content-Length"],
)
app.include_router(users_router)
app.include_router(tracks_router)
app.include_router(playlists_router)


@app.post("/telegram/webhook")
async def telegram_webhook(request: Request) -> dict[str, bool]:
    if bot is None:
        return {"ok": False}
    update = Update.model_validate(await request.json())
    await dispatcher.feed_update(bot, update)
    return {"ok": True}
