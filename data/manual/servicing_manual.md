# Lone Star Mutual Personal Auto Servicing Manual

Personal Lines Service Center · Policy Change (Endorsement) Desk
Edition 7.2 · Applies to PolicyDesk servicing of in-force six-month personal auto policies in Texas, Oklahoma, Louisiana, Arkansas and New Mexico

Lone Star Mutual is a fictional carrier. This manual, its forms, desks, codes and state programs are invented for training and testing. Nothing here restates or interprets any real statute, regulation, bulletin or filing.

---

## §1 Eligibility and Scope

### §1.1 Purpose of this manual

This manual is the controlling reference for every mid-term change the Policy Change Desk makes to a Lone Star Mutual personal auto policy. It sits above the one-page desk procedures (the "SOP cards") that hang at each workstation. The SOP cards are summaries written for speed. They cover the ordinary path for one change type at a time and they leave out the state programs, the program-level limits and most of the exceptions. When a SOP card and this manual disagree, this manual wins. When a general section of this manual and a state supplement in §9 disagree, the state supplement wins for policies garaged in that state.

The manual is organised the way a change request is worked. §1 settles whether the policy and the request are in scope at all. §2 settles who is asking and whether they may ask. §3 explains binding authority, the split between rating and non-rating changes, and when a change must go to underwriting instead of being bound at the desk. §4 governs effective dates, future-dated changes and backdating. §5 through §8 cover the change types one by one: addresses, drivers, names and vehicles. §9 holds the state supplements. Read §9 for the policy's garaging state on every request, even when the change looks routine. Most desk errors found in quality review come from a state rule the processor never opened.

### §1.2 Lines, programs and states covered

The Policy Change Desk services the Personal Auto Six-Month program (form series LSM-PA) in five states: Texas (TX), Oklahoma (OK), Louisiana (LA), Arkansas (AR) and New Mexico (NM). Each state is written on its own state program with its own rate filing and its own territory table, but all five share the PolicyDesk administration system, the same endorsement lifecycle and the same desk authority.

The desk does not service commercial auto, motorcycle, recreational vehicle, classic or collector auto, or non-owner policies. A request about one of those lines, even if it arrives at the personal auto mailbox, is out of scope. Escalate it to the Service Center lead with a note naming the line. Do not open a policy change on a personal auto policy to "park" a request that belongs to another line.

The desk handles six kinds of change, each described in its own section:

- garaging address change (§5.2), a rating change;
- mailing address change (§5.5), a non-rating change;
- adding a driver (§6.1 to §6.6), a rating change;
- removing a driver (§6.7 to §6.9), a rating change;
- name correction, including suffixes (§7), a non-rating change;
- replacing a vehicle (§8), a rating change.

Anything else (adding a vehicle without removing one, coverage or limit changes, deductible changes, lienholder and loss payee changes, cancellations, reinstatements, rewrites, transfers between programs) is outside desk authority. Escalate those requests with the reason stated in plain words.

### §1.3 Policy status and term

A change can only be made to a policy that is in force. Before anything else, open the policy in PolicyDesk and read the Summary tab. The status must read "active". A policy that shows "cancelled", "pending cancel", "expired" or "non-renewed" cannot be endorsed at the desk; escalate the request.

Every policy in this program has a six-month term. PolicyDesk shows the term start and term end on the Summary tab. The effective date of a change must fall inside the current term, on or after the term start and before the term end. A change dated before the term start is a change to a prior term and is never handled at the desk. A change dated on or after the term end belongs to the renewal and is handled by the renewal unit. Both are escalations, and both are rare, because the 30-day windows in §4 almost always keep an effective date inside the term.

The premium shown on the Summary tab is the full-term premium. When a rating change is quoted, PolicyDesk computes the full-term premium after the change and prorates the difference over the days left in the term from the effective date. The prorated amount is the additional or return premium for the change. You do not compute it by hand. You do check, on the Quote screen, that the number of days left is consistent with the effective date you entered.

### §1.4 Who uses this manual and what the desk may do

Policy Change Desk processors, the automated servicing agent that works the same queue, and the quality reviewers who audit both all use this manual. The desk may:

- read any policy in PolicyDesk;
- start a policy change, stage changes on the Address, Drivers and Vehicles tabs, quote it and bind it;
- bind a change that PolicyDesk places into underwriting review (the "Pending UW Decision" result described in §3.6);
- pause a single change for field review when a required value is missing or unreadable (§2.7);
- escalate a request to a lead, a state program desk or underwriting.

The desk may not override a PolicyDesk edit, invent a value the customer did not give, take an approval code from anyone other than the customer's own email, or change a field the customer did not ask to change. Changing an unrequested field is treated in quality review exactly like a wrong change, even when the new value happens to be correct.

### §1.5 Order of authority

When rules conflict, apply them in this order:

1. a state supplement in §9 for the policy's garaging state (and, where §9 says so, for the state the insured is moving to);
2. the general sections of this manual, §1 through §8;
3. the SOP card for the change type;
4. desk habit and prior practice, which carry no authority at all.

A state supplement only overrides what it expressly addresses. If §9 for a state is silent on a point, the general section governs. Do not stretch a state rule to cover a different change type or a different state; the supplements are written narrowly on purpose and quality review scores an over-applied state rule as an error.

### §1.6 Outcome classes

Every request ends in exactly one outcome class. The class is recorded on the case and drives what happens to the policy.

- **verified**: every requested change was bound and the bound policy was read back and matched. The endorsement shows "Policy Change (Bound)".
- **review_field**: a required value or a required document is missing or cannot be read with confidence. The affected change is paused for a human to supply the value; any other change in the request that is complete goes through on its own. When the value is supplied, the paused change is bound as a second endorsement.
- **escalate_rule**: a rule in this manual blocks the request. Nothing is changed on the policy. The case goes to the lead or desk named in the rule, with the section that blocked it.
- **pending_uw**: the change was bound into underwriting review. The endorsement shows "Policy Change (Pending UW Decision)" and no premium is applied until underwriting acts.
- **no_change**: there is nothing to do, for example because the driver the customer wants added is already on the policy exactly as requested.

### §1.7 Outcome precedence

A request with more than one change, or one change that trips more than one rule, takes the highest outcome in this order:

**escalate_rule > review_field > pending_uw > verified.**

So a request that adds a 17-year-old driver (an underwriting referral) and also asks for a move to another state (an escalation) is escalated as a whole, and the driver is not added either. A request in which one change only lacks a field and another change would be referred to underwriting is a review_field case. Escalation always means the whole request is held; the desk never binds part of a request it is escalating.

### §1.8 Definitions

- **Request date ("today")**: the date in the Date header of the customer's email. It is the reference point for every date rule in this manual: the 30-day future window, backdating, ages for youthful-driver rules and the state supplements. It is never the date the processor happens to open the case, and it is never a date the customer writes in the body of the email.
- **Effective date**: the date the change takes effect on the policy. If the customer gives none, it is the request date (§4.2).
- **Named insured**: the person shown as the insured on the Summary tab and listed on the Drivers tab with relation "self".
- **Garaging address**: where the insured vehicles are principally kept overnight. It drives the rating territory.
- **Mailing address**: where Lone Star Mutual sends documents. It does not affect rating. When the mailing fields in PolicyDesk are blank, mail goes to the garaging address.
- **Garaging state**: the state of the garaging address shown in PolicyDesk at the time of the request. It decides which state supplement in §9 applies.
- **Household**: everyone who lives at the garaging address, whether or not they drive.
- **Approval code**: an underwriting authorisation in the form UW- followed by exactly five digits (for example UW-48213). It is issued by underwriting, usually by phone, and the customer quotes it in the email.
- **Desk**: the Policy Change Desk, including the automated servicing agent.

### §1.9 Citing sections

Every decision the desk records must cite the sections it relied on, by section number, for example "§4.4, §9.1.4". Quality review checks citations. A correct outcome with the wrong citation is returned for coaching; an escalation without a citation is returned to the processor. When a state supplement decided the case, cite the supplement section, not only the general section it overrides.

### §1.10 Quality review

A sample of every processor's cases, and every case worked by the automated servicing agent, is re-worked by a quality reviewer who did not see the original decision. The reviewer re-derives the outcome from the email, the attachments and the policy as it stood before the change, then compares the policy after the change field by field. A case passes review only when all of the following hold:

- the change was made to the right policy;
- every name, including its suffix, matches the request exactly;
- the effective date matches the request (or the request date, under §4.2);
- the premium bound equals the premium quoted;
- no field changed that the request did not ask to change;
- there is no duplicate endorsement;
- the outcome class is the one this manual requires;
- the cited sections include every section that decided the case.

The checks are mechanical on purpose. Reviewers do not award partial credit for "close enough" names, for a correct change on the wrong date, or for an escalation that happened to be harmless. A case that should have been escalated and was bound fails even if the bound change was accurate, because the policy received a write it should never have received.

### §1.11 What this manual does not cover

This manual does not cover claims, billing disputes, coverage questions, cancellations or new business. It does not set rates, and nothing in it should be read as a statement of what coverage a policy provides. Where a request mixes a change the desk can make with a question the desk cannot answer ("add my son, and is he covered in my husband's work truck?"), work the change under this manual and forward the question to the Service Center lead. The forwarded question does not hold up the change and does not change its outcome.

---

## §2 Requests, Requesters and Authority

### §2.1 Accepted request channels

