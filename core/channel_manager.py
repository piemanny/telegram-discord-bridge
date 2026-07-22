"""
Discord channel manager for Telegram-Discord Bridge.
Handles automatic creation of Discord channels when new Telegram chats are linked.
"""

import discord
from typing import Optional
from utils.logger import get_logger

logger = get_logger("channel_manager")


class ChannelManager:
    """Manages Discord channel creation and naming."""
    
    def __init__(self, discord_client: discord.Client, category_id: Optional[str] = None):
        """
        Initialize the channel manager.
        
        Args:
            discord_client: The discord.py client instance
            category_id: Optional Discord category ID to create channels under
        """
        self.client = discord_client
        self.category_id = int(category_id) if category_id else None
        self._category = None
    
    async def initialize(self):
        """Initialize the category if set."""
        if self.category_id:
            try:
                self._category = await self.client.fetch_channel(self.category_id)
                logger.info(f"Using category: {self._category.name} ({self.category_id})")
            except discord.NotFound:
                logger.warning(f"Category {self.category_id} not found, channels will be created at root")
                self.category_id = None
            except discord.Forbidden:
                logger.warning(f"No access to category {self.category_id}")
                self.category_id = None
    
    async def create_channel(
        self,
        guild: discord.Guild,
        name: str,
        topic: str = None
    ) -> Optional[discord.TextChannel]:
        """
        Create a new text channel for a Telegram chat.
        
        Args:
            guild: The Discord guild to create the channel in
            name: Base name for the channel (will be sanitized)
            topic: Optional topic/description
        
        Returns:
            The created channel, or None if creation failed
        """
        # Sanitize channel name
        safe_name = self._sanitize_channel_name(name)
        
        # Check if channel already exists
        existing = discord.utils.get(guild.text_channels, name=safe_name)
        if existing:
            logger.info(f"Channel already exists: {safe_name}")
            return existing
        
        try:
            # Create channel
            overwrites = {
                guild.default_role: discord.PermissionOverwrite(
                    read_messages=True,
                    send_messages=True,
                    view_channel=True,
                ),
                guild.me: discord.PermissionOverwrite(
                    read_messages=True,
                    send_messages=True,
                    manage_channels=True,
                    view_channel=True,
                ),
            }
            
            channel = await guild.create_text_channel(
                name=safe_name,
                topic=topic,
                category=self._category,
                overwrites=overwrites,
                reason="Telegram-Discord Bridge: New chat linked"
            )
            
            logger.info(f"Created channel: {channel.name} ({channel.id})")
            return channel
            
        except discord.Forbidden:
            logger.error(f"Missing permissions to create channel: {safe_name}")
            return None
        except discord.HTTPException as e:
            logger.error(f"Failed to create channel {safe_name}: {e}")
            return None
    
    async def delete_channel(self, channel_id: int) -> bool:
        """
        Delete a Discord channel.
        
        Args:
            channel_id: The channel ID to delete
        
        Returns:
            True if deleted, False otherwise
        """
        try:
            channel = await self.client.fetch_channel(channel_id)
            await channel.delete(reason="Telegram-Discord Bridge: Chat unlinked")
            logger.info(f"Deleted channel: {channel.name} ({channel_id})")
            return True
        except discord.NotFound:
            logger.warning(f"Channel not found for deletion: {channel_id}")
            return False
        except discord.Forbidden:
            logger.error(f"Missing permissions to delete channel: {channel_id}")
            return False
        except discord.HTTPException as e:
            logger.error(f"Failed to delete channel {channel_id}: {e}")
            return False
    
    def _sanitize_channel_name(self, name: str) -> str:
        """
        Convert a Telegram chat name to a valid Discord channel name.
        
        Discord channel names:
        - 2-100 characters
        - Lowercase letters, numbers, hyphens, underscores
        - No spaces
        """
        if not name:
            return "telegram-chat"
        
        # Convert to lowercase
        safe = name.lower().strip()
        
        # Replace spaces with hyphens
        safe = safe.replace(' ', '-')
        
        # Remove invalid characters (keep only alphanumeric, hyphens, underscores)
        safe = ''.join(c for c in safe if c.isalnum() or c in '-_')
        
        # Collapse multiple hyphens/underscores
        while '--' in safe:
            safe = safe.replace('--', '-')
        while '__' in safe:
            safe = safe.replace('__', '_')
        
        # Truncate if too long
        if len(safe) > 100:
            safe = safe[:100]
        
        # Ensure minimum length
        if len(safe) < 2:
            safe = "tg-chat"
        
        return safe
    
    async def get_or_create_channel(
        self,
        guild: discord.Guild,
        telegram_chat_title: str,
        telegram_chat_id: int,
        topic: str = None
    ) -> Optional[discord.TextChannel]:
        """
        Get existing channel or create new one for a Telegram chat.
        
        Args:
            guild: The Discord guild
            telegram_chat_title: Title of the Telegram chat
            telegram_chat_id: Telegram chat ID (used to generate unique name if needed)
            topic: Optional channel topic
        
        Returns:
            The channel (existing or newly created)
        """
        base_name = self._sanitize_channel_name(telegram_chat_title)
        
        # Try to find existing channel with this name
        existing = discord.utils.get(guild.text_channels, name=base_name)
        if existing:
            return existing
        
        # Create with base name
        channel = await self.create_channel(guild, base_name, topic)
        if channel:
            return channel
        
        # If that failed, try with chat ID appended
        safe_name = f"{base_name}-{telegram_chat_id}"
        return await self.create_channel(guild, safe_name, topic)
