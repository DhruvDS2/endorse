# Design

Approved mock (case view): https://claude.ai/artifact/CUWdheD92CVtyrnSJaKSBu
Local copies for agents: `references/mock/` — `Main.dc.html` (case view, approved), `Sidebar`/`Topbar` (shell), `AgentRunOptions` (option C = the ledger, option A = the timeline), `Transitions` + `MotionSpec` (motion). Copy layout, colors and card types, not the sample customer data.
All v1 page mocks approved (Dec 19): Overview, Inbox, Case view, Review queue, Traces, Evals, SOPs, Fault lab. Policies + Settings = v2, not built.
Local copies of every v1 page board are in `references/mock/` (`Overview`, `Inbox`, `ReviewQueue`, `Traces`, `Evals`, `Sops`, `FaultLab`). Match layout, colors and copy.

## Dashboard (`web/`) — light, colorful cards
- **Background** `#F3F3F1` · **cards** white, `1px #E7E7E4` border, 16px radius, 16px gaps
- **Accents:** lime `#C8F06A` (good / verified / primary action on dark), tape yellow `#F7D94C` (paused / needs review / agent run), black `#111111` (active nav, primary buttons, action card)
- **Text** `#111111`, secondary `#5F5F5A` · positive cell tint `#F3FBDF` · warning text `#8A5A00`
- **Type:** Inter (400/500/600/700); JetBrains Mono for ids, license numbers, timestamps
- **Shell:** left sidebar (logo, nav, badges) + top bar (search, Live / Eval run switch, worker model, avatar)
- **Sidebar pages:** Overview · Inbox · Review queue · Traces · Evals · SOPs · Policies · Fault lab · Settings

## Case view (approved)
1. Header: breadcrumb, title, policy line; Reject + Open in PolicyDesk
2. Stat cards: lime avg confidence · white changes · yellow agent run · black needs-review card with lime "Approve & resume agent"
3. Tabs (Dec 20, #34): **Email · Request · Agent run · Policy**, Email first. Each tab holds the mock's card unchanged:
   - Email: customer email (with attachments)
   - Request: extracted request (per-field confidence, inline fix for low-confidence fields)
   - Agent run: verification ledger (one row per write) → "View step-by-step timeline" opens a modal timeline
   - Policy: before → after table (read back in a fresh session)
4. The breadcrumb's "Inbox" is the Back button ("Back to Inbox"); Esc does the same.

## Motion (`web/src/styles/tokens.css`, `app.css`, `web/src/grow.ts`)
- Tokens: `--ease` / `--ease-out` cubic-bezier(.2,.7,.2,1) · `--ease-pill` cubic-bezier(.3,.7,.2,1).
- Nav pill and tab pill: translate + width, 280ms `--ease-pill`. Active tab text `#111` on lime `#C8F06A`.
- Inbox row → case view: the row's rect grows to the content area in 260ms `--ease-out`, radius 12 → 16px; content fades in (160ms) and rises 6px (240ms) from 110ms. Back / Esc play it in reverse into the same row; focus goes to Back, then back to the row. A white sheet exists only while moving; once landed the page is the mock, pixel for pixel. Deep links and off-screen rows skip the grow and use the normal page entry (`.enter`).
- Tab switch: new panel fades in (160ms) and rises 6px (240ms), old panel leaves instantly; box height eases 240ms; ledger rows rise with the panel (no stagger). Timeline modal steps stagger 40ms each. Hover tints fade in 150ms, leave instantly, no lift or shadow.
- Every single animation ≤ 300ms. No wipes, spinners or animation libraries. `prefers-reduced-motion` turns all of it off.

## PolicyDesk 2004 (`panel/`) — ugly on purpose, DO NOT FIX
Gray bevelled buttons, dense tables, Tahoma/Times, frames-style left nav, no animation. It should feel like 2004 enterprise software. Reviewers and pre-ship checks skip `panel/`.
