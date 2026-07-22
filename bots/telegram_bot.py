"""
Telegram bot for Telegram-Discord Bridge.
Listens for messages in Telegram and relays them to Discord.
"""

import asyncio
from typing import Optional

from telegram import Update, Message
from telegram.constants import ChatType
from telegram.ext import (
    Application,
    ApplicationBuilder,
    CommandHandler,
    MessageHandler,
    filters,
    ContextTypes,
)

from utils.logger import get_logger
from core.relay import Relay

logger = get_logger("telegram")


class TelegramBotBridge:
    """Telegram bot that relays messages to Discord."""
    
    def __init__(self, token: str, relay: Relay):
        """
        Initialize the Telegram bot.
        
        Args:
            token: Telegram bot token
            relay: Relay instance for message routing
        """
        self.token = token
        self.relay = relay
        self.relay.set_telegram_bot(self)
        self.app: Optional[Application] = None
    
    async def initialize(self):
        """Initialize and configure the Telegram bot."""
        self.app = ApplicationBuilder().token(self.token).build()
        
        # Add command handlers
        self.app.add_handler(CommandHandler("start", self.on_start))
        self.app.add_handler(CommandHandler("addchat", self.on_addchat))
        self.app.add_handler(CommandHandler("linkchat", self.on_linkchat_help))
        self.app.add_handler(CommandHandler("unlink", self.on_unlink))
        self.app.add_handler(CommandHandler("bridges", self.on_bridges))
        self.app.add_handler(CommandHandler("help", self.on_help))
        
        # Add message handler (catches all other messages)
        self.app.add_handler(MessageHandler(
            filters.ALL & ~filters.COMMAND,
            self.on_message
        ))
        
        logger.info("Telegram bot initialized")
    
    async def start(self):
        """Start the Telegram bot."""
        if not self.app:
            await self.initialize()
        
        logger.info("Starting Telegram bot...")
        await self.app.initialize()
        await self.app.start()
        await self.app.updater.start_polling(allowed_updates=Update.ALL_TYPES)
        logger.info("Telegram bot started")
    
    async def stop(self):
        """Stop the Telegram bot gracefully."""
        if self.app:
            await self.app.updater.stop()
            await self.app.stop()
            await self.app.shutdown()
            logger.info("Telegram bot stopped")
    
    async def on_start(self, update: Update, context: ContextTypes.DEFAULT_TYPE):
        """Handle /start command."""
        await update.message.reply_text(
            "🤖 Telegram-Discord Bridge\n\n"
            "Use /help to see available commands.\n"
            "Use /addchat to link this chat to a Discord channel."
        )
    
    async def on_help(self, update: Update, context: ContextTypes.DEFAULT_TYPE):
        """Handle /help command."""
        await update.message.reply_text(
            "📖 **Available Commands:**\n\n"
            "/addchat - Generate a code to link this chat\n"
            "/unlink - Unlink this chat from Discord\n"
            "/bridges - List all active bridges\n"
            "/help - Show this help message\n\n"
            "After running /addchat, use the generated code in your "
            "Discord channel with `/linkchat <code>`"
        )
    
    async def on_addchat(self, update: Update, context: ContextTypes.DEFAULT_TYPE):
        """
        Handle /addchat command.
        Generates a link code for the user to use in Discord.
        """
        chat = update.effective_chat
        
        if chat.type == ChatType.PRIVATE:
            await update.message.reply_text(
                "❌ /addchat can only be used in a group chat, not in a private chat with the bot."
            )
            return
        
        # Generate link code
        code, expires_minutes = await self.relay.create_link_request(
            bridge_name="default",
            telegram_chat_id=chat.id,
            telegram_chat_title=chat.title
        )
        
        # Build response
        chat_name = chat.title or f"Chat {chat.id}"
        
        await update.message.reply_text(
            f"✅ **Link Code Generated**\n\n"
            f"Chat: {chat_name}\n"
            f"Code: `{code}`\n"
            f"Expires in: {expires_minutes} minutes\n\n"
            f"Go to your Discord channel and type:\n"
            f"`/linkchat {code}`\n\n"
            f"⚠️ This code can only be used once."
        )
        
        logger.info(f"Link code generated for chat {chat.id}: {code}")
    
    async def on_linkchat_help(self, update: Update, context: ContextTypes.DEFAULT_TYPE):
        """Handle /linkchat command (help if used in Telegram)."""
        await update.message.reply_text(
            "ℹ️ /linkchat is a Discord command, not a Telegram command.\n\n"
            "Use /addchat in Telegram to get a code, "
            "then use /linkchat <code> in your Discord channel."
        )
    
    async def on_unlink(self, update: Update, context: ContextTypes.DEFAULT_TYPE):
        """Handle /unlink command."""
        chat = update.effective_chat
        
        mapping = await self.relay.db.get_telegram_mapping(chat.id)
        if not mapping:
            await update.message.reply_text(
                "❌ This chat is not linked to any Discord channel."
            )
            return
        
        await self.relay.db.remove_mapping(telegram_chat_id=chat.id)
        
        await update.message.reply_text(
            f"✅ Unlinked {chat.title or f'Chat {chat.id}'} from Discord."
        )
    
    async def on_bridges(self, update: Update, context: ContextTypes.DEFAULT_TYPE):
        """Handle /bridges command."""
        await update.message.reply_text(
            "ℹ️ Use /bridges in Discord to see all active bridges."
        )
    
    async def on_message(self, update: Update, context: ContextTypes.DEFAULT_TYPE):
        """
        Handle incoming Telegram messages.
        """
        message = update.effective_message
        if not message:
            return
        
        chat = update.effective_chat
        user = message.from_user
        
        # Skip messages from bots (optional - remove this check if you want to allow bot messages)
        if user and user.is_bot:
            return
        
        # Skip messages in private chats
        if chat.type == ChatType.PRIVATE:
            return
        
        # Skip channel posts
        if chat.type == ChatType.CHANNEL:
            return
        
        # Check if this chat is mapped
        mapping = await self.relay.db.get_telegram_mapping(chat.id)
        if not mapping:
            logger.debug(f"No Discord mapping for Telegram chat {chat.id}")
            return
        
        # Extract message content
        content = message.text or message.caption or ""
        
        # Handle replies
        reply_to_id = None
        if message.reply_to_message and not message.reply_to_message.from_user.is_bot:
            reply_to_id = message.reply_to_message.message_id
        
        # Handle media
        has_media = False
        media_type = None
        media_url = None
        
        if message.photo:
            has_media = True
            media_type = 'photo'
            # Get the largest photo
            photo = max(message.photo, key=lambda p: p.file_size)
            file = await context.bot.get_file(photo.file_id)
            media_url = file.file_path
            content = f"{content}\n{media_url}" if content else media_url
        
        elif message.video:
            has_media = True
            media_type = 'video'
            file = await context.bot.get_file(message.video.file_id)
            media_url = file.file_path
            content = f"{content}\n{media_url}" if content else media_url
        
        elif message.document:
            has_media = True
            media_type = 'document'
            file = await context.bot.get_file(message.document.file_id)
            media_url = file.file_path
            content = f"{content}\n{media_url}" if content else media_url
        
        elif message.voice:
            has_media = True
            media_type = 'voice'
            file = await context.bot.get_file(message.voice.file_id)
            media_url = file.file_path
            content = f"{content}\n{media_url}" if content else media_url
        
        elif message.sticker:
            has_media = True
            media_type = 'sticker'
            content = f"[Sticker: {message.sticker.emoji or ''}] {content}"
        
        # Skip empty messages
        if not content.strip():
            return
        
        # Build author name
        author_name = "Unknown"
        if user:
            full_name = user.full_name
            if user.username:
                author_name = f"{full_name} (@{user.username})"
            else:
                author_name = full_name
        
        # Relay to Discord
        await self.relay.relay_telegram_to_discord(
            chat_id=chat.id,
            message_id=message.message_id,
            author_name=author_name,
            author_id=user.id if user else 0,
            content=content,
            chat_title=chat.title,
            reply_to_message_id=reply_to_id
        )
    
    async def send_message(
        self,
        chat_id: int,
        text: str,
        reply_to_message_id: int = None,
        parse_mode: str = None
    ) -> Optional[Message]:
        """
        Send a message to a Telegram chat.
        
        Args:
            chat_id: Target chat ID
            text: Message text
            reply_to_message_id: Optional message ID to reply to
            parse_mode: Optional parse mode (Markdown, HTML)
        
        Returns:
            The sent message, or None if failed
        """
        if not self.app:
            logger.error("Telegram bot not initialized")
            return None
        
        try:
            return await self.app.bot.send_message(
                chat_id=chat_id,
                text=text,
                reply_to_message_id=reply_to_message_id,
                parse_mode=parse_mode
            )
        except Exception as e:
            logger.error(f"Failed to send to Telegram: {e}")
            return None
    
    async def send_media(
        self,
        chat_id: int,
        media_type: str,
        file_id: str,
        caption: str = None,
        reply_to_message_id: int = None
    ) -> Optional[Message]:
        """Send media to a Telegram chat."""
        if not self.app:
            return None
        
        try:
            if media_type == 'photo':
                return await self.app.bot.send_photo(
                    chat_id=chat_id,
                    photo=file_id,
                    caption=caption,
                    reply_to_message_id=reply_to_message_id
                )
            elif media_type == 'video':
                return await self.app.bot.send_video(
                    chat_id=chat_id,
                    video=file_id,
                    caption=caption,
                    reply_to_message_id=reply_to_message_id
                )
            elif media_type == 'document':
                return await self.app.bot.send_document(
                    chat_id=chat_id,
                    document=file_id,
                    caption=caption,
                    reply_to_message_id=reply_to_message_id
                )
            elif media_type == 'voice':
                return await self.app.bot.send_voice(
                    chat_id=chat_id,
                    voice=file_id,
                    caption=caption,
                    reply_to_message_id=reply_to_message_id
                )
        except Exception as e:
            logger.error(f"Failed to send media to Telegram: {e}")
            return None
