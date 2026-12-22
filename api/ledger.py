"""Verification ledger derived from C5 trace events, by kind and order only."""

SAVE_WORDS = ("save", "bind")


def is_write(event):
    text = f"{event['input_summary']} {event['output']}".lower()
    return event["kind"] == "act" and any(word in text for word in SAVE_WORDS)


def build_ledger(events):
    rows = []
    paused = False
    for i, ev in enumerate(events):
        if ev["kind"] == "escalate":
            paused = True
            rows.append({
                "step": ev["step"],
                "change": ev["input_summary"],
                "pre_check": None,
                "action": "Not started",
                "read_back": None,
                "recovered": 0,
                "result": "Needs review",
            })
            continue
        if not is_write(ev):
            continue
        pre = next((e for e in reversed(events[:i]) if e["kind"] == "verify"), None)
        recovers = []
        read_back = None
        for later in events[i + 1:]:
            if later["kind"] == "recover":
                recovers.append(later)
            elif later["kind"] == "verify":
                read_back = later
                break
            elif later["kind"] in ("act", "escalate", "done"):
                break
        if read_back and read_back["ok"]:
            result = "Recovered" if recovers else "Verified"
        else:
            result = "Failed"
        action = "Saved" if ev["ok"] or recovers else "Save failed"
        if recovers:
            action += f" ({recovers[0]['input_summary']}; {recovers[0]['output']})"
        rows.append({
            "step": ev["step"],
            "change": ev["input_summary"],
            "pre_check": {"ok": pre["ok"], "text": pre["output"]} if pre else None,
            "action": action,
            "read_back": {"ok": read_back["ok"], "text": read_back["output"]} if read_back else None,
            "recovered": len(recovers),
            "result": result,
        })
    return {"rows": rows, "paused": paused}
