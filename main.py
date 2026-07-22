#!/usr/bin/env python3
"""
Telegram-Discord Bridge
A two-way bridge for relaying messages between Telegram and Discord.

Usage:
    python main.py
    python main.py --env .env
"""

import argparse
import asyncio
import signal
import sys
from pathlib import Path

from settings import BridgeConfig
from db.store import Database
from core.relay import Relay
from core.channel_manager import ChannelManager
from bots.discord_bot import DiscordBot
from bots.telegram_bot import TelegramBotBridge
from utils.logger import setup_logger, get_logger


class Bridge:
    """Main bridge application."""
    
    def __init__(self, config: BridgeConfig):
        self.config = config
        self.logger = get_logger("main")
        self.db = Database(config.database_path)
        self.relay = Relay(self.db)
        self.channel_manager = ChannelManager(None, config.discord_category_id)
        self.discord_bot: DiscordBot = None
        self.telegram_bot: TelegramBotBridge = None
        self._running = False
    
    async def initialize(self):
        """Initialize all components."""
        self.logger.info("Initializing bridge...")
        
        # Initialize database
        await self.db.initialize()
        self.logger.info("Database initialized")
        
        # Store tokens in database
        if self.config.discord_bot_token:
            await self.db.set_setting("discord_bot_token", self.config.discord_bot_token)
        if self.config.telegram_bot_token:
            await self.db.set_setting("telegram_bot_token", self.config.telegram_bot_token)
        
        # Initialize channel manager with Discord client placeholder
        # (Discord client needs to be created first)
        
        # Create bots
        self.discord_bot = DiscordBot(
            token=self.config.discord_bot_token,
            relay=self.relay,
            channel_manager=self.channel_manager
        )
        
        self.telegram_bot = TelegramBotBridge(
            token=self.config.telegram_bot_token,
            relay=self.relay
        )
        
        # Update channel manager with Discord client
        self.channel_manager.client = self.discord_bot
        
        await self.telegram_bot.initialize()
        
        self.logger.info("Bridge initialized")
    
    async def start(self):
        """Start the bridge."""
        self._running = True
        self.logger.info("Starting bridge...")
        
        # Start Discord bot in background
        discord_task = asyncio.create_task(self._run_discord())
        
        # Start Telegram bot
        await self.telegram_bot.start()
        
        # Wait for both
        await asyncio.gather(discord_task, return_exceptions=True)
    
    async def _run_discord(self):
        """Run the Discord bot."""
        try:
            await self.discord_bot.start()
        except Exception as e:
            self.logger.error(f"Discord bot error: {e}")
            raise
    
    async def stop(self):
        """Stop the bridge gracefully."""
        if not self._running:
            return
        
        self.logger.info("Stopping bridge...")
        self._running = False
        
        # Stop Telegram bot
        await self.telegram_bot.stop()
        
        # Close Discord (if we control it)
        if self.discord_bot:
            await self.discord_bot.close()
        
        # Close database
        await self.db.close()
        
        self.logger.info("Bridge stopped")
    
    async def run_until_shutdown(self):
        """Run until interrupted."""
        try:
            await self.start()
        except KeyboardInterrupt:
            self.logger.info("Received interrupt signal")
        finally:
            await self.stop()


async def main():
    """Main entry point."""
    parser = argparse.ArgumentParser(description="Telegram-Discord Bridge")
    parser.add_argument(
        "--env",
        type=str,
        default=".env",
        help="Path to .env file (default: .env)"
    )
    args = parser.parse_args()
    
    # Load configuration
    config = BridgeConfig.load(args.env)
    
    # Setup logging
    setup_logger("bridge", config.log_level)
    logger = get_logger("main")
    
    # Validate configuration
    errors = config.validate()
    if errors:
        logger.error("Configuration errors:")
        for error in errors:
            logger.error(f"  - {error}")
        sys.exit(1)
    
    logger.info(f"Loaded config: {config}")
    
    # Create and run bridge
    bridge = Bridge(config)
    
    # Handle signals
    loop = asyncio.get_event_loop()
    for sig in (signal.SIGTERM, signal.SIGINT):
        loop.add_signal_handler(sig, lambda: asyncio.create_task(bridge.stop()))
    
    await bridge.run_until_shutdown()


if __name__ == "__main__":
    asyncio.run(main())