The desk works change requests that arrive in writing in the personal auto service mailbox. A request must name the change clearly enough that a processor can say which field changes from what to what. Telephone calls to the service line are logged and the caller is asked to confirm in writing; the desk does not act on a call alone. Agent-portal requests and fax are routed by the mailroom into the same mailbox and are treated as emails.

A written request does not need to be formal. Customers write in fragments, misspell street names, paste in screenshots, forward old threads and bury the actual change in the third paragraph. Read the whole message, including forwarded text and signatures, before deciding what is being asked. Attachments named in the message (a license photo, a bill of sale) are part of the request.

### §2.2 Who may request a change

Only the named insured may request a change to the policy. This includes changes that seem harmless, such as a mailing address, and changes that only affect another driver, such as removing an adult child who moved out. A spouse who is listed as a driver is not the named insured unless PolicyDesk shows them as the insured. Neither are adult children, parents, roommates, ex-spouses, employers, dealers, lenders, body shops, attorneys or anyone else.

A request from anyone other than the named insured is escalated under this section with the reason "wrong requester". Nothing on the policy changes. The lead contacts the named insured; the desk does not reply to the third party with policy details.

### §2.3 Verifying the requester

The requester check has two parts, and both must pass:

1. **Address on file.** The email must come from the email address PolicyDesk holds for the named insured. Compare the full address, not just the name part. A new or different address (for example a work address, or a spouse's address) fails the check, even when the message is signed with the insured's name.
2. **Name.** The person who signs or identifies themselves in the message must be the named insured. A message from the insured's address that is written and signed by someone else ("This is Dana's husband, she asked me to send this") fails the check.

Middle initials and nicknames do not fail the check by themselves. "Dana Whitcombe" signing from the address on file for "Dana R. Whitcombe" passes. A message that gives no signature at all, from the address on file, passes on the address alone.

If the requester check fails, stop. Do not read further into the request to see whether the change itself would be allowed; escalate under §2.2.

### §2.4 Policy identification

The request should quote the policy number (LSM- followed by seven digits). Customers often leave it off or quote it wrong. When the number is missing, search PolicyDesk by the insured's name and confirm with the email address on file. When the number is quoted but belongs to a different insured, or the search returns more than one active policy for the same person and the request does not say which, escalate. Never guess between two policies. A write to the wrong policy is the most serious error the desk can make and it is scored as such.

### §2.5 Requests with more than one change

Many requests contain more than one change: a move plus a new driver, a car swap plus removing the teenager who drove the old car. Split the request into individual changes before you touch PolicyDesk, and run the checks for every change first. Only after every change has passed (or has been identified as paused for review) do you start the policy change.

- If any change is blocked by a rule, escalate the whole request and change nothing (§1.7).
- If every change is clear, bind them together in one policy change with one effective date.
- If a change only lacks a field or a document, bind the clear changes in one policy change and pause the incomplete one for review (§2.7). The incomplete change is bound later as its own policy change.

Inside one policy change, stage the changes in this order: address changes first, then driver changes, then vehicle changes. PolicyDesk rates the job as a whole at Quote, but staging in this order keeps the History tab readable for the next processor.

### §2.6 Conflicting or ambiguous instructions

When a request contradicts itself (two different new addresses, "add my son" with two different birth dates, "replace the Camry" on a policy with two Camrys) the desk does not choose. If the conflict is in a single field and the rest of the change is clear, treat the field as missing and pause it for review (§2.7). If the conflict is about what change is being asked for at all, escalate under this section.

A request that gives different effective dates for different changes is a special case and is always escalated; see §4.6.

### §2.7 Missing or unreadable information

A change that has a rule-compliant purpose but lacks a required value is not escalated. It is paused for field review. Examples:

- a new garaging address with no ZIP code;
- a new driver with no date of birth;
- a license number that cannot be read with confidence from the photo (a smudged or scratched digit, glare across the number);
- a replacement vehicle with no VIN yet;
- a replacement vehicle with no bill of sale attached.

To pause a change, record the field path of each missing value (for example `changes.0.zip`, `changes.1.dob`, `changes.0.license_no`, `changes.0.new_vin`) or the missing document (`documents.bill_of_sale`) and send the change to the review queue. Do not fill the gap from guesswork, from another document that is not attached to this request, or from a prior policy term. When a reviewer supplies the value, bind the paused change as its own policy change, with the same effective date the customer asked for.

Confidence matters. A value that the intake step read with confidence below 0.85 is treated as missing. This is the single most common cause of a review pause, and it is the correct outcome: a wrong license number bound to the policy is worse than a one-day delay.

A missing value never overrides a rule. If a request lacks a ZIP code and also asks for a move to another state, it is escalated, not paused, because escalation ranks above review (§1.7).

### §2.8 Documents and attachments

The desk accepts documents as email attachments: images (PNG, JPG), PDFs and plain-text files. Two documents come up often:

- **Driver license photo.** Used to read the license number, license state and date of birth of a new driver. It is not mandatory when the customer types the values into the email, but when both are present and they disagree, the license wins and the typed value is treated as a conflict under §2.6.
- **Bill of sale.** Mandatory for every vehicle replacement (§8.3). PolicyDesk will not bind a replacement without one uploaded.

A document that is mentioned in the email but not attached is missing. A document that is attached but belongs to a different vehicle or person is missing. Pause the change under §2.7 with the document path.

### §2.9 Replying to the customer

Every outcome gets a reply. The reply for a bound change states the effective date and the premium change. The reply for a paused change names what is still needed. The reply for an escalation says the request is with a specialist and will be answered within two business days; it never promises the change will be made. The reply for a no-change outcome explains why nothing was changed (for example, "Your son is already listed as a driver on this policy"). Replies never quote internal section numbers, approval codes the customer did not give, or the reason a rule exists.

### §2.10 Repeated and duplicate requests

Customers often send the same request twice: once from their phone and again from their laptop, or a second time a day later because they did not see a reply. Before starting a policy change, open the History tab and look for an endorsement already bound for the same change with the same effective date. If there is one, the second request is a duplicate: do not bind it again. Record the outcome as no_change and reply that the change was already made, with the endorsement number.

A follow-up that changes something about an earlier request ("sorry, the ZIP is 78412, not 78421") is not a duplicate. If the earlier change has not been bound, work the request as corrected. If it has been bound with the wrong value, the correction is a new change and the requester check applies again; escalate when the corrected field is one the desk cannot change on its own (for example a VIN on a vehicle that has already been replaced).

Duplicates also happen inside PolicyDesk when a processor presses Bind & Issue twice, or binds again after an error message. See §3.8: never bind a second time without first reading the policy back.

### §2.11 References to phone calls and earlier messages

Customers often write "as I told the lady on the phone" or "per my call this morning". A phone call is not a request (§2.1), and nothing said on a call changes what the email asks for. The one thing a customer may legitimately bring from a call is an underwriting approval code for a backdated change, which they must quote in the email in the UW-nnnnn form (§4.4).

When a message refers to an earlier email that is not in the thread, work only what is in front of you. If the message is unintelligible without the earlier email ("please go ahead with the second option"), escalate under §2.6 rather than guessing which option was meant.

### §2.12 Writing an escalation

An escalation is only useful if the person who receives it can act without re-reading the whole thread. Every escalation note contains:

- the policy number and the named insured;
- the request date and the effective date the customer asked for;
- each change the customer asked for, in one line each;
- the rule that blocked the request, by section number, and one sentence saying how the facts meet it ("new driver born 2011-08-22 is 15 on the effective date");
- the desk or lead the case goes to, as named in the rule;
- a statement that nothing was changed on the policy.

Do not write opinions about the customer, guesses about what they "really meant", or recommendations about pricing. Do not start a policy change and leave it unbound "for the specialist"; an abandoned job locks the policy for other processors until it times out.

### §2.13 Writing a review pause

A review pause names each missing or unreadable value by its field path and says why it is paused ("license number: digit 5 scratched on the photo", "ZIP not given"). The reviewer supplies the value; the desk then binds the paused change as its own policy change with the customer's original effective date (§2.7). The reviewer's answer is taken as given. If it creates a new problem (the supplied date of birth makes the driver 16, say), the paused change is worked again from the start against every rule in this manual, and may itself become an escalation or a referral.

### §2.14 Tone and urgency

Customers write when they are moving house, buying a car, adding a new driver or dealing with a loss, and many messages are rushed, apologetic or angry. Urgency does not change the rules. "I need this today, I'm at the dealership" does not waive the bill of sale; "please, the move was three weeks ago" does not replace an approval code; "my agent said it would be fine" does not authorise anything. Work the request exactly as this manual says and say so politely in the reply.

---

## §3 Binding Authority, Rating and Underwriting Referral

### §3.1 Desk binding authority

The desk binds a change on the authority Lone Star Mutual delegates to the Service Center. That authority covers every change type in §1.2 within the limits of this manual. It does not cover:

- a vehicle whose value is over the referral limit in §3.4;
- an added driver aged 16 or 17 on the effective date (§3.5);
- any change a state supplement in §9 sends to a program desk;
- any change that requires a signed form the desk does not hold (for example a named driver exclusion, §6.9).

When a change falls outside desk authority, the manual tells you which of two things to do. For the underwriting referral triggers in §3.4 and §3.5, you bind the change anyway and PolicyDesk places it into underwriting review (pending_uw). For everything else, you escalate and change nothing (escalate_rule). Do not confuse the two. Binding a change that should have been escalated is a write the policy never should have received; escalating a change that should have been referred leaves the customer uninsured for a driver or car they told us about.

### §3.2 Rating and non-rating changes

A **rating change** alters something the rate depends on. In this program the rate depends on the garaging ZIP (territory), the age of the youngest listed driver and the value of the highest-valued vehicle. Garaging address changes, adding or removing a driver, and replacing a vehicle are rating changes. PolicyDesk re-rates the policy at Quote, shows the full-term premium before and after, and prorates the difference.

A **non-rating change** alters nothing the rate depends on. Mailing address changes and name corrections are non-rating. PolicyDesk does not re-rate them: the Quote screen shows a premium change of zero and the endorsement is recorded as non-rating. A non-rating change is still a policy change. It still needs an effective date, it is still bound through Bind & Issue, it still writes a History row, and the requester check still applies in full.

A non-rating change must touch only its own fields. A mailing address change writes the four mailing fields and nothing else; it never copies itself into the garaging fields. A name correction writes the first name, last name and suffix of one driver row and nothing else; it never changes the policy's insured name on the Summary tab, the driver's date of birth, license or relation, or any other driver. If the customer wants both a mailing change and a garaging change, those are two changes and both must be stated.

### §3.3 Underwriting referral triggers

PolicyDesk checks every staged change against the program's referral triggers when you press Quote. Two triggers are program-wide:

1. a replacement vehicle with a value over the vehicle referral limit (§3.4);
2. an added driver who is 16 or 17 years old on the effective date (§3.5).

When a trigger fires, the Quote screen lists the referral reason, shows no premium change, and the Bind & Issue button binds the job into "Policy Change (Pending UW Decision)". That is the correct result for a referral, and the case outcome is pending_uw. Do not cancel the job, do not hold the request back from binding, and do not escalate a referral just because it "needs underwriting": the referral is how underwriting receives it.

A referral never rescues a change that a rule blocks. If the same request contains a blocked change, the whole request is escalated (§1.7) and the referral never reaches underwriting.

### §3.4 Vehicle value referral limit

The vehicle referral limit is **$80,000**. A replacement vehicle whose value is more than $80,000 is referred to underwriting (pending_uw). A value of exactly $80,000 is within desk authority.

"Value" means the value PolicyDesk assigns from its vehicle value table, not the price on the bill of sale and not what the customer says the car is worth. The table works from model year, make and model: a new-model-year vehicle starts at a base value multiplied by a make factor, and the value falls by fifteen percent for each model year of age, with a floor of $500. Luxury and high-performance makes carry high make factors, so a current-model-year vehicle from those makes can exceed the limit even when a well-optioned mainstream SUV does not. The value is shown next to the vehicle on the Quote screen. Use the table value even when the bill of sale shows a much higher or lower price (dealer add-ons, family sales and trade-in allowances make sale prices unreliable).

The value test applies to the new vehicle only. The value of the vehicle being replaced does not matter, and neither does the value of any other vehicle already on the policy.

### §3.5 Youthful driver referral

An added driver who is **16 or 17 years old on the effective date** of the change is referred to underwriting (pending_uw). Age is computed from the date of birth to the effective date, in whole years, counting a birthday that falls on the effective date as reached.

- Under 16 on the effective date: not insurable as a driver; escalate (§6.3).
- 16 or 17: bind into underwriting review (pending_uw), unless a state supplement says otherwise.
- 18 through 20: add normally and flag "youthful driver" in the case notes (§6.5).
- 21 and over: add normally.

The referral is about adding a driver. A 17-year-old who is already listed on the policy is not re-referred when some other change is made, and removing a youthful driver is never a referral.

### §3.6 Pending UW Decision

A job bound into "Policy Change (Pending UW Decision)" is a real endorsement: it carries the effective date, it appears on the History tab, and it is the case's one write. It carries no prorated premium; underwriting prices it when they release it. The desk records the outcome as pending_uw and replies to the customer that the change has been received and is being reviewed. The desk does not follow up with underwriting, does not re-submit the job, and does not bind a second job "to make sure". Duplicate jobs on a pending policy are the commonest cause of underwriting rework.

### §3.7 Quote screen checks

Before pressing Bind & Issue, read the Quote screen and confirm:

- the effective date is the one you intended;
- the days-left figure equals the days from the effective date to the term end;
- the list of staged changes contains every change you meant to make and nothing else;
- for a rating change, the full-term premium after the change differs from the premium before (or, if it does not, that you can explain why; removing a 40-year-old driver from a policy whose youngest driver is 19 does not move the rate);
- for a non-rating change, the premium change is zero;
- any referral reasons listed are the ones you expect from §3.4 and §3.5.

If any check fails, go back and fix the staged change. Do not bind a job you cannot explain.

### §3.8 When PolicyDesk misbehaves

PolicyDesk is old and it fails in a handful of familiar ways. None of them changes the outcome a request deserves, but each of them can turn a correct decision into a wrong policy if it is handled carelessly. The rule behind every item below is the same: **never repeat a write until you have read the policy back and confirmed the first write did not land.**

- **Error after Bind & Issue.** PolicyDesk sometimes shows an error page after Bind & Issue even though the job committed. Do not press Bind & Issue again. Open a fresh session, read the History tab and the changed tab, and decide from what is actually on the policy. If the change is there, it is done.
- **Success page with nothing behind it.** Less often, PolicyDesk shows "Policy Change (Bound)" and nothing was written. This is why every bind is read back in a fresh session. If the read-back shows the policy unchanged and the History tab has no new endorsement, start the policy change again from Start Policy Change.
- **Session timeout.** An idle session ends after a few minutes and returns you to the login page, discarding any staged but unbound changes. Log in again, re-read the policy (another processor may have changed it in the meantime) and resume from the last step you can see completed on the policy itself, not from memory.
- **Pop-ups and notices.** System notices sometimes cover the form. Close them with their own button. Do not click through them by pressing Enter on a form field; that can submit the form underneath.
- **Slow pages.** Wait for the page to finish loading before acting. Clicking a half-drawn page is the commonest way to stage a change on the wrong row.
- **Stale search results.** The policy search list can lag a write by one refresh. Always open the policy itself to read its current state; never rely on the search list.

Escalate when you cannot tell from a fresh read-back whether a write landed. An escalation costs a day; a duplicate endorsement costs a correction, a refund and a complaint.

### §3.9 Premium questions

The desk does not negotiate premium, waive additional premium, or explain the rating algorithm beyond the plain facts on the Quote screen (territory, youngest driver, vehicle value). A customer who asks before the change "how much will this cost?" is answered after binding, from the bound endorsement. A customer who asks the desk not to make the change if it costs more than a stated amount has made a conditional request: quote it, and if the prorated premium is above their limit, stop before Bind & Issue and reply with the amount. That is a no_change outcome until the customer confirms.

### §3.10 Endorsement numbers and the History tab

Every bound job gets an endorsement number (END- followed by four digits) and a row on the History tab showing the effective date, the change types, the premium before and after, the prorated amount, the status (Bound or Pending UW Decision) and whether the change was rating. The History tab is the record quality review reads first. One request normally produces exactly one row; a request with a paused change produces two once the pause is answered; an escalated request or a no-change request produces none. A History tab with more rows than that for one request means something was bound twice and must be reported to the lead the same day.

The audit log behind the History tab records each field written, its old and new value and the user who wrote it. Reviewers compare it to the request to find unintended changes (§1.4). Fields the request did not mention must not appear in it.

---

## §4 Effective Dates and Backdating

### §4.1 The request date

Every date rule in this section is measured from the request date: the date in the Date header of the customer's email (§1.8). Use the header date even when the customer writes "today" in a message they drafted days earlier, and even when the email sat in the mailbox over a weekend. A request that arrives on 12 December asking for "Monday" means the Monday after 12 December.

Relative dates in the body ("this Saturday", "the 1st", "starting next week", "when we close on the house on the 20th") are resolved against the request date. When a relative date cannot be resolved to one calendar day ("sometime next week", "after the holidays"), the effective date is missing; pause the change for review under §2.7 rather than picking a day.

### §4.2 Default effective date

When the customer gives no effective date at all, the effective date is the request date. This is the most common case for mailing address changes and name corrections and it is always acceptable. Do not default to the first of the next month, the next business day or the term start.

### §4.3 Future-dated changes

A change may be future-dated up to **30 days** after the request date. A change effective 31 or more days after the request date is outside the servicing window: escalate it (escalate_rule) and change nothing. PolicyDesk enforces the same window at Start Policy Change and will not accept a later date.

The 30-day window is the program-wide maximum. A state supplement in §9 may set a shorter window for a particular change type in that state; where it does, the shorter window governs for that change type and state. No state supplement lengthens the window.

Inside the window, enter the customer's date exactly. Do not move a future date to today because the change is "simple", and do not move it to the term start or the first of a month.

### §4.4 Backdated changes and approval codes

A change is **backdated** when its effective date is before the request date. Customers backdate for honest reasons (they moved two weeks ago and forgot to tell anyone; the car was bought on a Friday and the email went out on Tuesday), and underwriting allows backdating case by case when it is satisfied that nothing happened in between.

A backdated change needs an underwriting **approval code** in the form UW- followed by exactly five digits. The customer gets the code by calling underwriting and quotes it in the email. The desk enters it in the Approval Code field at Start Policy Change.

- Backdated with a well-formed approval code in the email: proceed as a normal change with the backdated effective date, subject to §4.5 and to the state supplements.
- Backdated with no approval code: escalate (escalate_rule). Nothing changes. The reply tells the customer to call underwriting.
- Backdated with a code that is not in the UW-nnnnn form ("approval 48213", "UW-4821", "ref #UW48213X"): treat as no code and escalate.

The desk does not call underwriting to obtain a code on the customer's behalf, does not accept a code from a third party, and does not reuse a code from another policy or another email. A code authorises the backdate on the change it was issued for; it is not a general permission to make other changes in the same email.

A change effective on the request date itself is not backdated and needs no code.

### §4.5 Backdating limit

No change may be backdated more than **30 days** before the request date at the desk, even with an approval code. A request backdated by 31 days or more is escalated (escalate_rule) to the underwriting lead. This limit applies to every change type, including combined requests. A state supplement in §9 may set a shorter backdating limit for a particular change type in that state; where it does, the shorter limit governs even when the email carries a valid approval code.

### §4.6 One effective date per request

All changes bound together share one effective date. When a customer asks for different effective dates for different changes in the same request (the move on the 15th, the new driver on the 24th), the request is escalated as a whole (escalate_rule). The desk does not split such a request into two policy changes on its own initiative, because the later-dated change would be bound out of sequence against the earlier one and the pair can price differently from what the customer was quoted.

This rule is about dates the customer actually asked for. A request where one change is paused for review and later bound as a second policy change (§2.7) is not a conflict; the second change keeps the same effective date as the first.

### §4.7 Out-of-sequence changes

A change is **out of sequence** when its effective date is earlier than the effective date of a change already bound on the policy. Out-of-sequence changes are allowed. When you press Bind & Issue on one, PolicyDesk stops on the Out-of-Sequence Conflict screen and lists the later-dated endorsements.

Read the list. Then choose **Resolve**. PolicyDesk binds the new change at its effective date and re-applies each later endorsement on top of it, re-pricing them as needed. Do not cancel the later endorsement, do not re-enter it by hand, and do not change the customer's effective date to land after it. The outcome is verified when the new change is bound and the later endorsements are still present after Resolve.

If the Conflict screen lists an endorsement you did not expect (for example one dated after the term end, or one that appears twice), stop and escalate instead of resolving.

### §4.8 Effective time

All changes are effective at 12:01 a.m. on the effective date. A customer who asks for a specific time ("as of 3 pm today") gets the date only. Do not adjust the date because of the time.

### §4.9 Worked date examples

The following examples apply the general rules only. Always check §9 for the garaging state before relying on them.

- Request dated 11 December, move "on Dec 3rd", approval code UW-48213 in the email: backdated 8 days with a code; proceed under §4.4.
- Request dated 7 December, move effective 1 December, no code: backdated without a code; escalate under §4.4.
- Request dated 16 December, change effective 30 January: 45 days ahead; escalate under §4.3.
- Request dated 18 December, driver added effective 1 February: 45 days ahead; escalate under §4.3.
- Request dated 9 December, no date given for a mailing change: effective 9 December under §4.2.
- Request dated 6 December, move effective 27 October with a code: backdated 40 days; escalate under §4.5 regardless of the code.

### §4.10 Changes near the end of the term

The last weeks of a term need extra care. A future-dated change that would take effect on or after the term end belongs to the renewal (§1.3) even when it is inside the 30-day window; escalate it to the renewal unit. A change that takes effect a few days before the term end is valid and is bound normally, and the Quote screen will show a small prorated amount because few days remain. Do not round the effective date to the renewal date to "save the customer a second change"; the customer asked for a date and the desk uses it.

When a renewal offer has already been generated for the next term, PolicyDesk shows a banner on the Summary tab. A change bound on the current term does not flow to the renewal offer automatically. Note the change in the case so the renewal unit can re-issue the offer; the desk does not touch the renewal itself.

---

## §5 Garaging and Mailing Addresses

### §5.1 Garaging address and mailing address

PolicyDesk holds two addresses on every policy. The **garaging address** is where the insured vehicles are kept overnight. It sets the rating territory, it decides which state program the policy is written on, and it decides which state supplement in §9 applies. The **mailing address** is where documents go. It is optional; when its fields are blank, mail goes to the garaging address.

Customers rarely use these words. "We moved", "our new address is", "the cars are at the new house now" all describe a garaging change. "Please send our bills to", "we got a PO box", "I'm staying at my daughter's for the winter, send the mail there" describe a mailing change. "Update my address" with nothing else is ambiguous only on its face: if the customer says they moved, or the vehicles moved, it is a garaging change. If the customer says they did not move, or the new address cannot hold a car (a PO box, a private mailbox suite at a shipping store), it is a mailing change. When the message genuinely does not say which, treat it as a garaging change, because that is what an unqualified "new address" means in personal auto, and note your reading in the case.

### §5.2 Garaging address change

A garaging address change is a rating change. Required values: street, city, state, ZIP and effective date (the request date if none is given, §4.2).

Procedure:

1. Run the requester check (§2.3).
2. Confirm the new state. A move to a different state is an out-of-state move and is handled under §5.4, not here.
3. Confirm the address is a place a vehicle can be kept (§5.3).
4. Check the effective date against §4 and against the supplement for the garaging state in §9.
5. Start Policy Change with the effective date (and approval code, if backdated). Open the Address tab, choose Update Address, enter the four fields exactly as the customer wrote them (apartment and unit numbers on the street line), and stage.
6. Quote. Expect a premium change if the ZIP moves to a different territory, and none if it stays in the same territory.
7. Bind & Issue and read back the Address tab.

Use the customer's spelling for the street name, but correct obvious capitalisation and expand nothing. "5021 Ocean Dr Apt 314" is entered as written; it is not rewritten as "5021 Ocean Drive, Apartment 314".

### §5.3 PO boxes and non-garaging addresses

A post office box, a private mailbox suite, a general delivery address or a business address with no overnight parking cannot be a garaging address. When a customer asks to change "the address" to one of these, the customer is changing where mail goes. Process it as a mailing address change (§5.5) and leave the garaging address alone. This is a verified outcome, not an escalation: the customer's actual need, getting the mail somewhere else, is met.

If the same message also says the vehicles moved, ask for the new garaging address by pausing the garaging change for review (§2.7) and process the mailing change on its own.

### §5.4 Out-of-state moves

A Lone Star Mutual policy is written on the state program of its garaging state. When the garaging address moves to a different state, the policy cannot simply be endorsed: it has to be rewritten on the new state's program, with that state's forms, coverages and rates. Rewrites are done by the new business unit, not the desk.

An out-of-state garaging move is therefore escalated (escalate_rule) with the reason "out-of-state move", and nothing on the policy changes, including any other change requested in the same email (§1.7). The reply tells the customer a specialist will contact them about coverage in the new state.

Compare the new address's state to the garaging state shown in PolicyDesk, not to the state the customer says they "live in" or the state on their license. A move from one city to another inside the same state is never an out-of-state move, however far it is. A mailing address in another state is not an out-of-state move either; it is a mailing change under §5.5, subject to the state supplements.

The state supplements in §9 may treat a narrowly defined move differently. Unless the supplement for the garaging state expressly covers the move in front of you, this section governs.

### §5.5 Mailing address change

A mailing address change is a non-rating change (§3.2). Required values: street (or PO box), city, state, ZIP. The effective date is the request date unless the customer asks for another date, and the windows in §4 apply as they do to any change.

Procedure: requester check, Start Policy Change, Address tab, Update Mailing Address, enter the four fields, stage, Quote (the premium change must be zero), Bind & Issue, read back. The garaging fields must be unchanged after binding. Writing a mailing address into the garaging fields is a rating error and is scored as an unintended change.

When a customer who previously had a separate mailing address asks to have mail go "back to the house", enter the garaging address into the mailing fields. Do not blank the mailing fields; PolicyDesk treats blank and equal differently in its print queue.

### §5.6 Incomplete addresses

An address change missing its ZIP code, city or street number is paused for review under §2.7 with the field path of the missing part. Do not look up a ZIP code from the city and street, even if you are sure of it; ZIP boundaries do not follow city limits and the territory depends on the ZIP. Do not complete a street number from a previous address. A missing state is resolved from the ZIP only if the customer gave a ZIP; otherwise it is missing too.

### §5.7 Reading back an address change

After binding, open a fresh session, open the policy and read the Address tab. Every one of the four fields must match what the customer asked for, character for character after normalising case and spacing. The other address (mailing for a garaging change, garaging for a mailing change) must be unchanged. The History tab must show exactly one new endorsement for the change. If any of these fail, do not re-bind; escalate with the read-back attached.

### §5.8 Worked address examples

These examples apply §5 and the general date rules only. The supplement for the garaging state in §9 can change the answer, and must be read before relying on any of them.

- The insured writes from the address on file: "We closed on the new house, both cars are there now," gives a full address in the same state and asks for the change from the 20th, six days after the request date. Garaging change under §5.2, future-dated inside §4.3. Bind; expect a premium change if the ZIP moves territory.
- The insured writes: "Please change our address to PO Box 2291, same town." A PO box cannot be a garaging address (§5.3). Mailing change under §5.5; garaging unchanged; premium change zero.
- The insured writes: "We're staying put, but please send everything to my office from now on," with a full office address in the same state. Mailing change under §5.5.
- The insured's spouse writes from her own address, asking to update the garaging address. Requester check fails (§2.3); escalate under §2.2 without reading further.
- The insured writes: "Moved last weekend, new place is 418 Birch St, Unit 6, Norman." No ZIP. Pause under §5.6 with `changes.0.zip`; do not look the ZIP up.
- The insured writes that the family moved across the state line and gives a full address in the neighbouring state. Out-of-state move under §5.4; escalate, unless the garaging state's supplement expressly covers that move.
- The insured writes that they moved on the 1st and the request is dated the 7th, with no approval code. Backdated without a code; escalate under §4.4.

### §5.9 Temporary and seasonal addresses

Garaging follows where the vehicles are kept, not where mail goes or where a family member happens to be. A college student who takes no car to school does not change the garaging address. A service member on temporary assignment who leaves the car at home does not change the garaging address. A family that winters elsewhere and drives the cars there for more than half the year has moved the garaging for that period, and the move is worked as a garaging change in the usual way, including §5.4 when the winter home is in another state. Requests to send mail somewhere temporary are mailing changes under §5.5, subject to the supplement for the garaging state.

### §5.10 Address formatting

PolicyDesk stores four address fields and validates only their shape: a two-letter state and a five-digit ZIP. Everything else is the processor's responsibility. Put the house number, street name, street type and any unit on the street line ("2214 Mesquite Bend Dr", "1520 NW 39th St", "5021 Ocean Dr Apt 314"). Keep directional prefixes and suffixes as the customer wrote them. Do not add ZIP+4 extensions; the field takes five digits. Use the customer's abbreviations for street types and do not expand or abbreviate them yourself, because the read-back in §5.7 compares what was asked for with what was bound. City names are entered in full ("Oklahoma City", not "OKC"; "Corpus Christi", not "CC") because the territory lookup reads the city with the ZIP.

---

## §6 Drivers

### §6.1 Adding a driver: required information

To add a driver the desk needs:

- full legal name (first and last; middle names are not entered; a suffix such as Jr., Sr., II or III is entered in the Suffix field, see §7.2);
- date of birth;
- license number and license state;
- relation to the named insured: spouse, child or other.

A license photo is the best source for the name, date of birth and license number. When the customer types these into the email and attaches no photo, the typed values are used. When a value is missing, or the photo is too blurred to read a value with confidence, pause the add for review (§2.7) with the field path of the missing value. Do not escalate a missing date of birth or license number; it is a review case.

Relation is taken from the customer's description: "my husband", "my wife", "my partner" are spouse; "my son", "my daughter", "my stepdaughter" are child; "my father", "my brother", "my nephew", "my roommate", "my grandson" are other. Relation does not change any rule in this manual. It is recorded because underwriting uses it later.

### §6.2 Computing age

Age is always computed in whole years from the date of birth to the **effective date** of the change, not to the request date and not to today's calendar. Because effective dates are rarely more than a few days from the request date, the two usually agree, but near a birthday they do not: a driver born 14 December 2009 is 16 on 13 December 2026 and 17 on 14 December 2026.

When the license photo and the email disagree about the date of birth, the photo wins, and the disagreement is noted in the case. When the email gives only an age ("he's 68") and no date of birth, the date of birth is missing; pause for review.

### §6.3 Drivers under 16

A person under 16 on the effective date cannot be listed as a driver in any state in this program, whatever permit or license they hold. Escalate (escalate_rule) with the reason "driver under 16". Nothing on the policy changes, including any other change in the same request. The reply suggests the customer write again closer to the driver's sixteenth birthday.

### §6.4 Drivers aged 16 and 17

A 16- or 17-year-old is added through underwriting review: stage the add as normal, Quote (the referral reason appears), Bind & Issue into Pending UW Decision. The outcome is pending_uw. See §3.5. The state supplements may handle one of these ages differently; check §9 for the garaging state before staging.

### §6.5 Youthful drivers aged 18 to 20

A driver aged 18, 19 or 20 on the effective date is added normally and bound at the desk. Write "youthful driver" in the case notes so the renewal unit can review good-student and driver-training discounts at renewal. Do not refer an 18- to 20-year-old to underwriting and do not hold the change for paperwork. The premium will rise sharply because the youngest-driver factor changes; that is expected and is not a reason to stop.

### §6.6 Driver already on the policy

Before staging an add, read the Drivers tab. If a driver with the same first name, last name and date of birth is already listed, there is nothing to add. The outcome is no_change: do not start a policy change, do not bind an empty job, and reply that the driver is already covered.

A listed driver whose name matches but whose date of birth differs is a different person (a parent and child with the same name, typically) or a data error. If the customer's message makes clear it is a different person (for example by giving a suffix), add them. Otherwise escalate under §2.6; do not overwrite the existing row.

A listed driver whose suffix is missing on the policy but present in the request ("add Raymond Ortiz Sr." when "Raymond Ortiz" is listed with the same date of birth) is already on the policy. The request is really a name correction; handle it under §7, not as a second driver.

### §6.7 Removing a driver: reasons

A driver may be removed when they no longer have regular access to the insured vehicles. Accepted reasons, which must be stated in the request:

- moved out of the household (for example to college housing with no car, to their own apartment, to another city);
- has their own auto policy with any carrier;
- deceased (the reply is handled by the Service Center lead; the desk processes the removal);
- no longer licensed and no longer living in the household.

Required values: the driver's name as it appears on the policy and the effective date. The removal is effective on the stated date, subject to §4 and §9. Removing a driver is a rating change and is quoted like any other.

### §6.8 The named insured cannot be removed

The named insured (relation "self") cannot be removed from their own policy at the desk. A request to remove the named insured, whether from the insured ("take me off, I don't drive anymore") or from someone else, is escalated (escalate_rule). Changing who the named insured is requires a rewrite or a transfer, which the desk does not do.

### §6.9 Household members and exclusions

A driver who still lives in the household cannot simply be removed, because they still have access to the insured vehicles. If the customer wants them off the policy to lower the premium ("she still lives here but doesn't drive anymore", "he's at home until January but won't use the cars"), the correct instrument is a named driver exclusion, which requires form LSM-PA 210 signed by the named insured and the excluded driver. The desk does not hold signed exclusion forms and cannot bind exclusions. Escalate (escalate_rule) with the reason "driver still in household".

Read removal requests carefully for this. "Moved out" is a removal; "moving out next summer" is not yet. "Has her own car" is not the same as "has her own policy" unless the message says the car is insured elsewhere. When the message says the driver moved out and also says they still live at home part of the week, treat them as still in the household.

### §6.10 License number formats

License numbers are entered exactly as shown on the license, without spaces or dashes, keeping leading zeros. Formats differ by state; the usual ones are listed in each state supplement. A number that does not fit the usual format for its license state is not automatically wrong (out-of-state and older licenses vary), but it is a signal to re-read the photo. When the number still cannot be read with confidence, pause for review. A license from a state outside the program is acceptable for a driver who has just moved in; enter the license state as shown.

### §6.11 Reading back a driver change

After binding, open a fresh session and read the Drivers tab. For an add: the new driver appears exactly once, with every field as staged, and every other driver row is unchanged. For a removal: the driver is gone and every other row is unchanged. For a pending_uw add: the driver appears on the pending job and the History tab shows the job as Pending UW Decision. Any mismatch is escalated with the read-back attached; never re-bind to "fix" a mismatch, because the commonest cause of a mismatch is a bind that committed after showing an error, and re-binding creates a duplicate driver.

### §6.12 Worked driver examples

As with the other worked examples, check the garaging state's supplement in §9 before relying on these.

- The insured adds her husband, 38, with a license photo that reads clearly, effective in four days. Add under §6.1; bind; premium usually unchanged if an equally old or younger driver is already listed.
- The insured adds "my daughter Maya, she just got her license", date of birth showing 17 on the effective date. Add through underwriting review under §3.5 and §6.4; outcome pending_uw.
- The insured adds a 19-year-old nephew who moved in. Add normally under §6.5; note "youthful driver"; outcome verified.
- The insured adds a 15-year-old with a learner license "so she can practise". Under 16; escalate under §6.3.
- The insured adds his father and writes "he's 68" with no date of birth and no license photo. Pause for review under §2.7 with `changes.0.dob` (and the license number, if that is missing too).
- The insured asks to add her son, who is already listed with the same name and date of birth. No_change under §6.6.
- The insured asks to remove her son, who "moved to Denver for work in October and has his own insurance there". Removal under §6.7; outcome verified.
- The insured asks to remove her husband, who "still lives here but lost his license". Still in the household; escalate under §6.9.
- The insured asks to take herself off the policy because she has stopped driving. Named insured; escalate under §6.8.
- The insured asks to add a driver whose license photo has a scratch through one digit of the license number. Pause under §2.7 with `changes.0.license_no`; do not guess the digit.

### §6.13 Occasional and permissive drivers

A relative or friend who visits and drives an insured vehicle now and then is a permissive user and does not need to be listed. The desk does not advise customers on whether to list someone. When the named insured asks to add an occasional driver, add them under §6.1 like any other driver. When the named insured asks whether a visiting relative is covered, forward the question to the Service Center lead; it is a coverage question, not a change request, and the outcome is no_change.

A driver who lives in the household and has a license must be listed or excluded. When a request mentions such a person in passing ("my son, who is 22 and lives with us, will keep using the truck") without asking for any change, do not add the son on your own initiative. Note it in the case for the renewal unit.

### §6.14 Licenses from outside the program states

A driver who has just moved into the household from another state may hold that state's license for a while. Enter the license number and the issuing state exactly as the license shows them. A foreign (non-US) license is acceptable for a driver who has been in the country less than a year; enter the country code in place of the state only if PolicyDesk accepts it, and otherwise pause for review with `changes.N.license_state` so the review queue can record it. An international driving permit is not a license; the driver's home-country license is what is entered. None of these situations is an escalation by itself.

---

## §7 Names and Suffixes

### §7.1 Name correction and name change

A **name correction** fixes how a listed driver's name is recorded so that it matches the driver's license: a misspelling ("Katharine" for "Katherine"), a missing or wrong suffix, a transposed first and last name, a missing hyphen in a compound surname. A **legal name change** replaces one legal name with another after marriage, divorce or court order.

The desk processes both through the Correct Name screen on the Drivers tab, and both are non-rating (§3.2), but they need different evidence:

- A correction that makes the policy match a license the customer already holds needs no document beyond the request. Suffix corrections are the most common case.
- A legal name change needs the driver's updated license (photo attached) showing the new name. Without it, pause the change for review with the path `documents.license`.

Either way, the request must come from the named insured (§2.2), even when the driver whose name is being corrected is someone else on the policy.

### §7.2 Suffixes

A generational suffix (Jr., Sr., II, III, IV) is part of the legal name and part of the identity of the driver. Two people with the same first and last name and a different suffix are different people, with different license numbers and different driving records, and a policy that lists the wrong one can leave the actual driver uninsured. Treat a suffix as seriously as a last name.

Enter suffixes in the Suffix field only, never appended to the last name. Use the customer's form of the suffix, normalised to the program style: "Jr.", "Sr." with a period; "II", "III", "IV" as Roman numerals without a period. "Junior" becomes "Jr."; "the third" becomes "III"; "2nd" becomes "II".

When a customer asks for a suffix to be added to a driver already on the policy, that is a name correction: the driver row keeps its date of birth, license number, license state and relation, and only the suffix (and any first or last name fix the customer asked for) changes. When a customer adds a new driver who has a suffix, enter the suffix on the add; do not add the driver first and correct the name later.

### §7.3 Scope of a name correction

A name correction changes exactly one driver row: first name, last name and suffix. It never changes:

- the insured name shown on the Summary tab (that is a policy-level field maintained by the new business unit; it updates at renewal from the corrected driver row);
- the driver's date of birth, license number, license state or relation;
- any other driver;
- any address or vehicle.

A name correction is effective on the request date unless the customer asks for another date. It is non-rating: the Quote screen must show a premium change of zero. If it does not, you have staged something other than a name correction.

### §7.4 Identifying the driver to correct

Find the driver row by the name as it is currently recorded, using the date of birth to separate drivers with similar names. When the policy has two drivers with the same first and last name (a father and son both listed without suffixes, for example), the customer must say which one by date of birth, license number or relation. If they do not, pause for review under §2.7; never guess.

### §7.5 Reading back a name correction

After binding, read the Drivers tab in a fresh session and compare the full name, including the suffix, exactly. "Landon Flanagan Jr." is not matched by "Landon Flanagan" or by "Landon Flanagan Jr" in the last-name field with an empty suffix. A dropped suffix on read-back is a failed change, not a cosmetic difference; escalate with the read-back attached.

### §7.6 Worked name examples

- The named insured writes that his insurance card says "Landon Flanagan" but his license says "Landon Flanagan Jr." and asks for the card to match. Suffix correction under §7.2; one driver row changes (suffix "Jr."); the Summary tab insured name is untouched; premium change zero; effective the request date.
- The named insured asks to fix the spelling of her daughter's first name, "Kaitlyn" not "Katelyn", to match the license. Correction under §7.1; one row; no document needed.
- The named insured writes that she married in October and her last name is now Ochoa, and attaches her new license. Legal name change under §7.1 with the license attached; one row; non-rating.
- The same request with no license attached: pause for review with `documents.license`.
- The named insured's son writes from his own address asking to add "III" to his name. Requester check fails; escalate under §2.2.
- The named insured asks to "put the Sr. on my dad's name", and the policy lists two drivers named Raymond Ortiz with different dates of birth. Identify the father by date of birth (§7.4); if the email does not let you tell them apart, pause for review.

### §7.7 Compound surnames, particles and accents

Enter names exactly as they appear on the driver's license, with the license's spacing, hyphens and capitalisation normalised to title case: "De La Cruz" stays three words, "Smith-Jones" keeps its hyphen, "McAllister" keeps its internal capital. Leave out accents that PolicyDesk cannot store (§9.3.7 explains why for Louisiana; the same applies in every state). A request that only asks to add or remove a hyphen or a space so the policy matches the license is a correction under §7.1.

A driver who goes by a middle name ("J. Robert Hale, goes by Rob") is entered with the first name on the license. Nicknames are never entered.

---

## §8 Vehicles and Required Documents

### §8.1 Replacing a vehicle: required information

A vehicle replacement removes one insured vehicle and adds another in its place, carrying the old vehicle's coverages to the new one. Required:

- the vehicle being replaced, identified by VIN or by year, make and model (a nickname such as "the old truck" is enough only when the policy has one truck);
- the new vehicle's full 17-character VIN, model year, make and model;
- whether the new vehicle is financed or leased;
- the effective date (the purchase or delivery date, usually);
- a bill of sale for the new vehicle (§8.3).

Adding a vehicle without removing one, and removing a vehicle without replacing it, are outside desk authority (§1.2).

### §8.2 VIN checks

The new VIN must be exactly 17 characters, must not contain the letters I, O or Q, and must pass the check digit (the ninth character). PolicyDesk rejects a VIN that is not 17 characters; it does not test the check digit, so the desk must.

- VIN shorter or longer than 17 characters: escalate (escalate_rule). Do not guess the missing character.
- VIN fails the check digit: escalate (escalate_rule). A failed check digit means at least one character is wrong, and binding a wrong VIN attaches coverage to a car the customer does not own.
- VIN not given yet (the customer is still waiting on the dealer): pause the replacement for review under §2.7 with `changes.N.new_vin`; when there is also no bill of sale, add `documents.bill_of_sale` too.

When the VIN in the email and the VIN on the bill of sale disagree, the bill of sale wins if it passes the check digit; note the discrepancy. If neither passes, escalate.

### §8.3 Bill of sale

Every replacement needs a bill of sale (or a dealer buyer's order, or a signed private-party sale agreement) for the new vehicle, attached to the request. It must name the buyer, show the year, make, model and VIN, and show the sale date and the payment terms. PolicyDesk requires the document to be uploaded on the Replace Vehicle screen; Bind & Issue fails with "Required document missing: bill of sale" when it is not.

When the bill of sale is missing, pause the replacement for review under §2.7 with the path `documents.bill_of_sale` (outcome review_field). Do not escalate. The replacement is bound when the document arrives. Any other complete change in the same request goes through on its own (§2.5).

The bill of sale is also the desk's source for whether the vehicle is financed: a lienholder named on it, or payment terms that say financed or leased, mean there is a lienholder even if the customer did not mention one.

### §8.4 Lienholders

A new vehicle that is financed or leased has a lienholder or lessor that must be shown on the policy as loss payee or additional insured, with its own notice address and its own evidence-of-insurance requirements. Lienholder changes are outside desk authority. A replacement whose new vehicle has a lienholder is escalated (escalate_rule), and so is any request that contains such a replacement. Nothing changes on the policy.

A lienholder on the old vehicle (being replaced) does not matter to the desk; the loss payee unit releases it automatically when the vehicle leaves the policy.

### §8.5 Old vehicle not on the policy

If the vehicle the customer says they are replacing is not on the policy (wrong model, wrong year, a car that was never insured with us), escalate (escalate_rule). Do not pick the "closest" vehicle and do not treat the request as an add.

When the policy has two vehicles with the same year, make and model, the customer must identify the one being replaced by VIN or last six digits. If they do not, pause for review under §2.7.

### §8.6 Vehicle value and referral

The new vehicle's value is taken from the PolicyDesk value table (§3.4). A replacement whose new vehicle is valued over $80,000 is referred to underwriting (pending_uw). Everything else in this section still applies to a referred vehicle: it still needs a valid VIN, a bill of sale and no lienholder, and a failure of any of those checks outranks the referral (§1.7).

The value test uses the table, not the sale price. A customer who buys a used luxury SUV for $38,000 may still have a vehicle the table values above the limit if it is a current model year, and a customer who pays $85,000 for a mainstream pickup with dealer add-ons does not trigger the referral if the table value is lower. State supplements in §9 may add a value test of their own for a state; check the supplement for the garaging state on every replacement.

### §8.7 Coverage carry-over

The new vehicle takes the old vehicle's coverages, limits and deductibles exactly. Do not change any coverage as part of a replacement, even if the customer asks in the same email ("and bump the collision deductible to $1,000"); a coverage change is out of scope (§1.2) and makes the whole request an escalation unless the customer clearly states the replacement should go ahead without it.

### §8.8 Procedure

1. Requester check (§2.3), then all of §8.1 to §8.6, then §4 for the date, then §9 for the garaging state.
2. Start Policy Change with the effective date (and approval code if backdated).
3. Vehicles tab, Replace on the old vehicle's row. Enter the new VIN, year, make and model. Upload the bill of sale. Stage.
4. Quote. Check the vehicle value shown and any referral reason.
5. Bind & Issue. Expect "Policy Change (Bound)", or "Policy Change (Pending UW Decision)" for a referral.
6. Read back in a fresh session: the old vehicle is gone, the new vehicle appears exactly once with the staged VIN, year, make and model, and every other vehicle is unchanged.

### §8.9 Other documents the desk may see

Customers attach many things that are not required and do not change the outcome: registration receipts, window stickers, dealer delivery checklists, temporary tags, photos of the car. Note them and move on. A title in the customer's name can stand in for a bill of sale for a private-party purchase when it shows the transfer date. A purchase agreement that is not signed by the seller is not a bill of sale.

### §8.10 Worked vehicle examples

Check the garaging state's supplement in §9 before relying on these; several states add their own date or value tests for replacements.

- The insured traded in a 2014 Corolla for a 2022 Civic, paid cash, attached the bill of sale, gave a VIN that passes the check digit, and asked for the change from the purchase date two days ahead. Replace under §8.8; outcome verified.
- Same, but "financed through the credit union" or a lienholder on the bill of sale. Escalate under §8.4.
- Same, but no bill of sale attached and none mentioned. Pause under §8.3 with `documents.bill_of_sale`; outcome review_field.
- Same, but "the dealer hasn't given me the VIN yet". Pause under §8.2 with `changes.0.new_vin` and, without a bill of sale, `documents.bill_of_sale`.
- The insured replaces a sedan with a current-model-year luxury SUV whose table value is above $80,000, with a bill of sale and no loan. Refer under §3.4; outcome pending_uw.
- The insured says she is replacing "the Explorer" but the policy has a Ranger and an Escape. Old vehicle not on the policy; escalate under §8.5.
- The VIN in the email has 16 characters. Escalate under §8.2.
- The purchase was five days before the request date and the email quotes UW-31877. Backdated with a code; proceed under §4.4, subject to §4.5 and the supplement for the garaging state.

### §8.11 Vehicles bought out of state

A customer who buys a vehicle from a dealer or private seller in another state has not moved; the garaging address is unchanged and the replacement is worked normally under §8. The bill of sale may come from an out-of-state dealer and may show that state's sales tax and temporary tag; neither matters to the desk. The vehicle's registration will follow in the garaging state. A vehicle that the customer says will be kept in another state (for example at a vacation home or with a child at college) is a garaging question; escalate it under §2.6 rather than replacing the vehicle on a policy garaged elsewhere.

### §8.12 Vehicle ownership

The new vehicle must be owned by, or leased to, the named insured or a household member listed on the policy. A bill of sale naming a buyer who is not in the household (a friend, an employer, a business) means the vehicle cannot be insured on this policy; escalate under §2.6. A bill of sale naming the insured's spouse or another listed driver is acceptable.

### §8.13 Replacing a stolen or totalled vehicle

When the vehicle being replaced was stolen or declared a total loss, the claim on the old vehicle is handled by the claims unit and is not the desk's concern. The replacement is worked normally under this section, with the effective date the customer asks for. Do not delay a replacement because a claim is open, and do not mention the claim in the policy change. If the customer asks only to remove the totalled vehicle with nothing replacing it, that is a vehicle deletion, which is outside desk authority (§1.2); escalate it.

---

## §9 State Supplements

Each supplement applies to policies whose garaging state (§1.8) is that state, as PolicyDesk shows it at the time of the request. Read the supplement for the garaging state on every request, including requests that look routine. Where a supplement section addresses a point, it overrides the general sections of this manual and the SOP cards (§1.5). Where it is silent, the general sections govern. A supplement never applies to a policy garaged in another state, even when the customer's license, mailing address or new address is in the supplement's state, unless the supplement says so in terms.

Supplement rules are cited by their own section number (for example §9.2.3), together with the general section they modify.

### §9.1 Texas

#### §9.1.1 Texas program

Texas is the largest of the five programs and has the most territories. The Texas program is written on form series LSM-PA-TX. All change types in §1.2 are available. Texas policies make up roughly a third of the desk's volume, and Texas requests are the most likely to involve long intrastate moves (Lubbock to Houston is a garaging change, not an out-of-state move) and vehicle purchases from out-of-state dealers.

#### §9.1.2 Texas territories

Texas territories are assigned by the first three digits of the garaging ZIP. The large metropolitan territories (central Austin, inner Houston, Dallas and its northern suburbs) rate higher than the rest of the state; Gulf Coast and South Texas territories sit in between; the Panhandle and West Texas rate lowest. A move within a metro area can still change territory when it crosses a three-digit ZIP boundary. Expect a premium change on most Texas garaging changes and do not treat a large change as an error by itself; check it against the territory on the Quote screen.

#### §9.1.3 Texas driver licenses

Texas license numbers are eight digits. Texas issues learner licenses from age 15 and provisional licenses to drivers under 18. A learner license holder under 16 is not listed as a driver (§6.3). A provisional license holder aged 16 or 17 is added through underwriting review under §3.5. The license class shown on the card (A, B, C, M) does not matter to the desk; any class that allows the holder to drive a private passenger auto is acceptable.

#### §9.1.4 Texas vehicle replacements: backdating limited to fourteen days

On a policy garaged in Texas, a vehicle replacement may be backdated **at most 14 days** before the request date, **even when the email carries a valid underwriting approval code**. The Texas program's physical damage form gives a newly acquired vehicle fourteen days of automatic coverage, and the program does not let the desk attach coverage to a replacement vehicle retroactively beyond that period; an approval code issued by underwriting for the backdate does not extend it.

- Replacement backdated 1 to 14 days, with a valid approval code: proceed under §4.4.
- Replacement backdated 1 to 14 days, without a code: escalate under §4.4.
- Replacement backdated 15 days or more, with or without a code: escalate (escalate_rule) to the Texas program desk with the reason "TX replacement backdated beyond 14 days". Nothing on the policy changes, including any other change in the same request (§1.7).

The fourteen-day limit applies to vehicle replacements on Texas policies only. Other Texas changes (address, driver and name changes) follow the general 30-day backdating limit in §4.5, with an approval code as §4.4 requires. Vehicle replacements in the other four states follow §4.4 and §4.5 unless their own supplement says otherwise.

#### §9.1.5 Texas insurance ID cards

Texas policyholders are sent new insurance ID cards after every vehicle replacement and every name correction, because the card shows the vehicle and the insured's name. PolicyDesk queues the cards automatically at Bind & Issue. The desk does not need to request them and should not tell the customer to expect them on a specific day. When a customer writes only to ask for a replacement card (lost wallet, card damaged), there is no policy change to make: reply with the self-service instructions and record the outcome as no_change.

#### §9.1.6 Correspondence language

Texas policyholders may ask for correspondence in Spanish. The language preference is a policy-level setting maintained by the Service Center lead, not a desk change. A request to change it is forwarded to the lead and does not affect any change in the same email; process the other changes normally.

#### §9.1.7 Rideshare and delivery use

Texas customers sometimes mention in a change request that a vehicle will be used for rideshare or food delivery. Business use is a coverage question that the desk does not answer and does not record. Forward the mention to the Service Center lead and process the requested change normally; the mention by itself neither blocks nor changes the change.

### §9.2 Oklahoma

#### §9.2.1 Oklahoma program

The Oklahoma program is written on form series LSM-PA-OK. All change types in §1.2 are available. Oklahoma policies are concentrated in the Oklahoma City and Tulsa metro areas, with a long tail of rural policies where the garaging address is a rural route or a section-line road.

#### §9.2.2 Oklahoma territories and licenses

Oklahoma territories are assigned by three-digit ZIP. Central Oklahoma City and Tulsa rate higher than the suburbs, and rural territories rate lowest. Oklahoma license numbers are one letter followed by nine digits; older licenses may show nine digits with no letter. Rural garaging addresses written as a road and a number ("County Road 1170, Box 4") are complete addresses when they have a city and ZIP.

#### §9.2.3 Oklahoma garaging address changes: 21-day future window

On a policy garaged in Oklahoma, a garaging address change may be future-dated **at most 21 days** after the request date. The Oklahoma program reports every garaging address to the program's verification file in a weekly batch, and a change effective more than three batches out cannot be queued. PolicyDesk will accept a later date inside its own 30-day window, but the verification file rejects it and the change then has to be reversed by hand.

- Garaging change effective 0 to 21 days after the request date: proceed under §4.3.
- Garaging change effective 22 or more days after the request date: escalate (escalate_rule) with the reason "OK garaging change beyond 21 days". Nothing changes, including any other change in the same request. The reply asks the customer to write again within three weeks of the move date.

The 21-day window applies to garaging address changes on Oklahoma policies, alone or combined with other changes. Oklahoma mailing address changes and Oklahoma driver, name and vehicle changes keep the 30-day window in §4.3. Backdated Oklahoma garaging changes follow §4.4 and §4.5 unchanged.

#### §9.2.4 Oklahoma vehicle verification

After a vehicle replacement on an Oklahoma policy is bound, PolicyDesk adds the new VIN to the next weekly verification batch. Customers sometimes write a few days later saying a tag agent could not find their new car "in the system". That is the batch timing, not an error on the policy. Reply that the update is in progress; do not rebind the replacement and do not start a new policy change.

#### §9.2.5 Oklahoma premium notices

Oklahoma premium change notices for rating endorsements are printed the day after binding. A customer who writes back disputing the additional premium on an Oklahoma change is answered by the billing unit, not the desk. Forward the message; it is not a new change request.

#### §9.2.6 Tribal license plates

Vehicles registered with tribal nation plates are insured on the Oklahoma program like any other vehicle. The plate does not appear in PolicyDesk and does not affect a replacement. When a bill of sale or registration from a tribal tag office is attached, read it as you would any other document under §8.3.

### §9.3 Louisiana

#### §9.3.1 Louisiana program

The Louisiana program is written on form series LSM-PA-LA. All change types in §1.2 are available. Louisiana policies are concentrated in the New Orleans, Baton Rouge, Lafayette and Shreveport areas. Louisiana addresses use parishes rather than counties, but PolicyDesk does not store the parish; enter street, city, state and ZIP as for any other state.

#### §9.3.2 Louisiana territories and licenses

Louisiana territories are assigned by three-digit ZIP. The New Orleans metro territories rate highest in the program. Louisiana license numbers are nine digits and most begin with two zeros; keep the leading zeros when entering the number (§6.10). A number entered without its leading zeros is a different license number.

#### §9.3.3 Storm binding suspensions

During hurricane season the Louisiana program desk may suspend binding of new physical damage exposure in some or all Louisiana territories while a named storm threatens the coast. A suspension is announced by a banner across the top of every Louisiana policy in PolicyDesk, giving the territories and the start time. While a banner is showing for the policy's territory, vehicle replacements and garaging moves into the affected territories are escalated to the program desk. When no banner is showing, there is no suspension; do not escalate a Louisiana change because of the season, the weather in the news, or a customer's mention of a storm.

#### §9.3.4 Louisiana mailing addresses outside Louisiana

On a policy garaged in Louisiana, the mailing address must be **in Louisiana**. A request to set the mailing address to an address in any other state is escalated (escalate_rule) to the Louisiana program desk with the reason "LA mailing address out of state". Nothing on the policy changes, including any other change in the same request.

The Louisiana program mails its cancellation, non-renewal and premium notices through a Louisiana print vendor whose proof-of-mailing service covers Louisiana addresses only. The program desk sets up out-of-state mail for students, service members and seasonal residents by hand, with a duplicate notice to the garaging address. The desk cannot do that setup in PolicyDesk.

A mailing change to another Louisiana address (including a Louisiana PO box) follows §5.5 normally. This section is about the mailing address only. A Louisiana garaging move to another state is an out-of-state move under §5.4.

#### §9.3.5 Louisiana replacement vehicles valued over $50,000

On a policy garaged in Louisiana, a replacement vehicle whose PolicyDesk table value (§3.4) is **more than $50,000 and not more than $80,000** needs a pre-insurance physical damage inspection (form LSM-PA 118, with photographs of all four sides, the odometer and the VIN plate) before physical damage coverage can attach. The desk cannot order or accept inspections. Escalate (escalate_rule) to the Louisiana program desk with the reason "LA inspection required"; nothing on the policy changes, including any other change in the same request.

- Table value $50,000 or less: no inspection; follow §8.
- Table value over $50,000 up to and including $80,000: escalate under this section.
- Table value over $80,000: not escalated under this section; refer to underwriting under §3.4 (pending_uw). The underwriter orders the inspection as part of the referral.

Use the table value shown on the Quote screen, never the price on the bill of sale. A customer-supplied inspection or dealer photo set does not satisfy this section; the program desk orders its own.

#### §9.3.6 Louisiana name corrections

Louisiana licenses print generational suffixes after the last name with no comma ("BROUSSARD JR"). Enter the suffix in the Suffix field in program style (§7.2), not as part of the last name. Name corrections on Louisiana policies otherwise follow §7.

#### §9.3.7 Parish names and street styles

Louisiana customers often write the parish into the address ("Metairie, Jefferson Parish, LA 70006") and use French street names with accents. Leave the parish out of every PolicyDesk field; it has no field and putting it in the city field breaks the territory lookup. Keep accents out of PolicyDesk fields as well (enter "Rue Chretien", not "Rue Chrétien"), because the print vendor rejects them. Neither of these is a change to what the customer asked for.

### §9.4 Arkansas

#### §9.4.1 Arkansas program

The Arkansas program is written on form series LSM-PA-AR. All change types in §1.2 are available. Arkansas policies are concentrated in central Arkansas (Little Rock, Conway, Benton), the northwest corner (Fayetteville, Springdale, Rogers, Bentonville) and Fort Smith.

#### §9.4.2 Arkansas territories and licenses

Arkansas territories are assigned by three-digit ZIP. Central Little Rock and the fast-growing northwest corner rate higher than the rest of the state. Arkansas license numbers are nine digits and most begin with 9. Arkansas issues learner and intermediate licenses to younger drivers; the license type shown on the card does not change how the desk handles a driver aged 17 or older.

#### §9.4.3 Arkansas sixteen-year-old drivers

On a policy garaged in Arkansas, a driver who is **16 years old on the effective date** is not added mid-term. The Arkansas program rates newly licensed 16-year-olds only at a term start, after the program desk has confirmed the driver's intermediate license and driver-training record. Escalate (escalate_rule) to the Arkansas program desk with the reason "AR 16-year-old added mid-term"; nothing changes, including any other change in the same request. The program desk contacts the customer about adding the driver at renewal.

- Under 16 on the effective date: escalate under §6.3.
- 16 on the effective date: escalate under this section, not referred under §3.5.
- 17 on the effective date: refer to underwriting under §3.5 (pending_uw).
- 18 or older: §6.5 or §6.1.

Age is computed to the effective date as §6.2 describes. A driver who turns 17 on or before the effective date is 17 for this section.

#### §9.4.4 Arkansas insurance cards and online verification

Arkansas policyholders receive new insurance cards after vehicle replacements. PolicyDesk queues them at Bind & Issue. Arkansas also checks insurance status through an online verification service that reads PolicyDesk directly, so a bound change is visible to it at once; there is no batch delay to explain to customers.

#### §9.4.5 Bi-state cities

Two Arkansas cities sit on a state line: Texarkana (Arkansas ZIP 71854; the Texas side uses ZIP codes beginning 755) and West Memphis, across the river from Memphis, Tennessee. Customers in these areas often write "Texarkana" or "Memphis" without a state. Always confirm the state from the ZIP. A move from Texarkana, Arkansas to Texarkana, Texas is an out-of-state move under §5.4 even though it may be a few blocks, and it is escalated.

#### §9.4.6 College towns

The northwest Arkansas territories include a large university population. Parents frequently write to add or remove a student driver around the start and end of semesters. Apply §6.7 and §6.9 to removals as written: a student who takes no car to school and lives in university housing has moved out of the household for this program; a student who commutes from home has not. Additions follow §6.1 and the age rules in §3.5, §6.3 to §6.5 and §9.4.3.

### §9.5 New Mexico

#### §9.5.1 New Mexico program

The New Mexico program is written on form series LSM-PA-NM. All change types in §1.2 are available. New Mexico policies are concentrated in Albuquerque, Rio Rancho, Santa Fe and Las Cruces, with smaller clusters in Farmington, Roswell and the southeast oil counties.

#### §9.5.2 New Mexico territories and licenses

New Mexico territories are assigned by three-digit ZIP. Albuquerque and Santa Fe rate higher than the rest of the state. New Mexico license numbers are nine digits, usually beginning with 0; keep the leading zero. New Mexico issues provisional licenses to drivers under 18; a provisional license holder aged 16 or 17 is added through underwriting review under §3.5.

#### §9.5.3 Rural and descriptive addresses

Many New Mexico garaging addresses, especially on pueblo and tribal lands and in rural counties, are written as a highway or county road with a mile marker or a box number ("HC 64 Box 112", "18 County Road 4990"). Enter the address exactly as the customer wrote it on the street line. These are complete addresses when a city and ZIP are given. Do not substitute a nearby town's street address.

#### §9.5.4 New Mexico moves into El Paso County, Texas

A policy garaged in New Mexico whose garaging address moves to **El Paso County, Texas** is not an out-of-state move for §5.4. Lone Star Mutual's New Mexico program includes a border territory that covers El Paso County, so the move is endorsed as an ordinary garaging address change on the New Mexico policy under §5.2, with state TX entered as written, and bound at the desk. The outcome is verified when the change is bound and read back. The renewal unit moves the policy to the Texas program at the next renewal; the desk does nothing further.

For this section, El Paso County means the ZIP codes 79821, 79835, 79836, 79838, 79849, 79853 and 79901 through 79938. All the other rules for a garaging change still apply: the requester check, the effective-date windows in §4, a complete address, and so on.

A move from New Mexico to anywhere else in Texas, or to any other state, is an out-of-state move and is escalated under §5.4. This section does not cover the reverse move: a Texas policy moving into New Mexico is an out-of-state move.

#### §9.5.5 Spanish-language documents

New Mexico customers frequently attach licenses, bills of sale and registration documents in Spanish, or write in Spanish. These are acceptable. Read them as you would an English document; a bill of sale titled "Contrato de compraventa" that names the buyer, vehicle, VIN, date and payment terms meets §8.3.

#### §9.5.6 Remote garaging and long-distance commutes

New Mexico garaging addresses can be far from the nearest town, and customers commute long distances. Mileage and commute distance are not rating factors in this program and the desk does not record them. A change request that mentions a long commute, a ranch road or a seasonal work site is worked on its garaging address alone.
