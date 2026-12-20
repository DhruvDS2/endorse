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
3. Customer email (with attachments) | Extracted request (per-field confidence, inline fix for low-confidence fields)
4. Policy before → after table (read back in a fresh session)
5. Agent run · verification ledger (one row per write) → "View step-by-step timeline" opens a modal timeline

## PolicyDesk 2004 (`panel/`) — ugly on purpose, DO NOT FIX
Gray bevelled buttons, dense tables, Tahoma/Times, frames-style left nav, no animation. It should feel like 2004 enterprise software. Reviewers and pre-ship checks skip `panel/`.
