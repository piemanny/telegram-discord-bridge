-- Telegram-Discord Bridge Database Schema

-- Maps Telegram chats to Discord channels
CREATE TABLE IF NOT EXISTS chat_mappings (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    telegram_chat_id INTEGER NOT NULL,
    discord_channel_id INTEGER NOT NULL,
    bridge_name TEXT DEFAULT 'default',
    telegram_chat_title TEXT,
    discord_channel_name TEXT,
    is_active BOOLEAN DEFAULT 1,
    created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
    updated_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
    UNIQUE(telegram_chat_id),
    UNIQUE(discord_channel_id)
);

-- Stores messages for cross-platform reply threading
CREATE TABLE IF NOT EXISTS messages (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    bridge_name TEXT NOT NULL,
    platform TEXT NOT NULL CHECK(platform IN ('discord', 'telegram')),
    platform_message_id INTEGER NOT NULL,
    platform_chat_id INTEGER NOT NULL,
    counterpart_message_id INTEGER,
    counterpart_platform TEXT CHECK(counterpart_platform IN ('discord', 'telegram', NULL)),
    counterpart_chat_id INTEGER,
    author_name TEXT NOT NULL,
    author_id INTEGER,
    content TEXT,
    has_media BOOLEAN DEFAULT 0,
    media_type TEXT,
    created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
);

-- Indexes for faster lookups
CREATE INDEX IF NOT EXISTS idx_messages_platform_chat 
    ON messages(platform, platform_chat_id);
CREATE INDEX IF NOT EXISTS idx_messages_counterpart 
    ON messages(counterpart_platform, counterpart_chat_id);
CREATE INDEX IF NOT EXISTS idx_messages_created 
    ON messages(created_at);

-- Pending link requests (from /addchat flow)
CREATE TABLE IF NOT EXISTS link_requests (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    bridge_name TEXT DEFAULT 'default',
    telegram_chat_id INTEGER NOT NULL,
    telegram_chat_title TEXT,
    code TEXT NOT NULL UNIQUE,
    expires_at TIMESTAMP NOT NULL,
    created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
);

-- Bridge settings
CREATE TABLE IF NOT EXISTS settings (
    key TEXT PRIMARY KEY,
    value TEXT,
    updated_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
);

-- Default settings
INSERT OR IGNORE INTO settings (key, value) VALUES 
    ('discord_bot_token', ''),
    ('telegram_bot_token', ''),
    ('bridge_name', 'default'),
    ('discord_category_id', ''),
    ('log_level', 'INFO'),
    ('max_message_length', '2000');
