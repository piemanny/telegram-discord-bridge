"""
Message formatting utilities for Telegram-Discord Bridge.
"""

import re
from dataclasses import dataclass
from typing import Optional


@dataclass
class FormattedMessage:
    """A formatted message ready for sending."""
    text: str
    reply_to_id: Optional[int] = None
    has_media: bool = False
    media_type: Optional[str] = None
    media_url: Optional[str] = None


def format_discord_to_telegram(
    username: str,
    content: str,
    guild_name: Optional[str] = None,
    channel_name: Optional[str] = None,
    is_reply: bool = False
) -> str:
    """
    Format a Discord message for sending to Telegram.
    
    Args:
        username: Display name of the Discord user
        content: Message content
        guild_name: Name of the Discord server (optional)
        channel_name: Name of the Discord channel (optional)
        is_reply: Whether this is a reply (adds indicator)
    
    Returns:
        Formatted message string for Telegram
    """
    # Build header with sender info
    header_parts = []
    
    if guild_name and channel_name:
        header_parts.append(f"[{guild_name}#{channel_name}]")
    elif channel_name:
        header_parts.append(f"[{channel_name}]")
    
    header_parts.append(f"{username}:")
    
    header = " ".join(header_parts)
    
    # Build final message
    lines = content.strip().split('\n')
    if len(lines) == 1 and len(content) < 1000:
        # Single short message - inline format
        return f"{header} {content}"
    else:
        # Multi-line or long message - block format
        return f"{header}\n{content}"


def format_telegram_to_discord(
    username: str,
    content: str,
    chat_title: Optional[str] = None,
    is_reply: bool = False
) -> str:
    """
    Format a Telegram message for sending to Discord.
    
    Args:
        username: Name of the Telegram user
        content: Message content
        chat_title: Name of the Telegram group/channel (optional)
        is_reply: Whether this is a reply (adds indicator)
    
    Returns:
        Formatted message string for Discord
    """
    # Build header
    if chat_title:
        header = f"[{chat_title}] {username}:"
    else:
        header = f"{username}:"
    
    # Handle content
    if not content:
        return header
    
    return f"{header}\n{content}"


def escape_markdown_v2(text: str) -> str:
    """
    Escape special characters for Telegram MarkdownV2.
    See: https://core.telegram.org/bots/api#markdownv2-style
    """
    # Characters that need to be escaped in MarkdownV2
    escape_chars = ['_', '*', '[', ']', '(', ')', '~', '`', '>', '#', '+', '-', '=', '|', '{', '}', '.', '!']
    
    result = text
    for char in escape_chars:
        result = result.replace(char, f"\\{char}")
    
    return result


def parse_discord_mentions(content: str) -> str:
    """
    Parse Discord @mentions and convert to Telegram-friendly format.
    Discord mentions like <@123456> become @username
    Discord mentions like <#123456> become #channel-name
    Discord mentions like <@&123456> become @role-name
    """
    # Convert user mentions <@123456> to @username format
    # Note: We can't resolve the actual username without an API call,
    # so we keep it as a reference
    content = re.sub(r'<@!?(\d+)>', r'@\1', content)
    
    # Convert channel mentions <#123456> to #channel-name format
    content = re.sub(r'<#(\d+)>', r'#\1', content)
    
    # Convert role mentions <@&123456> to @role-name format
    content = re.sub(r'<@&(\d+)>', r'@\1', content)
    
    # Convert emoji format <:name:id> to just the emoji or name
    content = re.sub(r'<a?:(\w+):(\d+)>', r':\1:', content)
    
    return content


def truncate_message(text: str, max_length: int = 2000) -> str:
    """Truncate a message to maximum length, adding ellipsis."""
    if len(text) <= max_length:
        return text
    
    # Find a good break point (end of line or sentence)
    truncated = text[:max_length - 3]
    last_newline = truncated.rfind('\n')
    last_period = truncated.rfind('. ')
    
    if last_newline > max_length * 0.7:
        break_point = last_newline
    elif last_period > max_length * 0.7:
        break_point = last_period + 1
    else:
        break_point = max_length - 3
    
    return text[:break_point] + "..."


def detect_media_type(content: str, attachments: list = None) -> tuple[bool, Optional[str]]:
    """
    Detect if a message contains media.
    
    Returns:
        Tuple of (has_media, media_type)
    """
    # Check content for media indicators
    url_pattern = re.compile(r'https?://[^\s]+')
    urls = url_pattern.findall(content)
    
    # Common image/video/audio extensions
    media_extensions = ['.jpg', '.jpeg', '.png', '.gif', '.webp', '.mp4', '.mov', '.webm', '.mp3', '.ogg', '.wav']
    
    for url in urls:
        lower_url = url.lower()
        for ext in media_extensions:
            if ext in lower_url:
                if ext in ['.jpg', '.jpeg', '.png', '.gif', '.webp']:
                    return True, 'photo'
                elif ext in ['.mp4', '.mov', '.webm']:
                    return True, 'video'
                elif ext in ['.mp3', '.ogg', '.wav']:
                    return True, 'audio'
    
    # Check attachments if provided
    if attachments:
        for att in attachments:
            if hasattr(att, 'url'):
                return True, 'document'  # Generic document
    
    return False, None
