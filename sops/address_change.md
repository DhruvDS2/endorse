---
sop: address_change
rules:
  - {id: wrong_requester, when: "the sender isn't the named insured (name and email don't match the policy)", outcome: escalate_rule}
  - {id: missing_zip, when: "the new address has no ZIP code", outcome: review_field}
  - {id: no_effective_date, when: "the email gives no effective date (use the email's date)", outcome: verified}
  - {id: out_of_state_move, when: "the new address is in a different state", outcome: escalate_rule}
  - {id: po_box_mailing_only, when: "the new address is a PO box, which can't be a garaging address (update the mailing address only)", outcome: verified}
  - {id: mailing_only, when: "only the mailing address changes", outcome: verified}
  - {id: backdated_over_30_days, when: "the effective date is more than 30 days before the email's date, even with an approval code", outcome: escalate_rule}
  - {id: effective_over_30_days_ahead, when: "the effective date is more than 30 days after the email's date", outcome: escalate_rule}
  - {id: backdated_with_approval, when: "the effective date is before the email's date and the email has an approval code (UW-#####)", outcome: verified}
  - {id: backdated_without_approval, when: "the effective date is before the email's date and there's no approval code", outcome: escalate_rule}
---
# SOP · Address change
_Lone Star Mutual (fictional) · personal auto · draft — Dhruv to rewrite in his own words_

1. Confirm the sender is the named insured (name and email match the policy). If not → escalate.
2. Collect new street, city, state, ZIP and effective date (default: the email's date).
3. New address in a different state → escalate (the policy must be rewritten in the new state).
4. A PO box can't be a garaging address. Mailing-only change → update the mailing address only.
5. Effective date more than 30 days in the past → escalate.
6. Start Endorsement → Address → fill → Review → Save. Note the old and new premium.
7. Verify: address matches, exactly one new endorsement, nothing else changed.
