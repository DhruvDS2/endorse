# web/ — Endorse dashboard

Vite + React + TypeScript (Bun). Build to DESIGN.md and the approved mock (`references/mock/`). Other pages need an approved mock first. Talks to `api/` on :8002.

Run: `make api` in one terminal, `make web` in another, then open http://localhost:5173. Build check: `bun install && bun run build`. `PANEL_URL` (default http://localhost:8001) sets the Open in PolicyDesk link when the dev server starts.
