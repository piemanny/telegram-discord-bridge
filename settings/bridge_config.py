"""
Configuration loader for Telegram-Discord Bridge.
Loads settings from environment variables with fallback to .env file.
"""

import os
from dataclasses import dataclass
from pathlib import Path
from dotenv import load_dotenv


@dataclass
class BridgeConfig:
    """Main configuration class for the bridge."""
    
    # Discord
    discord_bot_token: str
    
    # Telegram
    telegram_bot_token: str
    
    # Bridge settings
    bridge_name: str = "default"
    discord_category_id: str = ""
    
    # Logging
    log_level: str = "INFO"
    
    # Limits
    max_message_length: int = 2000
    
    # Paths
    database_path: str = "./db/bridge.db"
    
    @classmethod
    def load(cls, env_file: str = ".env") -> "BridgeConfig":
        """Load configuration from environment or .env file."""
        # Try to load from .env file if it exists
        env_path = Path(env_file)
        if env_path.exists():
            load_dotenv(env_path)
        
        return cls(
            discord_bot_token=os.getenv("DISCORD_BOT_TOKEN", ""),
            telegram_bot_token=os.getenv("TELEGRAM_BOT_TOKEN", ""),
            bridge_name=os.getenv("BRIDGE_NAME", "default"),
            discord_category_id=os.getenv("DISCORD_CATEGORY_ID", ""),
            log_level=os.getenv("LOG_LEVEL", "INFO"),
            max_message_length=int(os.getenv("MAX_MESSAGE_LENGTH", "2000")),
            database_path=os.getenv("DATABASE_PATH", "./db/bridge.db"),
        )
    
    def validate(self) -> list[str]:
        """Validate configuration, returning list of errors."""
        errors = []
        
        if not self.discord_bot_token:
            errors.append("DISCORD_BOT_TOKEN is required")
        elif len(self.discord_bot_token) < 50:
            errors.append("DISCORD_BOT_TOKEN appears invalid (too short)")
            
        if not self.telegram_bot_token:
            errors.append("TELEGRAM_BOT_TOKEN is required")
        elif ":" not in self.telegram_bot_token:
            errors.append("TELEGRAM_BOT_TOKEN appears invalid (missing colon)")
            
        if self.discord_category_id:
            try:
                int(self.discord_category_id)
            except ValueError:
                errors.append("DISCORD_CATEGORY_ID must be a valid integer")
                
        return errors
    
    def __repr__(self) -> str:
        """Safe string representation (no tokens)."""
        return (
            f"BridgeConfig("
            f"bridge_name={self.bridge_name!r}, "
            f"discord_bot_token={'***' if self.discord_bot_token else 'MISSING'}, "
            f"telegram_bot_token={'***' if self.telegram_bot_token else 'MISSING'}, "
            f"log_level={self.log_level!r})"
        )
