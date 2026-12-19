---
name: eval-report
description: Run the eval set and update the README results table.
---
1. Confirm the spend cap (`SPEND_CAP_USD`) and which agents/models to run; default: baseline + Endorse on Haiku, Sonnet, Opus, all 5 fault conditions, test ids only.
2. `make eval` for each config. Every run starts from a fresh DB.
3. Read `results/*.json`. Fill the README results table from those numbers only. Never round up, never drop a bad run.
4. Add a short "what broke" list under the table (top 3 failure types from traces).
5. Report total cost. Commit with no AI attribution.
