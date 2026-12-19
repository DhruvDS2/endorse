---
name: preship-mobile
description: Pre-ship check, read-only. Every web/ page at 375px.
model: haiku
tools: Read, Grep, Glob
---
Read DESIGN.md first. Check every `web/` page at 375px: no sideways scroll, sidebar becomes a real menu, wide tables scroll inside their box, tap targets ≥ 44px. Edit nothing.
Return a list: issue · file:line · severity.
