import asyncio
import logging
import os
import sys

logging.basicConfig(level=logging.INFO, format="%(asctime)s [BOT] %(levelname)s: %(message)s")
logger = logging.getLogger(__name__)

try:
    from aiogram import Bot, Dispatcher, types
    from aiogram.filters import Command
    from aiogram.fsm.storage.memory import MemoryStorage
    HAS_AIogram = True
except ImportError:
    HAS_AIogram = False

TOKEN = os.getenv("TG_BOT_TOKEN", "")
ADMIN_IDS_STR = os.getenv("TG_ADMIN_IDS", "")
ADMIN_IDS = [int(x.strip()) for x in ADMIN_IDS_STR.split(",") if x.strip().isdigit()]

if not TOKEN:
    logger.error("TG_BOT_TOKEN not set")
    sys.exit(1)


def _is_admin(user_id: int) -> bool:
    return user_id in ADMIN_IDS


if HAS_AIogram:
    async def cmd_start(message: types.Message):
        if not _is_admin(message.from_user.id):
            await message.answer("Access denied")
            return
        await message.answer(f"Бот подключен. Ваш айди: {message.from_user.id}", parse_mode="HTML")

    async def cmd_help(message: types.Message):
        if not _is_admin(message.from_user.id):
            return
        await message.answer("/start - подключить\n/help - помощь\n/status - статус", parse_mode="HTML")

    async def cmd_status(message: types.Message):
        if not _is_admin(message.from_user.id):
            return
        await message.answer(f"Бот работает. Администраторы: {len(ADMIN_IDS)}. Your ID: {message.from_user.id}", parse_mode="HTML")

    async def run_aiogram():
        bot = Bot(token=TOKEN)
        dp = Dispatcher(storage=MemoryStorage())
        dp.message.register(cmd_start, Command("start"))
        dp.message.register(cmd_help, Command("help"))
        dp.message.register(cmd_status, Command("status"))
        logger.info("Telegram bot (aiogram) started")
        await dp.start_polling(bot)
else:
    async def run_polling():
        import aiohttp
        last_update_id = 0
        logger.info("Telegram bot (polling) started")
        while True:
            try:
                url = f"https://api.telegram.org/bot{TOKEN}/getUpdates"
                params = {"timeout": 30, "offset": last_update_id + 1}
                async with aiohttp.ClientSession() as session:
                    async with session.get(url, params=params, timeout=aiohttp.ClientTimeout(total=40)) as resp:
                        if resp.status != 200:
                            await asyncio.sleep(5)
                            continue
                        data = await resp.json()
                for update in data.get("result", []):
                    last_update_id = update["update_id"]
                    msg = update.get("message")
                    if not msg:
                        continue
                    chat_id = msg["chat"]["id"]
                    text = (msg.get("text") or "").strip().lower()
                    if not _is_admin(chat_id):
                        continue
                    resp_url = f"https://api.telegram.org/bot{TOKEN}/sendMessage"
                    if text == "/start":
                        async with aiohttp.ClientSession() as session:
                            await session.post(resp_url, json={"chat_id": chat_id, "text": f"Bot connected. Your ID: {chat_id}"})
                    elif text in ("/help", "/status"):
                        async with aiohttp.ClientSession() as session:
                            await session.post(resp_url, json={"chat_id": chat_id, "text": f"Bot running. Admins: {len(ADMIN_IDS)}"})
            except asyncio.CancelledError:
                break
            except Exception as e:
                logger.error("Polling error: %s", e)
                await asyncio.sleep(5)


async def main():
    if HAS_AIogram:
        await run_aiogram()
    else:
        await run_polling()


if __name__ == "__main__":
    try:
        asyncio.run(main())
    except KeyboardInterrupt:
        logger.info("Bot stopped")
    except Exception as e:
        logger.error("Fatal error: %s", e)
