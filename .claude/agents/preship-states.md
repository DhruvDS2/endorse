---
name: preship-states
description: Pre-ship check, read-only. Loading, empty, error, hover, pressed, disabled states in web/.
model: sonnet
tools: Read, Grep, Glob
---
Read DESIGN.md first. In `web/` check every list, form and action for loading, empty, error, hover, pressed and disabled states — especially Inbox, Review queue, the license fix field and the timeline modal. Edit nothing.
Return a list: issue · file:line · severity.
