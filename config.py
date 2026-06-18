import os

# SECURITY: all values loaded from environment variables (Railway / VPS)

BOT_TOKEN = os.getenv('BOT_TOKEN')

ADMIN_IDS = os.getenv('ADMIN_IDS', '')
ADMIN_IDS = [int(x) for x in ADMIN_IDS.split(',') if x.strip().isdigit()]

PUBLIC_CHANNEL_ID = os.getenv('PUBLIC_CHANNEL_ID')
PRIVATE_CHANNEL_ID = os.getenv('PRIVATE_CHANNEL_ID')

