.PHONY: install knowledge web bot admin-id up down test lint fmt

install:            ## install the app and dev tools into the active venv
	pip install -e ".[dev]"

knowledge:          ## start your own knowledge file from the example
	test -f knowledge.yaml || cp knowledge.example.yaml knowledge.yaml

web:                ## demo page and API on http://localhost:8000
	uvicorn app.main:app --reload

bot:                ## Telegram bot, polling (needs TELEGRAM_BOT_TOKEN in .env)
	python -m app.bot

admin-id:           ## print chat ids the bot has seen, for ADMIN_CHAT_ID
	python -m app.admin_id

up: knowledge       ## web + bot in Docker
	docker compose --profile bot up --build -d

down:
	docker compose --profile bot down

test:               ## test suite (no network: Telegram and Claude are faked)
	pytest -q

lint:
	ruff check . && ruff format --check .

fmt:
	ruff check --fix . && ruff format .
