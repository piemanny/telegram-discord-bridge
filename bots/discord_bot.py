"""
Discord bot for Telegram-Discord Bridge.
Listens for messages in Discord and relays them to Telegram.
"""

import discord
from typing import Optional

from utils.logger import get_logger
from core.relay import Relay
from core.channel_manager import ChannelManager

logger = get_logger("discord")


class DiscordBot(discord.Client):
    """Discord bot that relays messages to Telegram."""
    
    def __init__(self, token: str, relay: Relay, channel_manager: ChannelManager):
        """
        Initialize the Discord bot.
        
        Args:
            token: Discord bot token
            relay: Relay instance for message routing
            channel_manager: ChannelManager for creating channels
        """
        intents = discord.Intents.default()
        intents.message_content = True
        intents.guilds = True
        
        super().__init__(intents=intents)
        
        self.token = token
        self.relay = relay
        self.relay.set_discord_bot(self)
        self.channel_manager = channel_manager
        self.tree = discord.app_commands.CommandTree(self)
        
        # Commands will be registered in setup_hook
        self._setup_commands()
    
    def _setup_commands(self):
        """Set up Discord slash commands."""
        
        @self.tree.command(name="linkchat", description="Link this Discord channel to a Telegram chat")
        async def linkchat(interaction: discord.Interaction, code: str):
            """Handle /linkchat command to establish a bridge."""
            # Check permissions
            if not interaction.user.guild_permissions.manage_channels:
                await interaction.response.send_message(
                    "❌ You need 'Manage Channels' permission to link chats.",
                    ephemeral=True
                )
                return
            
            # Defer response (may take a moment)
            await interaction.response.defer(ephemeral=True)
            
            # Get channel info
            channel = interaction.channel
            if not channel:
                await interaction.followup.send("❌ Could not determine channel.", ephemeral=True)
                return
            
            # Handle the link
            success, message = await self.relay.handle_link_request(
                bridge_name="default",
                discord_channel_id=channel.id,
                discord_channel_name=channel.name,
                code=code
            )
            
            if success:
                await interaction.followup.send(f"✅ {message}", ephemeral=True)
            else:
                await interaction.followup.send(f"❌ {message}", ephemeral=True)
        
        @self.tree.command(name="unlink", description="Unlink this Discord channel from Telegram")
        async def unlink(interaction: discord.Interaction):
            """Handle /unlink command."""
            if not interaction.user.guild_permissions.manage_channels:
                await interaction.response.send_message(
                    "❌ You need 'Manage Channels' permission to unlink chats.",
                    ephemeral=True
                )
                return
            
            await interaction.response.defer(ephemeral=True)
            
            channel = interaction.channel
            if not channel:
                await interaction.followup.send("❌ Could not determine channel.", ephemeral=True)
                return
            
            mapping = await self.relay.db.get_discord_mapping(channel.id)
            if not mapping:
                await interaction.followup.send("❌ This channel is not linked to any Telegram chat.", ephemeral=True)
                return
            
            await self.relay.db.remove_mapping(discord_channel_id=channel.id)
            
            tg_title = mapping.telegram_chat_title or f"Chat {mapping.telegram_chat_id}"
            await interaction.followup.send(
                f"✅ Unlinked #{channel.name} from {tg_title}",
                ephemeral=True
            )
        
        @self.tree.command(name="bridges", description="List all active chat bridges")
        async def bridges(interaction: discord.Interaction):
            """List all active mappings."""
            await interaction.response.defer(ephemeral=True)
            
            mappings = await self.relay.db.get_all_mappings("default")
            
            if not mappings:
                await interaction.followup.send("No active bridges.", ephemeral=True)
                return
            
            lines = ["**Active Bridges:**\n"]
            for m in mappings:
                tg_name = m.telegram_chat_title or f"Chat {m.telegram_chat_id}"
                dc_name = m.discord_channel_name or f"Channel {m.discord_channel_id}"
                lines.append(f"• {tg_name} ↔ #{dc_name}")
            
            await interaction.followup.send("\n".join(lines), ephemeral=True)
        
        @linkchat.error
        @unlink.error
        @bridges.error
        async def command_error(interaction: discord.Interaction, error: discord.app_commands.AppCommandError):
            """Handle command errors."""
            logger.error(f"Command error: {error}")
            try:
                await interaction.response.send_message(
                    f"❌ An error occurred: {str(error)[:100]}",
                    ephemeral=True
                )
            except:
                pass
    
    async def setup_hook(self):
        """Called when the bot is ready."""
        logger.info("Syncing Discord commands...")
        self.tree.copy_global_to(guild=discord.Object(id=interaction.guild_id) if False else None)  # Global commands
        await self.tree.sync()
        logger.info("Discord bot ready")
    
    async def on_ready(self):
        """Called when the bot connects to Discord."""
        logger.info(f"Discord connected as {self.user} ({self.user.id})")
        await self.channel_manager.initialize()
    
    async def on_message(self, message: discord.Message):
        """
        Handle incoming Discord messages.
        
        Skip:
        - Messages from bots (unless we want to relay bot messages)
        - System messages
        - Messages not in guilds (DMs)
        """
        # Skip if from a bot (you can change this to allow bot messages)
        if message.author.bot:
            return
        
        # Skip system messages
        if message.type != discord.MessageType.default:
            return
        
        # Skip if not in a guild
        if not message.guild:
            return
        
        # Get the channel mapping
        mapping = await self.relay.db.get_discord_mapping(message.channel.id)
        if not mapping:
            logger.debug(f"No mapping for channel {message.channel.id}, ignoring message")
            return
        
        # Get reply info if this is a reply
        reply_to_id = None
        if message.reference and message.reference.message_id:
            reply_to_id = message.reference.message_id
        
        # Extract content
        content = message.content or ""
        
        # Handle embeds as content
        if message.embeds:
            for embed in message.embeds:
                if embed.description:
                    content += f"\n{embed.description}"
                if embed.title:
                    content = f"**{embed.title}**\n{content}"
        
        # Handle attachments
        has_media = bool(message.attachments)
        media_urls = [att.url for att in message.attachments]
        
        if media_urls:
            content = f"{content}\n{' '.join(media_urls)}"
        
        # Skip empty messages
        if not content.strip():
            return
        
        # Relay to Telegram
        await self.relay.relay_discord_to_telegram(
            channel_id=message.channel.id,
            message_id=message.id,
            author_name=message.author.display_name or message.author.global_name or message.author.name,
            author_id=message.author.id,
            content=content,
            guild_name=message.guild.name,
            channel_name=message.channel.name,
            reply_to_message_id=reply_to_id
        )
    
    async def send_message(
        self,
        channel_id: int,
        text: str,
        reply_to_message_id: int = None
    ) -> Optional[discord.Message]:
        """
        Send a message to a Discord channel.
        
        Args:
            channel_id: Target channel ID
            text: Message text
            reply_to_message_id: Optional message ID to reply to
        
        Returns:
            The sent message, or None if failed
        """
        try:
            channel = await self.fetch_channel(channel_id)
            
            # Build reference if reply
            reference = None
            if reply_to_message_id:
                reference = discord.MessageReference(
                    message_id=reply_to_message_id,
                    channel_id=channel_id,
                    fail_if_not_exists=False
                )
            
            # Send
            return await channel.send(
                text,
                reference=reference,
                allowed_mentions=discord.AllowedMentions.none()  # Prevent accidental pings
            )
            
        except discord.NotFound:
            logger.error(f"Channel {channel_id} not found")
            return None
        except discord.Forbidden:
            logger.error(f"Cannot send to channel {channel_id}: Forbidden")
            return None
        except discord.HTTPException as e:
            logger.error(f"Failed to send to Discord: {e}")
            return None
    
    def run(self):
        """Start the Discord bot."""
        logger.info("Starting Discord bot...")
        super().run(self.token, reconnect=True)
