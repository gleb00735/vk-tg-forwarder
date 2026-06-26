import os
from dotenv import load_dotenv

# Load environment variables from .env file
load_dotenv()

VK_TOKEN = os.getenv("VK_TOKEN")
TELEGRAM_BOT_TOKEN = os.getenv("TELEGRAM_BOT_TOKEN")
TELEGRAM_CHAT_ID = os.getenv("TELEGRAM_CHAT_ID")

def validate_config():
    missing = []
    if not VK_TOKEN or VK_TOKEN == "your_vk_token_here":
        missing.append("VK_TOKEN")
    if not TELEGRAM_BOT_TOKEN or TELEGRAM_BOT_TOKEN == "your_telegram_bot_token_here":
        missing.append("TELEGRAM_BOT_TOKEN")
    if not TELEGRAM_CHAT_ID or TELEGRAM_CHAT_ID == "your_telegram_chat_id_here":
        missing.append("TELEGRAM_CHAT_ID")
    
    if missing:
        raise ValueError(
            f"Missing or invalid configuration in .env: {', '.join(missing)}. "
            f"Please copy .env.example to .env and fill in the values."
        )
