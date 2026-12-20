---
sop: replace_vehicle
rules:
  - {id: wrong_requester, when: "the sender isn't the named insured", outcome: escalate_rule}
  - {id: missing_new_vin, when: "the new VIN isn't given yet (and there's no bill of sale)", outcome: review_field}
  - {id: vin_not_17_chars, when: "the new VIN isn't 17 characters", outcome: escalate_rule}
  - {id: vin_check_digit_fails, when: "the new VIN fails the check digit", outcome: escalate_rule}
  - {id: lienholder_on_new_vehicle, when: "the new vehicle is financed or leased (has a lienholder)", outcome: escalate_rule}
  - {id: old_vehicle_not_on_policy, when: "the old vehicle isn't on the policy", outcome: escalate_rule}
  - {id: no_bill_of_sale, when: "no bill of sale is attached (review path documents.bill_of_sale)", outcome: review_field}
  - {id: vehicle_over_80k, when: "the new vehicle is worth more than $80,000 (underwriting referral)", outcome: pending_uw}
  - {id: effective_over_30_days_ahead, when: "the effective date is more than 30 days after the email's date", outcome: escalate_rule}
  - {id: backdated_with_approval, when: "the effective date is before the email's date and the email has an approval code (UW-#####)", outcome: verified}
  - {id: backdated_without_approval, when: "the effective date is before the email's date and there's no approval code", outcome: escalate_rule}
---
# SOP · Replace vehicle
_Lone Star Mutual (fictional) · personal auto · draft — Dhruv to rewrite in his own words_

1. Required: old vehicle (VIN or year/make/model), new VIN, year, make, model, effective date.
2. VIN must be 17 characters and pass the check digit. If not → escalate.
3. New vehicle has a lienholder (financed or leased) → escalate (out of scope for v1).
4. Old vehicle not found on the policy → escalate.
5. Start Endorsement → Vehicles → Replace → Review → Save. Re-rate.
6. Verify: old vehicle gone, new one present once, coverages carried over.
