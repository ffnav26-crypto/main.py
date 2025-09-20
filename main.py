import asyncio
import logging
import smtplib
import ssl
import pandas as pd
from email.message import EmailMessage
from aiogram import Bot, Dispatcher, types
from aiogram.types import InputFile, InlineKeyboardMarkup, InlineKeyboardButton
from aiogram.utils import executor
from datetime import datetime

API_TOKEN = "YOUR_TELEGRAM_BOT_TOKEN"

logging.basicConfig(level=logging.INFO)
bot = Bot(token=API_TOKEN)
dp = Dispatcher(bot)

# Store user configs in memory (for demo). Use DB for production
user_configs = {}
sending_logs = {}

# Helper function to send email
def send_email(config, recipient):
    try:
        msg = EmailMessage()
        msg['Subject'] = config['subject']
        msg['From'] = config['email']
        msg['To'] = recipient
        msg.set_content(config['body'])

        context = ssl.create_default_context()
        with smtplib.SMTP_SSL('smtp.gmail.com', 465, context=context) as server:
            server.login(config['email'], config['password'])
            server.send_message(msg)
        return True, None
    except Exception as e:
        return False, str(e)

# Start config command
@dp.message_handler(commands=['config1'])
async def config1_start(message: types.Message):
    user_id = message.from_user.id
    user_configs[user_id] = {}
    await message.reply("Enter your Gmail address:")

@dp.message_handler(lambda message: message.from_user.id in user_configs and 'email' not in user_configs[message.from_user.id])
async def get_email(message: types.Message):
    user_id = message.from_user.id
    user_configs[user_id]['email'] = message.text
    await message.reply("Enter your Gmail password or App Password:")

@dp.message_handler(lambda message: message.from_user.id in user_configs and 'password' not in user_configs[message.from_user.id])
async def get_password(message: types.Message):
    user_id = message.from_user.id
    user_configs[user_id]['password'] = message.text
    await message.reply("Enter email subject:")

@dp.message_handler(lambda message: message.from_user.id in user_configs and 'subject' not in user_configs[message.from_user.id])
async def get_subject(message: types.Message):
    user_id = message.from_user.id
    user_configs[user_id]['subject'] = message.text
    await message.reply("Enter email body/message:")

@dp.message_handler(lambda message: message.from_user.id in user_configs and 'body' not in user_configs[message.from_user.id])
async def get_body(message: types.Message):
    user_id = message.from_user.id
    user_configs[user_id]['body'] = message.text
    await message.reply("Send a recipient email to preview the email:")

@dp.message_handler(lambda message: message.from_user.id in user_configs and 'preview_email' not in user_configs[message.from_user.id])
async def preview_email(message: types.Message):
    user_id = message.from_user.id
    user_configs[user_id]['preview_email'] = message.text
    config = user_configs[user_id]

    preview_text = f"📧 **Email Preview:**\n\n**To:** {config['preview_email']}\n**Subject:** {config['subject']}\n**Body:**\n{config['body']}"
    kb = InlineKeyboardMarkup(row_width=2)
    kb.add(
        InlineKeyboardButton("✅ Confirm", callback_data="confirm_send"),
        InlineKeyboardButton("✏️ Edit Subject", callback_data="edit_subject"),
        InlineKeyboardButton("✏️ Edit Body", callback_data="edit_body"),
        InlineKeyboardButton("🔄 Re-config Gmail", callback_data="reconfig")
    )
    await message.reply(preview_text, reply_markup=kb, parse_mode="Markdown")

# Handle inline buttons
@dp.callback_query_handler(lambda c: c.data in ['confirm_send','edit_subject','edit_body','reconfig'])
async def process_callback(callback_query: types.CallbackQuery):
    user_id = callback_query.from_user.id
    config = user_configs[user_id]
    if callback_query.data == "confirm_send":
        await bot.send_message(user_id, "✅ Preview confirmed! Send single email or upload Excel file?")
        # Set a flag for sending mode
        config['sending_mode'] = None
    elif callback_query.data == "edit_subject":
        await bot.send_message(user_id, "Enter new subject:")
        config.pop('subject', None)
    elif callback_query.data == "edit_body":
        await bot.send_message(user_id, "Enter new body/message:")
        config.pop('body', None)
    elif callback_query.data == "reconfig":
        await bot.send_message(user_id, "Re-config starting. Enter your Gmail address:")
        user_configs[user_id] = {}

# Handle mode selection
@dp.message_handler(lambda message: message.from_user.id in user_configs)
async def choose_mode(message: types.Message):
    user_id = message.from_user.id
    config = user_configs[user_id]
    if config.get('sending_mode') is None:
        if message.text.lower() == "single":
            config['sending_mode'] = "single"
            await message.reply("Send the recipient email address:")
        elif message.text.lower() == "excel":
            config['sending_mode'] = "excel"
            await message.reply("Upload the Excel file (.xlsx) with a column 'Email':")
        else:
            await message.reply("Type 'single' for single email or 'excel' for Excel file sending.")
        return

    # Single mode sending
    if config['sending_mode'] == "single":
        recipient = message.text
        success, error = send_email(config, recipient)
        log_entry = f"{datetime.now()} | {recipient} | {'SENT' if success else 'FAILED'} | {error if error else ''}"
        sending_logs.setdefault(user_id, []).append(log_entry)
        await message.reply(f"Email sent to {recipient} ✅" if success else f"Failed to send to {recipient} ⚠️\nError: {error}")

# Excel mode handler
@dp.message_handler(content_types=['document'])
async def handle_excel(message: types.Message):
    user_id = message.from_user.id
    if user_id not in user_configs:
        return
    config = user_configs[user_id]
    if config.get('sending_mode') != "excel":
        return

    file_id = message.document.file_id
    file = await bot.get_file(file_id)
    file_path = file.file_path
    downloaded_file = f"downloads/{message.document.file_name}"
    await bot.download_file(file_path, downloaded_file)

    df = pd.read_excel(downloaded_file)
    total = len(df)
    sent_count = 0
    failed_count = 0

    progress_msg = await message.reply(f"Starting to send {total} emails...")

    for index, row in df.iterrows():
        recipient = row['Email']
        success, error = send_email(config, recipient)
        log_entry = f"{datetime.now()} | {recipient} | {'SENT' if success else 'FAILED'} | {error if error else ''}"
        sending_logs.setdefault(user_id, []).append(log_entry)
        if success:
            sent_count += 1
        else:
            failed_count += 1

        await progress_msg.edit_text(f"Progress: {index+1}/{total}\nSent: {sent_count}\nFailed: {failed_count}")

    # After sending all emails
    await message.reply(f"✅ All emails processed!\nSent: {sent_count}\nFailed: {failed_count}")
    # Send log file
    log_file = f"logs/log_{user_id}.txt"
    with open(log_file, "w") as f:
        f.write("\n".join(sending_logs[user_id]))
    await message.reply_document(InputFile(log_file))

if __name__ == "__main__":
    import os
    os.makedirs("downloads", exist_ok=True)
    os.makedirs("logs", exist_ok=True)
    executor.start_polling(dp, skip_updates=True)
