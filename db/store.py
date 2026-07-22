"""
Database store for Telegram-Discord Bridge.
Handles all SQLite operations for mappings, messages, and settings.
"""

import asyncio
import secrets
import sqlite3
from contextlib import contextmanager
from dataclasses import dataclass
from datetime import datetime, timedelta
from pathlib import Path
from typing import Optional

import aiosqlite


@dataclass
class ChatMapping:
    """Represents a Telegram chat <-> Discord channel mapping."""
    id: int
    telegram_chat_id: int
    discord_channel_id: int
    bridge_name: str
    telegram_chat_title: Optional[str]
    discord_channel_name: Optional[str]
    is_active: bool
    created_at: datetime
    updated_at: datetime


@dataclass
class MessageRecord:
    """Represents a stored message for cross-platform threading."""
    id: int
    bridge_name: str
    platform: str
    platform_message_id: int
    platform_chat_id: int
    counterpart_message_id: Optional[int]
    counterpart_platform: Optional[str]
    counterpart_chat_id: Optional[int]
    author_name: str
    author_id: Optional[int]
    content: Optional[str]
    has_media: bool
    media_type: Optional[str]
    created_at: datetime


@dataclass
class LinkRequest:
    """Represents a pending link request from /addchat."""
    id: int
    bridge_name: str
    telegram_chat_id: int
    telegram_chat_title: Optional[str]
    code: str
    expires_at: datetime
    created_at: datetime


