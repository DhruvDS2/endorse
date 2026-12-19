.PHONY: setup panel api web eval test check-attribution

setup:
	uv sync
	uv run playwright install chromium
	git config core.hooksPath .githooks
	chmod +x .githooks/commit-msg

panel:
	uv run uvicorn panel.app:app --port 8001 --reload

api:
	uv run uvicorn api.app:app --port 8002 --reload

web:
	cd web && bun run dev

eval:
	uv run python -m evals.run $(if $(CASES),--cases $(CASES),)

test:
	uv run pytest -q

check-attribution:
	@git log --format='%an %ae%n%b' | grep -iE 'claude|anthropic|co-authored|claude-session' || true
