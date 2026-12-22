.PHONY: setup panel api web eval judge-lab sop-tests rules-index test check-attribution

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
	uv run python -m evals.run $(if $(CASES),--cases $(CASES),) $(ARGS)

judge-lab:
	uv run python -m evals.judge_lab $(ARGS)

sop-tests:
	uv run python -m evals.gen_from_sop

rules-index:
	uv run python -m rules.index

test:
	uv run pytest -q

check-attribution:
	@git log --format='%an %ae%n%b' | grep -iE 'claude|anthropic|co-authored|claude-session' || true