class Database:
    """Main database class for the bridge."""

    def __init__(self, db_path: str = "./db/bridge.db"):
        self.db_path = Path(db_path)
        self.db_path.parent.mkdir(parents=True, exist_ok=True)
        self._conn: Optional[aiosqlite.Connection] = None
        self._lock = asyncio.Lock()

    async def initialize(self):
        """Initialize the database, creating tables if needed."""
        async with self._lock:
            self._conn = await aiosqlite.connect(str(self.db_path))
            self._conn.row_factory = aiosqlite.Row
            
            # Create tables from schema
            schema_path = Path(__file__).parent / "schema.sql"
            with open(schema_path, 'r') as f:
                schema = f.read()
            
            await self._conn.executescript(schema)
            await self._conn.commit()

    async def close(self):
        """Close the database connection."""
        if self._conn:
            await self._conn.close()
            self._conn = None

    # ============ Chat Mappings ============

    async def add_chat_mapping(
        self,
        telegram_chat_id: int,
        discord_channel_id: int,
        bridge_name: str = "default",
        telegram_chat_title: Optional[str] = None,
        discord_channel_name: Optional[str] = None
    ) -> ChatMapping:
        """Add a new chat mapping."""
        async with self._lock:
            cursor = await self._conn.execute("""
                INSERT INTO chat_mappings 
                (telegram_chat_id, discord_channel_id, bridge_name, 
                 telegram_chat_title, discord_channel_name)
                VALUES (?, ?, ?, ?, ?)
                ON CONFLICT(telegram_chat_id) DO UPDATE SET
                    discord_channel_id = excluded.discord_channel_id,
                    bridge_name = excluded.bridge_name,
                    telegram_chat_title = excluded.telegram_chat_title,
                    discord_channel_name = excluded.discord_channel_name,
                    updated_at = CURRENT_TIMESTAMP,
                    is_active = 1
            """, (telegram_chat_id, discord_channel_id, bridge_name, 
                  telegram_chat_title, discord_channel_name))
            await self._conn.commit()
            
            # Fetch and return the mapping
            row = await self._conn.execute_fetchone(
                "SELECT * FROM chat_mappings WHERE telegram_chat_id = ?",
                (telegram_chat_id,)
            )
            return self._row_to_chat_mapping(row)

    async def get_telegram_mapping(self, telegram_chat_id: int) -> Optional[ChatMapping]:
        """Get mapping by Telegram chat ID."""
        row = await self._conn.execute_fetchone(
            "SELECT * FROM chat_mappings WHERE telegram_chat_id = ? AND is_active = 1",
            (telegram_chat_id,)
        )
        return self._row_to_chat_mapping(row) if row else None

    async def get_discord_mapping(self, discord_channel_id: int) -> Optional[ChatMapping]:
        """Get mapping by Discord channel ID."""
        row = await self._conn.execute_fetchone(
            "SELECT * FROM chat_mappings WHERE discord_channel_id = ? AND is_active = 1",
            (discord_channel_id,)
        )
        return self._row_to_chat_mapping(row) if row else None

    async def remove_mapping(self, telegram_chat_id: int = None, 
                           discord_channel_id: int = None):
        """Remove a mapping by either chat ID or channel ID."""
        if telegram_chat_id:
            await self._conn.execute(
                "UPDATE chat_mappings SET is_active = 0 WHERE telegram_chat_id = ?",
                (telegram_chat_id,)
            )
        elif discord_channel_id:
            await self._conn.execute(
                "UPDATE chat_mappings SET is_active = 0 WHERE discord_channel_id = ?",
                (discord_channel_id,)
            )
        await self._conn.commit()

    async def get_all_mappings(self, bridge_name: str = "default") -> list[ChatMapping]:
        """Get all active mappings for a bridge."""
        rows = await self._conn.execute_fetchall(
            "SELECT * FROM chat_mappings WHERE bridge_name = ? AND is_active = 1",
            (bridge_name,)
        )
        return [self._row_to_chat_mapping(row) for row in rows]

    # ============ Messages ============

    async def store_message(
        self,
        bridge_name: str,
        platform: str,
        platform_message_id: int,
        platform_chat_id: int,
        author_name: str,
        author_id: Optional[int] = None,
        content: Optional[str] = None,
        has_media: bool = False,
        media_type: Optional[str] = None,
        counterpart_message_id: Optional[int] = None,
        counterpart_platform: Optional[str] = None,
        counterpart_chat_id: Optional[int] = None
    ) -> MessageRecord:
        """Store a message for threading."""
        cursor = await self._conn.execute("""
            INSERT INTO messages 
            (bridge_name, platform, platform_message_id, platform_chat_id,
             author_name, author_id, content, has_media, media_type,
             counterpart_message_id, counterpart_platform, counterpart_chat_id)
            VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
        """, (bridge_name, platform, platform_message_id, platform_chat_id,
              author_name, author_id, content, has_media, media_type,
              counterpart_message_id, counterpart_platform, counterpart_chat_id))
        await self._conn.commit()
        
        row = await self._conn.execute_fetchone(
            "SELECT * FROM messages WHERE id = ?", (cursor.lastrowid,)
        )
        return self._row_to_message_record(row)

    async def get_counterpart_message(
        self,
        platform: str,
        platform_chat_id: int,
        counterpart_platform: str,
        counterpart_chat_id: int
    ) -> Optional[MessageRecord]:
        """Find counterpart message for reply threading."""
        row = await self._conn.execute_fetchone("""
            SELECT * FROM messages 
            WHERE platform = ? AND platform_chat_id = ?
            AND counterpart_platform = ? AND counterpart_chat_id = ?
            ORDER BY created_at DESC LIMIT 1
        """, (platform, platform_chat_id, counterpart_platform, counterpart_chat_id))
        return self._row_to_message_record(row) if row else None

    async def get_recent_messages(
        self,
        platform_chat_id: int,
        platform: str,
        limit: int = 50
    ) -> list[MessageRecord]:
        """Get recent messages for a chat."""
        rows = await self._conn.execute_fetchall("""
            SELECT * FROM messages 
            WHERE platform_chat_id = ? AND platform = ?
            ORDER BY created_at DESC LIMIT ?
        """, (platform_chat_id, platform, limit))
        return [self._row_to_message_record(row) for row in rows]

    # ============ Link Requests ============

    async def create_link_request(
        self,
        bridge_name: str,
        telegram_chat_id: int,
        telegram_chat_title: Optional[str] = None,
        expiry_minutes: int = 10
    ) -> LinkRequest:
        """Create a new link request with a unique code."""
        code = secrets.token_urlsafe(8)[:12]  # 12-char code
        expires_at = datetime.now() + timedelta(minutes=expiry_minutes)
        
        cursor = await self._conn.execute("""
            INSERT INTO link_requests 
            (bridge_name, telegram_chat_id, telegram_chat_title, code, expires_at)
            VALUES (?, ?, ?, ?, ?)
        """, (bridge_name, telegram_chat_id, telegram_chat_title, code, expires_at))
        await self._conn.commit()
        
        row = await self._conn.execute_fetchone(
            "SELECT * FROM link_requests WHERE id = ?", (cursor.lastrowid,)
        )
        return self._row_to_link_request(row)

    async def get_link_request(self, code: str) -> Optional[LinkRequest]:
        """Get a link request by code if not expired."""
        row = await self._conn.execute_fetchone("""
            SELECT * FROM link_requests 
            WHERE code = ? AND expires_at > ?
        """, (code, datetime.now()))
        return self._row_to_link_request(row) if row else None

    async def delete_link_request(self, code: str):
        """Delete a link request (after use or expiry)."""
        await self._conn.execute("DELETE FROM link_requests WHERE code = ?", (code,))
        await self._conn.commit()

    async def cleanup_expired_requests(self):
        """Remove expired link requests."""
        await self._conn.execute(
            "DELETE FROM link_requests WHERE expires_at < ?",
            (datetime.now(),)
        )
        await self._conn.commit()

    # ============ Settings ============

    async def get_setting(self, key: str) -> Optional[str]:
        """Get a setting value."""
        row = await self._conn.execute_fetchone(
            "SELECT value FROM settings WHERE key = ?", (key,)
        )
        return row['value'] if row else None

    async def set_setting(self, key: str, value: str):
        """Set a setting value."""
        await self._conn.execute("""
            INSERT INTO settings (key, value) VALUES (?, ?)
            ON CONFLICT(key) DO UPDATE SET value = excluded.value,
                updated_at = CURRENT_TIMESTAMP
        """, (key, value))
        await self._conn.commit()

    # ============ Helpers ============

    def _row_to_chat_mapping(self, row) -> ChatMapping:
        return ChatMapping(
            id=row['id'],
            telegram_chat_id=row['telegram_chat_id'],
            discord_channel_id=row['discord_channel_id'],
            bridge_name=row['bridge_name'],
            telegram_chat_title=row['telegram_chat_title'],
            discord_channel_name=row['discord_channel_name'],
            is_active=bool(row['is_active']),
            created_at=datetime.fromisoformat(row['created_at']),
            updated_at=datetime.fromisoformat(row['updated_at'])
        )

    def _row_to_message_record(self, row) -> MessageRecord:
        return MessageRecord(
            id=row['id'],
            bridge_name=row['bridge_name'],
            platform=row['platform'],
            platform_message_id=row['platform_message_id'],
            platform_chat_id=row['platform_chat_id'],
            counterpart_message_id=row['counterpart_message_id'],
            counterpart_platform=row['counterpart_platform'],
            counterpart_chat_id=row['counterpart_chat_id'],
            author_name=row['author_name'],
            author_id=row['author_id'],
            content=row['content'],
            has_media=bool(row['has_media']),
            media_type=row['media_type'],
            created_at=datetime.fromisoformat(row['created_at'])
        )

    def _row_to_link_request(self, row) -> LinkRequest:
        return LinkRequest(
            id=row['id'],
            bridge_name=row['bridge_name'],
            telegram_chat_id=row['telegram_chat_id'],
            telegram_chat_title=row['telegram_chat_title'],
            code=row['code'],
            expires_at=datetime.fromisoformat(row['expires_at']),
            created_at=datetime.fromisoformat(row['created_at'])
        )
