---
sop: add_driver
rules:
  - {id: wrong_requester, when: "the sender isn't the named insured", outcome: escalate_rule}
  - {id: missing_dob, when: "the new driver's date of birth is missing", outcome: review_field}
  - {id: unreadable_license_no, when: "the license number can't be read (confidence < 0.85)", outcome: review_field}
  - {id: driver_under_16, when: "the new driver is under 16", outcome: escalate_rule}
  - {id: driver_16_to_17, when: "the new driver is 16 or 17 (underwriting referral)", outcome: pending_uw}
  - {id: youthful_driver_under_21, when: "the new driver is 18 to 20 (add, and flag youthful driver in notes)", outcome: verified}
  - {id: already_listed, when: "the driver is already on the policy with the same name and DOB", outcome: no_change}
  - {id: effective_over_30_days_ahead, when: "the effective date is more than 30 days after the email's date", outcome: escalate_rule}
  - {id: backdated_with_approval, when: "the effective date is before the email's date and the email has an approval code (UW-#####)", outcome: verified}
  - {id: backdated_without_approval, when: "the effective date is before the email's date and there's no approval code", outcome: escalate_rule}
---
# SOP · Add driver
_Lone Star Mutual (fictional) · personal auto · draft — Dhruv to rewrite in his own words_

1. The request must come from the named insured. If not → escalate.
2. Required: full name, DOB, license number, license state, relation to the insured. Missing or unreadable (confidence < 0.85) → escalate.
3. Under 16 → escalate. Under 21 → allowed; flag "youthful driver" in notes.
4. Already on the policy (same name and DOB) → change nothing; reply that they're already listed.
5. Start Endorsement → Drivers → Add → Review → Save. Re-rate.
6. Verify: the driver appears exactly once, other drivers unchanged, premium updated.
