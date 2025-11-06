# Phantom Team Bot

Telegram bot for automating applications and onboarding for a Red Team per the provided spec. Built with Python 3.11, Aiogram 3.x, PostgreSQL, Redis, and SQLAlchemy 2.0.

## Quick start

1. Copy environment file and fill values:

```bash
cp env.example .env
```

2. Start services with Docker Compose:

```bash
docker compose up --build -d
```

3. Logs:

```bash
docker compose logs -f bot
```

## Local development

- Install Python 3.11
- Create venv and install deps:

```bash
python -m venv .venv
. .venv/bin/activate  # Windows: .venv\\Scripts\\activate
pip install -r requirements.txt
```

- Set environment variables (use `.env`) and run:

```bash
python -m app.main
```

## Configuration

See `env.example` for all settings: Telegram token, Postgres/Redis URLs, admin auth settings, AES-256 key, onboarding defaults.

## Tech stack

- Aiogram 3.x (async Telegram bot framework)
- SQLAlchemy 2.0 (async ORM) + asyncpg
- PostgreSQL (primary DB)
- Redis (FSM storage, sessions)
- cryptography (AES-256-GCM)
- Argon2 (password hashing)

## Status

Initial scaffold with DB models and core user flow (`/apply`, `/status`) to be implemented in subsequent commits.

