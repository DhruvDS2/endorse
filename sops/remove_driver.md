---
sop: remove_driver
rules:
  - {id: wrong_requester, when: "the sender isn't the named insured", outcome: escalate_rule}
  - {id: removing_named_insured, when: "the driver to remove is the named insured", outcome: escalate_rule}
  - {id: driver_still_in_household, when: "the driver still lives in the household (needs a signed exclusion form)", outcome: escalate_rule}
  - {id: has_own_policy, when: "the driver has their own policy now", outcome: verified}
  - {id: backdated_over_30_days, when: "the effective date is more than 30 days before the email's date, even with an approval code", outcome: escalate_rule}
  - {id: effective_over_30_days_ahead, when: "the effective date is more than 30 days after the email's date", outcome: escalate_rule}
  - {id: backdated_with_approval, when: "the effective date is before the email's date and the email has an approval code (UW-#####)", outcome: verified}
  - {id: backdated_without_approval, when: "the effective date is before the email's date and there's no approval code", outcome: escalate_rule}
---
# SOP · Remove driver
_Lone Star Mutual (fictional) · personal auto · draft — Dhruv to rewrite in his own words_

1. The request must come from the named insured.
2. The named insured can't be removed → escalate.
3. Driver still lives in the household → escalate (needs a signed exclusion form, not a removal).
4. Driver moved out or has their own policy → remove, effective the stated date (no backdating over 30 days).
5. Verify: driver gone, everyone else unchanged, premium re-rated.
