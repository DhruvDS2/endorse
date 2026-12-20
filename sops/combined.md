---
sop: combined
rules:
  - {id: wrong_requester, when: "the sender isn't the named insured", outcome: escalate_rule}
  - {id: out_of_state_move, when: "one change is a move to another state", outcome: escalate_rule}
  - {id: lienholder_on_new_vehicle, when: "one change replaces a vehicle with a financed or leased one", outcome: escalate_rule}
  - {id: driver_under_16, when: "one change adds a driver under 16", outcome: escalate_rule}
  - {id: backdated_over_30_days, when: "the changes are backdated more than 30 days, even with an approval code", outcome: escalate_rule}
  - {id: conflicting_effective_dates, when: "the changes ask for different effective dates", outcome: escalate_rule}
  - {id: missing_dob, when: "one change only lacks a field (a new driver's DOB): apply the clear changes, pause that one", outcome: review_field}
  - {id: no_bill_of_sale, when: "one change replaces a vehicle with no bill of sale attached: apply the clear changes, pause that one", outcome: review_field}
  - {id: driver_16_to_17, when: "one change adds a driver aged 16 or 17 (the whole policy change goes to underwriting)", outcome: pending_uw}
  - {id: effective_over_30_days_ahead, when: "the effective date is more than 30 days after the email's date", outcome: escalate_rule}
  - {id: backdated_with_approval, when: "the effective date is before the email's date and the email has an approval code (UW-#####)", outcome: verified}
  - {id: backdated_without_approval, when: "the effective date is before the email's date and there's no approval code", outcome: escalate_rule}
---
# SOP · Combined requests
_Lone Star Mutual (fictional) · personal auto · draft — Dhruv to rewrite in his own words_

1. Split the email into individual changes. Run each one's SOP checks first, before any write.
2. A change blocked by a rule (wrong requester, out-of-state move, lienholder, driver under 16, backdated more than 30 days, or any other SOP escalate rule) → escalate the whole case and change nothing.
3. Different effective dates for different changes → escalate the whole case.
4. A change that only has a missing or low-confidence field (no DOB, blurry license number) → apply the clear changes in one endorsement and pause the unclear one for human review. Once a human fills the field, apply it as a second endorsement.
5. Order inside an endorsement: address → drivers → vehicles.
6. Verify the final state against all changes together: one endorsement, or two when a change was paused for review.
