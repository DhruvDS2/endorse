# Make Endorse prove verified writes, not breadth

The best v1 for Endorse is narrow and deep. Build one workflow, personal-auto policy changes ("endorsements"), and make it measurably trustworthy: insurance-realistic rules in the fake admin panel, a write path that the model does not control, Pace-style graders on every case, and a loop where human corrections become regression tests. Pace's public material describes exactly these primitives: plain-English procedures (AOPs), automated "graders" on every case, test cases with known answers, and "corrections become new tests" ([Pace product launch](https://withpace.com/news/product-launch)). CEO Jamie Cuffe frames the hard problem as **getting web agents from roughly 90% accuracy out of the box to the 99.5%+ customers require** while "doing crud operations on insurance admin panels" ([Sequoia Training Data](https://sequoiacap.com/podcast/whats-the-future-of-vertical-saas-in-an-agi-world-jamie-cuffe-ceo-of-pace)). Of the five scale-ups under consideration, two belong in v1: review-queue corrections becoming regression tests (cheap, and a direct match to Pace's product) and SOP-to-agent with auto-generated test cases (a lighter version of Pace's Tempo builder). The other three should wait. A phone step, a second workflow (COI, FNOL or submissions) and a green-screen system each add breadth that Pace already demonstrates at far greater depth, and each would thin out the reliability story, which is the real differentiator. The rest of this report explains how the back office works, what Pace builds, and what the research says about reliable write-heavy agents, then gives the scope, the build order and the interview talking points.

## An endorsement is a request-validate-rate-issue-confirm loop across several systems

Some vocabulary first. A **carrier** is the insurance company. An **MGA** (managing general agent) holds delegated authority from a carrier to sell and service a program. A **retail agency or broker** represents the customer (the "insured"). A **BPO** (business process outsourcer, such as ReSource Pro, Selectsys or EXL) is an offshore or onshore team paid to do the routine work for any of them. An **endorsement**, also called a mid-term adjustment, is any change to a policy after it starts: adding a driver or vehicle, changing an address, correcting a name, changing limits or deductibles, adding a lienholder, or cancelling and reinstating ([Selectsys](https://www.selectsys.com/blog/?p=688)). Personal auto portals expose exactly these actions (modify coverages, add/remove driver, add/remove vehicle) and show the premium difference after repricing ([Salesforce Trailhead](https://trailhead.salesforce.com/fr/content/learn/modules/individual-insurance-policy-administration-foundations/learn-about-modifying-policies)).

A practitioner checklist lays out what an account manager actually does ([Manifest checklist](https://app.manifest.ly/public/checklists/2c9cbb53e029053011185c453adf32e4)):

1. Pull the in-force policy and confirm it is active.
2. Get the request in writing and verify the requester is allowed to make it.
3. Sanctions-screen any new names.
4. Check the change falls within binding authority. If it doesn't, refer it to an underwriter and wait for written approval.
5. Rate the change **pro rata** (the premium difference counts only the remaining days of the term) and tell the insured the additional or return premium.
6. Issue the updated declarations page, reissue certificates, and close the item with its endorsement number.

Some data requirements are concrete. Adding a driver needs full name, license number and state, and date of birth. Adding a vehicle needs the full VIN. Deleting a vehicle needs a reason and an effective date ([Prime Insurance service guide](https://www.primeis.com/wp-content/uploads/2024/04/Service-how-to-with-Prime.pdf)). The practical split Endorse should model is between **rating changes** (drivers, vehicles, garaging address, limits, deductibles), which reprice the policy, and **non-rating changes** (mailing address with the same territory, name corrections, lienholders), which don't. This split matters because Palomar, a Pace customer, started with "non-premium endorsements," simple cancellations and policy-document requests ([Pace–Palomar case study](https://withpace.com/news/case-study-pace---palomar)).

Getting this wrong is expensive. In data from Swiss Re/Westport, the agency E&O (errors and omissions, meaning professional malpractice) carrier endorsed by the independent-agent trade group, **"failure to procure" requested coverage made up 36% of agency E&O claims in 2022** ([IA Magazine](https://www.iamagazine.com/?p=6999)). A Wisconsin analysis of the same data describes the typical case as missing part of the request, "an additional vehicle or adding an endorsement" ([Wisconsin Independent Agent](https://issuu.com/iiaw/docs/march_21_magazine/12)). One seven-figure claim came from a commercial auto endorsement that left "Sr." off the insured's name ([IA Magazine](https://www.iamagazine.com/?p=4360)). This is the reason read-back verification and field-level diffs matter in this domain. A dropped suffix is a real loss event, not a cosmetic bug.

### Two systems of record, and legacy everywhere

Endorse's "PolicyDesk 2004" stands in for the **carrier's policy administration system (PAS)**, the system that actually holds the policy, rates it and issues documents. Guidewire PolicyCenter is the modern reference. There, a change is a "job" with a lifecycle: Actions → Change Policy → effective date and description → edit through wizard screens → Quote (shows the premium delta) → resolve underwriting issues → Bind & Issue ([Guidewire docs](https://gwwars.s3.us-east-2.amazonaws.com/pc1012docs/10.x/active/app/pc/topics/t_aw4501777.html)). A real Florida carrier job aid adds the details a realistic fake should copy:

- Effective dates can be at most 30 days in the future.
- Backdating is allowed only in certain circumstances and requires a separate procedure.
- There is a required-documents upload step.
- The result is either "Policy Change (Bound)" or "Policy Change (Pending UW Decision)."

([Citizens job aid](https://training.citizensfla.com/lms/CIS/PC/Policy_Change.pdf))

Two conflict states are first-class in real systems. An **out-of-sequence** change is effective earlier than a change already on the policy. Guidewire's example: a car is added Jan 1 and its coverage raised Mar 1, then on Mar 2 the customer reports it was repainted Feb 1. **Preemption** happens when two concurrent changes collide and the one that binds second must be reworked ([Guidewire OOS](https://gwwars.s3.us-east-2.amazonaws.com/pc1012docs/10.x/active/app/pc/topics/c_bu2708136.html); [Guidewire policy-change issues](https://docs.guidewire.com/cloud/pc/202503/cloudapibf/cloudAPI/topics/122-PCjobTypes/03-policy-changes/c_issues_specific_to_policy_changes.html)).

The broker side runs on an **agency management system (AMS)** such as Applied Epic, AMS360, HawkSoft or EZLynx. The broker logs a change request in the AMS, executes it in the carrier's portal (or emails an underwriter), and then waits for the carrier's nightly "download" (an IVANS feed in the ACORD AL3 format) to update the AMS, or re-keys the data by hand. Epic's "Issue/Not Issue" step records what the carrier sent back, and downloads that don't match go into "Policy Suspense" ([Applied Epic help](https://help.appliedsystems.com/Help/Epic/2023.2en-US/Accounts/Policies/Policies_Issue-Reject_Endorsement.htm); [Epic interface config](https://help.appliedsystems.com/Help/Epic/2023.2en-US/Configure/Interface/Config_Company_Interface.htm)). In a 2026 Applied/Ivans survey of 702 agents, **re-keying was the top pain point for 74%, and 62% re-key data** ([Risk & Insurance](https://riskandinsurance.com/re-keying-and-workflow-friction-are-costing-carriers-placement-ivans-survey-finds/)). In a separate 2024 survey, 67% of agents used five or more carrier portals a week ([Insurance Journal](https://www.insurancejournal.com/research/app/uploads/2024/06/The-Independent-Agents-Report-Card-2024-Carrier-Experience-Survey.pdf)).

On the carrier side, legacy is the default. A vendor-sponsored 2026 survey found 71–79% of insurers still on legacy or on-prem core systems ([Carrier Management](https://www.carriermanagement.com/features/2026/08/14/293334.htm)). Mainframe (3270) and AS/400 (5250) "green-screen" systems still run policy, billing and especially life administration. Operators drive them with four-character transaction codes, fixed 24×80 fields and PF keys ([IBM CICS GENAPP](https://www.ibm.com/docs/en/SSGMCP_5.5.0/reference/samples/arch_genapp.html); [NTT DATA](https://services.global.ntt/en-us/insights/blog/why-mainframe-modernization-in-insurance-is-a-strategic-advantage)). Many apps are delivered through Citrix, where automation loses access to UI elements and falls back to image recognition ([UiPath docs](https://docs.uipath.com/studio/standalone/2023.4/user-guide/known-issues-and-limitations-citrix)). Agents therefore work through the UI because APIs are missing or can't be reached, not because UIs are better. Cuffe's rule: "If there's an API, we'll use the API. If there isn't, we're going to use the web agents" ([Sequoia Training Data](https://sequoiacap.com/podcast/whats-the-future-of-vertical-saas-in-an-agi-world-jamie-cuffe-ceo-of-pace)).

### The other workflows, briefly

**Certificates of insurance (COIs, the ACORD 25 form)** are one-page proof-of-coverage documents that contractors and truckers need before a job. They are informational only. Coverage for a third party comes from an **additional insured (AI) endorsement**: scheduled forms like CG 20 10 or CG 20 37 name the party, and blanket forms like CG 20 33 cover anyone required by a written contract ([IRMI](https://www.irmi.com/articles/expert-commentary/questions-and-answers-on-additional-insured-issues-part-2)). COIs are huge in volume, cited at over 400M a year in the US, with a 5–10% manual error rate (BPO-authored, so vendor-biased) ([IA Magazine](https://www.iamagazine.com/?p=32073)). They are a classic E&O trap: a certificate that shows AI status the policy doesn't grant can force the carrier to provide coverage anyway ([Rough Notes](https://roughnotes.com/certificates-a-recurring-theme/)).

**New-business submission intake** turns a broker's email (an ACORD 125 application plus line supplements, 3–5 years of loss runs, and a schedule of values spreadsheet) into a cleared, complete, structured record. That means duplicate and broker-of-record checks, sanctions screening, an appetite check, and then re-keying into the rating system ([V7 Labs](https://www.v7labs.com/blog/insurance-underwriting-process)).

**Claims FNOL** (first notice of loss) captures the loss, matches it to a policy, checks coverage, and routes the claim by severity. The initial reserve, fraud flags and subrogation potential are set here and are hard to fix later ([Salesforce Trailhead](https://trailhead.salesforce.com/fr/content/learn/modules/digital-insurance-basics/manage-the-claims-experience); [Kognitos](https://www.kognitos.com/blog/first-notice-of-loss/index.html.md)).

**Phone calls** run through all of these: insureds calling in changes and claims, staff chasing missing VINs and signatures, brokers calling underwriters about stuck changes, and requests to prior carriers for loss runs, which states require within 15–30 days ([Florida §627.444](https://flsenate.gov/Laws/Statutes/2022/0627.444); [Maine §2910](https://legislature.maine.gov/legis/statutes/24-a/title24-Asec2910.html)).

**BPOs** price by the transaction, roughly **$3–6 for routine servicing and $8–20 for FNOL or issuance** (aggregator figures, low reliability) ([Helpware](https://helpware.com/blog/insurance-bpo-companies); [Sonant](https://www.sonant.ai/blog/insurance-bpo-providers)). Because review is expensive, they QA only a sample of their work ([Emergence](https://www.emcap.com/thoughts/pace-raises-46m-series-b-to-scale-ai-native-insurance-operations)). That transaction price is the bar an agent is measured against.

## Pace sells verified outcomes, built from procedures, graders and per-system code

Pace calls itself "the agentic process outsourcer for insurance," a replacement for BPOs ([Sequoia Training Data](https://sequoiacap.com/podcast/whats-the-future-of-vertical-saas-in-an-agi-world-jamie-cuffe-ceo-of-pace)). Funding and traction:

- Founded in New York in 2024.
- $10M Series A from Sequoia in January 2026, then a **$46M Series B** co-led by Thrive and Sequoia in May 2026.
- 250,000+ workflows completed at the Series B ([BusinessWire](https://www.businesswire.com/news/home/20260527047143/en/Pace-Raises-$46-Million-Series-B-to-Build-the-Next-Century-of-Insurance)), "growing 3x every quarter" ([Emergence](https://www.emcap.com/thoughts/pace-raises-46m-series-b-to-scale-ai-native-insurance-operations)).

Named customers include:

- **Prudential**: Individual Life policy servicing and QA ([Pace–Prudential](https://withpace.com/news/pace-prudential)).
- **Palomar**: three service flows over voice and email, with "more than 90%" of cases resolved without a human touch ([Palomar](https://withpace.com/news/case-study-pace---palomar)).
- **Convex**: new-business and renewal data ingestion ([Pace](https://withpace.com/news/next-century)).
- **RYZE**: claims QA, with 30% faster cycle times and 98% audit accuracy ([RYZE](https://withpace.com/news/pace-ryze)).

Cuffe names the workflows as submission intake, FNOL/claims intake and endorsement processing. He says "the lingua franca of the industry is emails and PDFs," and claims 50–75% cost savings over BPOs ([Sequoia Training Data](https://sequoiacap.com/podcast/whats-the-future-of-vertical-saas-in-an-agi-world-jamie-cuffe-ceo-of-pace)).

### The product primitives Endorse should mirror

**AOPs (Agent Operating Procedures)** are "the plain-English playbooks the agents follow inside Palomar's existing systems." Pace and the customer write them together, and the customer's ops team now "updates AOPs and tests on real cases" ([Palomar](https://withpace.com/news/case-study-pace---palomar)). Cuffe says real SOPs run 50–100 pages, and that the documented procedure differs from what operators actually do, a gap FDEs find by sitting with the operators ([Sequoia Training Data](https://sequoiacap.com/podcast/whats-the-future-of-vertical-saas-in-an-agi-world-jamie-cuffe-ceo-of-pace)).

The June 2026 architecture post describes how an AOP runs:

- Each run starts from an email, call, API request or SMS and spawns an **orchestrator agent**.
- The orchestrator delegates to specialized subagents (document extraction, voice, computer use), choosing the model and reasoning effort for each.
- All of them share a per-case **sandbox as working memory** that holds documents, transcripts, extracted fields and confirmation numbers.
- Runs can last weeks while information is chased down.

([Pace, multimodal agents](https://withpace.com/news/multimodal-agents))

**QA works through graders and test cases.** Every figure is traced to its source, and every agent workspace is screen-recorded. "Graders" are automated checks run on every case. Pace's examples: confirm the policy number before quoting a renewal, and check that the premium equals the sum of class-code premiums. Customers run "hundreds of test cases," and corrections become new tests ([Pace product launch](https://withpace.com/news/product-launch)). **Tempo** (July 2026) takes SOPs, a sample case file and the list of systems, builds an AOP, then tests, evaluates and reworks it "until it's confident it's handling your cases correctly." It claims to get "80% of the way there within minutes," and ships prebuilt patterns for FNOL intake, submission processing and endorsements ([Introducing Tempo](https://withpace.com/news/tempo)).

The **self-improving extraction agent** (September 2026) works like this:

1. It fans fields out to parallel subagents.
2. When humans flag an error, a review agent root-causes it from the traces.
3. A proposer agent writes either a context fix (sent to the customer) or a harness fix (opened as a pull request).
4. Each fix is validated against an eval set of prior runs: it must fix the original error and introduce no new ones.

Pace reports **a 75% drop in reported extraction errors** and up to 68% cost cuts from difficulty-based model routing ([Pace, self-improving agent](https://withpace.com/news/shipping-a-self-improving-agent)).

### Code Mode is Pace's computer-use bet, and it differs from Endorse's current loop

Pace's July 2026 post compared three harnesses on insurance tasks ([Pace, continual learning in computer use](https://withpace.com/news/continual-learning-in-computer-use)):

- **Screenshot-driven:** the model looks at a screenshot, reasons, then acts.
- **Playwright MCP:** the model reads an accessibility snapshot of the page (about 700 tokens versus about 1,400 for a screenshot) and issues actions.
- **Code Mode:** the model has a single `run_code` tool and writes Playwright (plus Windows Accessibility API) code that runs in a sandbox. The post's phrase: "judgment stays with the model, mechanics become code."

Code Mode came out **"30x cheaper while maintaining higher rates of completion."** Per-action designs needed "20+ tool calls" for routine forms. Successful code is saved as per-carrier **skills** (for example, `skills/amtrust-policies/login.js`) and replayed deterministically, and when an edge case appears the agent edits the skill so "all future runs inherit the fix."

This matters for Endorse. The current plan, an accessibility-tree observation loop with Claude tool calls, matches Pace's *middle* option. That is a defensible primary design, and the broader literature backs it: a 2025 production browser-agent paper settled on accessibility snapshots first, with screenshots only as a fallback ([arXiv 2511.19477](https://arxiv.org/html/2511.19477)). But the student should know that Pace has publicly moved past per-action loops for routine steps. The cheapest way to show this is to cache login and policy search as replayable code "skills" and compare cost and steps against the per-action loop on the same eval set (see the scope table).

Some public claims are weaker than they look. The widely repeated **"30% to over 95%" legacy-navigation jump** after one model release comes from an investor blog citing Forbes; it does not appear in the podcast transcript, and the model isn't named ([Emergence](https://www.emcap.com/thoughts/pace-raises-46m-series-b-to-scale-ai-native-insurance-operations)). Per-transaction pricing appears only on an aggregator ([Simplify](https://simplify.jobs/c/With-Pace)). Pace has not published details of its guardrails, permission model or green-screen technique; green-screen comes up only in press coverage ([Insurtech Insights](https://www.insurtechinsights.com/?p=3447)). Cuffe also says "for the vast majority of our workflows, there's no human in the loop" ([Sequoia Training Data](https://sequoiacap.com/podcast/whats-the-future-of-vertical-saas-in-an-agi-world-jamie-cuffe-ceo-of-pace)). Escalation should therefore read as an exception path with a measured rate, not as the main mode.

## Reliable write agents keep the model out of the commit path

General capability is no longer the bottleneck. Top OSWorld-Verified scores sit around 75–86% depending on the aggregator, and the benchmark is described as "nearing saturation" ([BenchLM](https://www.benchlm.ai/benchmarks/osworld-verified); [llm-stats](https://llm-stats.com/benchmarks/osworld-verified)). The 2025 production paper concluded that "LLM capability is not the limiting factor"; architecture and safety are ([arXiv 2511.19477](https://arxiv.org/html/2511.19477)).

The consensus write pattern runs as follows:

1. The model proposes a structured **write intent**: business key, write type, expected end state, and which fields to ignore.
2. Deterministic code executes it with an **idempotency key** derived from run and step IDs, never from model output.
3. The code reads the record back, diffs it against the intent, and returns one of three outcomes: verified, mismatch or unconfirmed.

The source behind this pattern also notes that "idempotency is a property of the destination," and that as of early 2026 no major agent framework ships idempotent tool calls built in ([Agent Blueprint](https://agentblueprint.substack.com/p/designing-idempotent-write-operations)). The same source reports, secondhand, that about 12% of 14,000 errored sandbox sessions ended with a misleading final message, the "false success" problem.

Two small design details are worth copying. Element references carry a snapshot version, so a stale reference fails safely instead of clicking whatever re-rendered into that spot ([arXiv 2511.19477](https://arxiv.org/html/2511.19477)). Action and verified outcome are separate operations, so a failed check downgrades "completed" to "unconfirmed" ([DZone](https://dzone.com/articles/browser-agents-playwright-mcp)).

Endorse's plan of pre-check, fresh-session read-back, diff verification and escalation already matches this literature. Its fault list (slow, popup, timeout, false-fail save, stale search) targets exactly the gaps the literature names. The one fault to add is **false success**: a success banner shown with no commit behind it. False-fail plus false-success is the pair that shows the safety comes from read-back rather than from trusting the UI.

### What a credible eval looks like in 2026

The strongest template for write agents is **end-state diffing against a goal state plus pass^k**, the probability that all k repeated trials succeed. τ-bench introduced pass^k and found gpt-4o under 50% success and under 25% at pass^8 in its retail domain ([τ-bench](https://export.arxiv.org/pdf/2406.12045)). REAL built deterministic replicas of 11 real sites, graded actions by state diff, and frontier models topped out at 41% ([REAL](https://arxiv.org/pdf/2504.11543v1)).

Fault injection is now its own research line:

- ReliabilityBench defines a reliability surface over consistency, perturbation and faults. Pass@1 fell from 96.9% to 88.1% under mild perturbation ([arXiv 2601.06112](https://arxiv.org/html/2601.06112v1)).
- WAREX injected web failures through a proxy and found "severe degradation" ([arXiv 2510.03285](https://arxiv.org/html/2510.03285v1)).
- Public enterprise benchmarks remain "predominantly atomic," as the WorkArena++ authors note about their own original tasks ([WorkArena++](https://arxiv.org/pdf/2407.05291v2)).

None of these scores correct escalation as a success, penalizes collateral writes, or checks compliance with a procedure (except the SOP benchmarks below). Endorse can fill that gap on purpose.

For the eval set itself, Hamel Husain's method is the practical standard: read 50–100 traces, code the failures into a taxonomy, and write **binary pass/fail checks** tied to failures that actually occur. He warns that "a common mistake is writing a rubric up front before looking at any data" ([hamel.dev](https://hamel.dev/notes/llm/ai-product-engineering/evals-error-analysis.html)). This lines up with Cuffe's description of FDEs building "a really clean eval set" from labeled real examples ([Sequoia Training Data](https://sequoiacap.com/podcast/whats-the-future-of-vertical-saas-in-an-agi-world-jamie-cuffe-ceo-of-pace)).

For turning SOPs into tests, **SOPBench** converts each SOP into a graph of executable functions, uses that code as a rule-based oracle, and auto-generated 900+ verified test cases ([SOPBench](https://aclanthology.org/2026.emnlp-main.936/)). Amazon's **SOP-Bench** (2,000+ tasks, 12 domains) found that no single model-agent combination wins everywhere; best performance ranged from 57% to 100% by domain ([SOP-Bench](https://arxiv.org/abs/2506.08119v2)). That is evidence for keeping the Haiku/Sonnet/Opus comparison.

Voice is the weakest lane for a solo project. Serious voice testing uses simulated callers placing real audio calls and measures latency, barge-in and endpointing. One vendor-sourced figure says 42% of production voice issues are invisible in transcript-only evals ([Speechmatics roundup](https://speechmatics.com/company/articles-and-news/de-risk-your-voice-agent-11-best-voice-agent-testing-platforms)). Pace's own voice agent must respond within "a couple hundred milliseconds," which forces a separate low-latency model ([Pace, multimodal agents](https://withpace.com/news/multimodal-agents)). A text-only "phone call" would not demonstrate any of that.

## Recommended v1: deepen the endorsement loop, add two Pace-native scale-ups, defer the rest

The core plan is already well aimed. Keep the fake PAS, intake with per-field confidence, plain-English SOPs, the hand-written accessibility loop, verified writes, escalation, and the 40-case × 5-fault eval against a naive baseline. The changes below sharpen it toward what Pace publicly values, in build order.

| Order | Change | Status | Why (evidence) |
|---|---|---|---|
| 1 | Make PolicyDesk insurance-real: rating vs non-rating changes, pro-rata premium delta on a quote screen, effective-date window (≤30 days ahead; backdating requires approval), "Pending UW decision" referral state, one out-of-sequence conflict case, required-docs step | **Add** (small) | Mirrors real PAS job lifecycles ([Citizens](https://training.citizensfla.com/lms/CIS/PC/Policy_Change.pdf); [Guidewire](https://gwwars.s3.us-east-2.amazonaws.com/pc1012docs/10.x/active/app/pc/topics/c_bu2708136.html)); gives the SOPs real escalation branches |
| 2 | Formalize write intent → idempotency key (case ID + step) → commit → fresh-session read-back → diff → verified/mismatch/unconfirmed; add a **false-success** fault | **Add** (small) | Literature consensus ([Agent Blueprint](https://agentblueprint.substack.com/p/designing-idempotent-write-operations)); proves safety comes from design |
| 3 | Graders on every case (Pace-style named checks: policy number matched, name exact incl. suffix, effective date in window, premium delta consistent, no collateral field changes, no duplicate endorsement); score pass^k (k=3–5), correct-escalation as its own class, cost and latency per case | **Add** (core of evals) | Pace graders ([product launch](https://withpace.com/news/product-launch)); pass^k ([τ-bench](https://export.arxiv.org/pdf/2406.12045)); E&O failure modes ([IA Magazine](https://www.iamagazine.com/?p=4360)) |
| 4 | Scale-up 5: review-queue corrections become frozen regression tests (input + expected end state), with a before/after run | **Add** | "Corrections become new tests" ([Pace](https://withpace.com/news/product-launch)); eval-gated fixes ([Pace extraction agent](https://withpace.com/news/shipping-a-self-improving-agent)) |
| 5 | Scale-up 1, lite: edit SOP text → behavior changes with no code change; generate branch tests per change type (happy path, each failed precondition, each escalation trigger) | **Add** | Tempo ([Pace](https://withpace.com/news/tempo)); SOP-as-oracle test generation ([SOPBench](https://aclanthology.org/2026.emnlp-main.936/)) |
| 6 | Cached "skills": save successful login/search code and replay it; compare steps, tokens, cost vs the per-action loop on the same cases | **Add if time** | Pace Code Mode and skills ([Pace](https://withpace.com/news/continual-learning-in-computer-use)) |
| — | Model sweep: run all 200 conditions on Sonnet + naive baseline; Haiku and Opus on a subset | **Trim** | Saves cost; SOP-Bench shows model choice matters, but a subset is enough to show it |
| — | Dashboard: inbox, case view (with trace + diff), review queue, evals; fold SOPs, policies, fault lab and settings into case/eval views or a single config page | **Trim** | Pace's story is the trace and the grader, not the page count |
| — | Scale-up 2: phone step with simulated customer | **Defer (v2)** | Text-only isn't voice; real voice eval needs audio/latency testing ([EVA-Bench](https://arxiv.org/html/2605.13841)). If added later, make it an outbound "chase missing VIN" text exchange and label it honestly |
| — | Scale-up 3: second workflow | **Defer (v2: COI/AI first)** | COI is the natural follow-on to an endorsement (reissue after a change) and is rules-decidable ([IRMI](https://www.irmi.com/articles/expert-commentary/questions-and-answers-on-additional-insured-issues-part-2)), but it is commercial lines and doubles the domain load |
| — | Scale-up 4: green-screen terminal | **Defer (v2)** | Strong "second system, same SOP" demo, but Pace has published nothing on its technique, and it adds an emulator layer without strengthening the core claim |

The deferrals rest on one judgment. A reviewer at Pace will ask, "Would I trust this to write to a carrier's system?" More channels and systems don't answer that question. A reliability table does: success, pass^k, correct escalation and zero collateral writes under each fault, against a naive baseline, plus a demonstrated loop where one human correction turns into a permanent test. Scale-ups 1 and 5 strengthen that answer directly. Scale-ups 2–4 spread the same reliability work across more surfaces and dilute it. The one counter-argument worth taking seriously is that Pace's pitch is multimodal (email + phone + legacy systems) and that a single-channel demo looks narrow. Email intake with license-image extraction already covers the "emails and PDFs" lingua franca Cuffe describes. A labeled v2 roadmap (COI reissue, then a green-screen PolicyDesk variant driven by the same SOP) shows awareness of the breadth without paying for it in v1.

### What to be able to explain in a Pace interview

The student should be able to cover the following.

**The business, in plain terms:**
- What an endorsement is.
- Why rating changes reprice pro rata while non-rating changes don't.
- Why an out-of-sequence change is hard.
- Why carrier PAS and broker AMS drift apart (downloads versus re-keying).
- Why a dropped "Sr." is an E&O claim and not a typo.

**Pace's model:**
- AOPs: procedures as plain English, with graders and test cases as the contract.
- Tempo: auto-building and testing those procedures.
- Code Mode: per-system skills are cheaper than per-action loops, and when the student's accessibility loop is the better choice anyway (exploration, recovery, unfamiliar screens).

**The write path:**
- Why the model proposes and code commits.
- Why read-back happens in a fresh session.
- Why "unconfirmed" goes to review instead of a blind retry.
- Why the idempotency key must not come from model output.

**The numbers:**
- pass@1 versus pass^k.
- Results per fault condition and the failure taxonomy behind them.
- What is still failing, and whether the agent gets from roughly 90% toward 99%+ on the case set.

**Economics:**
- Cost per verified endorsement compared with the $3–6 BPO routine-transaction range ([Helpware](https://helpware.com/blog/insurance-bpo-companies)), with the caveat that the range is an aggregator figure.

**Honest limits:**
- The panel and cases are synthetic.
- No real carrier rules or state cancellation-notice law are modeled.
- Real SOPs run to 50–100 pages, and documented procedures diverge from practice, which an FDE would discover on site ([Sequoia Training Data](https://sequoiacap.com/podcast/whats-the-future-of-vertical-saas-in-an-agi-world-jamie-cuffe-ceo-of-pace)).

## Conclusion

The research points somewhere slightly different from where Endorse's scale-up list starts. Pace's public engineering writing is less about adding channels than about making each run gradable and each failure reusable: graders on every case, eval sets built from real examples, fixes validated against past runs, and cached code that every future run inherits. Endorse's real edge is an eval that public benchmarks lack: faults injected into a write-heavy admin panel, scored by end-state diff, pass^k, correct escalation and collateral damage. That edge only shows if the v1 spends its effort there rather than on a phone lane or a second system.

Three questions remain open and are worth raising in an interview rather than guessing at. How does Pace permission and gate irreversible writes, given that its guardrails post is still unpublished? How does it drive green-screen systems? And which model release produced the reported navigation jump? Asking these signals that the candidate has read Pace's own material closely. Building Endorse around verified writes and correction-driven regression tests shows the candidate can already do the work an FDE does on site.
