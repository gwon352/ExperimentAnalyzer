import asyncio
import json
import os
import logging

from pathlib import Path
from zoneinfo import ZoneInfo
from telethon import TelegramClient, events

os.umask(0o077)

BASE = Path(__file__).resolve().parent.parent
RAW_DIR = BASE / "images/raw"

RAW_DIR.mkdir(parents=True, exist_ok=True)

with open(BASE / "config/telegram.json") as f:
    config = json.load(f)

CHAT_ID = int(config["chat_id"])
KST = ZoneInfo("Asia/Seoul")

logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s | %(message)s"
)

client = TelegramClient(
    str(BASE / "config/experiment"),
    config["api_id"],
    config["api_hash"]
)


async def save_photo(message):

    if not message.photo:
        return

    timestamp = message.date.astimezone(KST)

    filename = (
        timestamp.strftime("%Y%m%d_%H%M%S")
        + f"_{message.id}.jpg"
    )

    path = RAW_DIR / filename

    if path.exists():
        return

    temp = path.with_suffix(".part.jpg")

    try:
        saved = await client.download_media(
            message,
            file=str(temp)
        )

        if saved:
            Path(saved).replace(path)
            logging.info(f"Photo saved: {path}")

    except Exception:
        logging.exception("Photo download failed")

    finally:
        temp.unlink(missing_ok=True)


@client.on(events.NewMessage(
    chats=CHAT_ID,
    incoming=True
))
async def handler(event):
    await save_photo(event.message)


async def main():

    await client.start()

    try:
        await client.get_dialogs()
        entity = await client.get_entity(CHAT_ID)

        print("=" * 45)
        print("ExperimentAnalyzer - Photo Collector")
        print(f"Target: {entity.first_name}")
        print(f"Save directory: {RAW_DIR}")
        print("Waiting for new photos...")
        print("=" * 45)

        await client.run_until_disconnected()

    finally:
        await client.disconnect()


if __name__ == "__main__":
    try:
        asyncio.run(main())
    except KeyboardInterrupt:
        print("\nCollector stopped.")
