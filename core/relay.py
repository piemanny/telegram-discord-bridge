"""
Core relay module for Telegram-Discord Bridge.
Handles message routing between Discord and Telegram.
"""

import asyncio
from dataclasses import dataclass
from typing import Optional, TYPE_CHECKING

from utils.logger import get_logger
from utils.formatter import format_discord_to_telegram, format_telegram_to_discord, parse_discord_mentions

if TYPE_CHECKING:
    from db.store import Database
    from bots.discord_bot import DiscordBot
    from bots.telegram_bot import TelegramBotBridge


logger = get_logger("relay")


@dataclass
class RelayContext:
    """Context for a relay operation."""
    bridge_name: str
    source_platform: str  # 'discord' or 'telegram'
    source_chat_id: int
    target_platform: str
    target_chat_id: int


class Relay:
    """Handles message relay between Discord and Telegram."""
    
    def __init__(self, db: "Database"):
        """
        Initialize the relay.
        
        Args:
            db: Database instance for storing messages and mappings
        """
        self.db = db
        self.discord_bot: Optional["DiscordBot"] = None
        self.telegram_bot: Optional["TelegramBotBridge"] = None
        self._lock = asyncio.Lock()
    
    def set_discord_bot(self, bot: "DiscordBot"):
        """Set the Discord bot instance."""
        self.discord_bot = bot
    
    def set_telegram_bot(self, bot: "TelegramBotBridge"):
        """Set the Telegram bot instance."""
        self.telegram_bot = bot
    
    async def relay_discord_to_telegram(
        self,
        channel_id: int,
        message_id: int,
        author_name: str,
        author_id: int,
        content: str,
        guild_name: str = None,
        channel_name: str = None,
        reply_to_message_id: int = None
    ):
        """
        Relay a message from Discord to Telegram.
        
        Args:
            channel_id: Discord channel ID
            message_id: Discord message ID
            author_name: Name of the message author
            author_id: Discord user ID
            content: Message content
            guild_name: Name of the guild (optional)
            channel_name: Name of the channel (optional)
            reply_to_message_id: ID of the message being replied to (optional)
        """
        # Find the Telegram chat mapped to this Discord channel
        mapping = await self.db.get_discord_mapping(channel_id)
        if not mapping:
            logger.debug(f"No Telegram mapping for Discord channel {channel_id}")
            return
        
        # Format message for Telegram
        formatted_content = parse_discord_mentions(content)
        telegram_text = format_discord_to_telegram(
            username=author_name,
            content=formatted_content,
            guild_name=guild_name,
            channel_name=channel_name
        )
        
        # Determine reply_to_message_id for Telegram
        reply_to_tg_id = None
        if reply_to_message_id:
            counterpart = await self.db.get_counterpart_message(
                platform='discord',
                platform_chat_id=channel_id,
                counterpart_platform='telegram',
                counterpart_chat_id=mapping.telegram_chat_id
            )
            if counterpart:
                reply_to_tg_id = counterpart.platform_message_id
        
        # Send to Telegram
        if self.telegram_bot:
            try:
                tg_message = await self.telegram_bot.send_message(
                    chat_id=mapping.telegram_chat_id,
                    text=telegram_text,
                    reply_to_message_id=reply_to_tg_id
                )
                
                # Store message mapping
                await self.db.store_message(
                    bridge_name=mapping.bridge_name,
                    platform='discord',
                    platform_message_id=message_id,
                    platform_chat_id=channel_id,
                    author_name=author_name,
                    author_id=author_id,
                    content=content[:500] if content else None,
                    counterpart_message_id=tg_message.message_id if tg_message else None,
                    counterpart_platform='telegram',
                    counterpart_chat_id=mapping.telegram_chat_id
                )
                
                logger.info(f"Relayed Discord message {message_id} -> Telegram chat {mapping.telegram_chat_id}")
                
            except Exception as e:
                logger.error(f"Failed to relay to Telegram: {e}")
        else:
            logger.warning("Telegram bot not connected")
    
    async def relay_telegram_to_discord(
        self,
        chat_id: int,
        message_id: int,
        author_name: str,
        author_id: int,
        content: str,
        chat_title: str = None,
        reply_to_message_id: int = None
    ):
        """
        Relay a message from Telegram to Discord.
        
        Args:
            chat_id: Telegram chat ID
            message_id: Telegram message ID
            author_name: Name of the message author
            author_id: Telegram user ID
            content: Message content
            chat_title: Title of the Telegram chat (optional)
            reply_to_message_id: ID of the message being replied to (optional)
        """
        # Find the Discord channel mapped to this Telegram chat
        mapping = await self.db.get_telegram_mapping(chat_id)
        if not mapping:
            logger.debug(f"No Discord mapping for Telegram chat {chat_id}")
            return
        
        # Format message for Discord
        discord_text = format_telegram_to_discord(
            username=author_name,
            content=content,
            chat_title=chat_title
        )
        
        # Determine reply_to_message_id for Discord
        reply_to_dc_id = None
        if reply_to_message_id:
            counterpart = await self.db.get_counterpart_message(
                platform='telegram',
                platform_chat_id=chat_id,
                counterpart_platform='discord',
                counterpart_chat_id=mapping.discord_channel_id
            )
            if counterpart:
                reply_to_dc_id = counterpart.platform_message_id
        
        # Send to Discord
        if self.discord_bot:
            try:
                dc_message = await self.discord_bot.send_message(
                    channel_id=mapping.discord_channel_id,
                    text=discord_text,
                    reply_to_message_id=reply_to_dc_id
                )
                
                # Store message mapping
                await self.db.store_message(
                    bridge_name=mapping.bridge_name,
                    platform='telegram',
                    platform_message_id=message_id,
                    platform_chat_id=chat_id,
                    author_name=author_name,
                    author_id=author_id,
                    content=content[:500] if content else None,
                    counterpart_message_id=dc_message.id if dc_message else None,
                    counterpart_platform='discord',
                    counterpart_chat_id=mapping.discord_channel_id
                )
                
                logger.info(f"Relayed Telegram message {message_id} -> Discord channel {mapping.discord_channel_id}")
                
            except Exception as e:
                logger.error(f"Failed to relay to Discord: {e}")
        else:
            logger.warning("Discord bot not connected")
    
    async def handle_link_request(
        self,
        bridge_name: str,
        discord_channel_id: int,
        discord_channel_name: str,
        code: str
    ) -> tuple[bool, str]:
        """
        Handle a /linkchat request from Discord.
        
        Args:
            bridge_name: Name of the bridge
            discord_channel_id: Discord channel ID where /linkchat was used
            discord_channel_name: Name of that channel
            code: The link code from /addchat
        
        Returns:
            Tuple of (success, message)
        """
        # Get the pending link request
        request = await self.db.get_link_request(code)
        if not request:
            return False, f"Invalid or expired code: {code}. Make sure to run /addchat in Telegram first."
        
        # Check if Discord channel is already mapped
        existing = await self.db.get_discord_mapping(discord_channel_id)
        if existing:
            # Remove old mapping
            await self.db.remove_mapping(discord_channel_id=discord_channel_id)
        
        # Check if Telegram chat is already mapped
        existing_tg = await self.db.get_telegram_mapping(request.telegram_chat_id)
        if existing_tg:
            # Remove old mapping
            await self.db.remove_mapping(telegram_chat_id=request.telegram_chat_id)
        
        # Create new mapping
        await self.db.add_chat_mapping(
            telegram_chat_id=request.telegram_chat_id,
            discord_channel_id=discord_channel_id,
            bridge_name=bridge_name,
            telegram_chat_title=request.telegram_chat_title,
            discord_channel_name=discord_channel_name
        )
        
        # Delete the link request
        await self.db.delete_link_request(code)
        
        tg_title = request.telegram_chat_title or f"Chat {request.telegram_chat_id}"
        return True, f"✅ Bridge established!\nTelegram: {tg_title}\nDiscord: #{discord_channel_name}"
    
    async def create_link_request(
        self,
        bridge_name: str,
        telegram_chat_id: int,
        telegram_chat_title: str = None
    ) -> tuple[str, int]:
        """
        Create a link request for /addchat flow.
        
        Returns:
            Tuple of (code, expires_in_minutes)
        """
        request = await self.db.create_link_request(
            bridge_name=bridge_name,
            telegram_chat_id=telegram_chat_id,
            telegram_chat_title=telegram_chat_title
        )
        return request.code, 10  # 10 minute expiry
