# Telegram-Discord Bridge

A simple two-way bridge for relaying messages between Telegram and Discord.

## Features

- **Two-way messaging** - Messages flow both ways between platforms
- **Easy setup** - Use `/addchat` in Telegram and `/linkchat` in Discord
- **Per-chat channels** - Each Telegram chat gets its own Discord channel
- **Reply threading** - Replies stay linked across platforms
- **Media support** - Photos, videos, documents, voice messages
- **Bot-friendly** - Allows bot messages on both platforms

## Requirements

- Python 3.10+
- Discord bot token
- Telegram bot token (from @BotFather)

## Installation

```bash
# Clone the repository
git clone https://github.com/yourusername/telegram-discord-bridge.git
cd telegram-discord-bridge

# Install dependencies
pip install -r requirements.txt

# Copy and configure
cp .env.example .env
nano .env  # Add your tokens
```

## Getting Your Tokens

### Discord Bot Token

1. Go to [Discord Developer Portal](https://discord.com/developers/applications)
2. Create a new Application
3. Go to "Bot" section
4. Click "Reset Token" and copy the token
5. Enable "Message Content Intent" in Privileged Gateway Intents
6. Create an OAuth2 URL to invite the bot to your server

### Telegram Bot Token

1. Open Telegram and chat with [@BotFather](https://t.me/BotFather)
2. Send `/newbot`
3. Follow the prompts and copy the token

## Running

```bash
python main.py
```

## Usage

### Linking Chats

1. **In Telegram:**
   - Add the bot to your group
   - Send `/addchat` in the group
   - Note the generated code

2. **In Discord:**
   - Go to your channel
   - Run `/linkchat <code>` with the code from Telegram

### Commands

**Discord:**
- `/linkchat <code>` - Link this channel to a Telegram chat
- `/unlink` - Unlink this channel
- `/bridges` - List all active bridges

**Telegram:**
- `/addchat` - Generate a link code for this chat
- `/unlink` - Unlink this chat
- `/help` - Show help

## Docker

```bash
# Build
docker build -t telegram-discord-bridge .

# Run
docker run -d \
  --name bridge \
  -e DISCORD_BOT_TOKEN=your_token \
  -e TELEGRAM_BOT_TOKEN=your_token \
  -v ./db:/app/db \
  telegram-discord-bridge
```

## Architecture

```
┌─────────────────────────────────────────────────┐
│                  Bridge                          │
│                                                  │
│  Discord Bot ──────────── Telegram Bot           │
│        │                        │               │
│        └──────────┬─────────────┘               │
│                   │                             │
│              ┌────┴────┐                        │
│              │  Relay   │                       │
│              └────┬────┘                        │
│                   │                             │
│              ┌────┴────┐                        │
│              │ SQLite  │                        │
│              └─────────┘                        │
└─────────────────────────────────────────────────┘
```

## License

MIT
