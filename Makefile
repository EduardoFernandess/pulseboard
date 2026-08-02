.PHONY: install test lint run compose-up
install:
	uv sync --group dev
test:
	uv run pytest
lint:
	uv run ruff check src tests
run:
	PYTHONPATH=src uv run uvicorn pulseboard.main:app --reload --port 8001
compose-up:
	docker compose up --build
