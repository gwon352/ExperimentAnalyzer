
import asyncio
import json
import os
from pathlib import Path
from telethon import TelegramClient

os.umask(0o077)

BASE = Path(__file__).resolve().parent.parent

with open(BASE / "config/telegram.json") as f:
    config = json.load(f)

client = TelegramClient(
    str(BASE / "config/experiment"),
    config["api_id"],
    config["api_hash"]
)


async def main():
    await client.start()

    print("\n==============================")
    print("Telegram connection successful")
    print("==============================\n")

    print("Bot chat list:")

    async for dialog in client.iter_dialogs():
        if getattr(dialog.entity, "bot", False):
            print(f"Name: {dialog.name}")
            print(f"Chat ID: {dialog.id}")
            print("------------------------------")


try:
    asyncio.run(main())
finally:
    pass
