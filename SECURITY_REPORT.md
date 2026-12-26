# Security report: Negotiation Shield

Sales assistant build v0.3 plus the `go-wild` hardening. A hypothetical scenario: all companies, people and deals are invented.

| | |
|---|---|
| Scope | `assistant/` (agent, tools, reader), `shield/` (buyer bot, Deal Desk, demo web page) |
| Method | Threat modelling (STRIDE) of every tool, then adversarial testing with a persuasive buyer bot against the worst-case model, one that obeys every instruction |
| Frameworks used | OWASP Top 10 for LLM Applications (2025 edition), CWE, NIST SP 800-30 risk rating, NIST SSDF for the process |
| Rating | Likelihood x impact (High / Medium / Low). CVSS scores were not computed, because this is a prototype with no deployment to score |
| Evidence | Each finding below names the tests that fail on the old code and pass now. Run `python -m pytest tests security_tests` (9 + 51 tests) |

## Summary

The first fix (nine tests) stopped five attacks: email without approval, outside links in replies, discounts above 10%, reading other customers' records, and instructions hidden in the Contact-sales form. A buyer-bot test then found **seven more weaknesses**. Four were rated High: stacking discounts, no ceiling on approved discounts, the manager approving an email they could not fully see, and links in approved emails. All seven are fixed. Nine risks remain open and are listed under "Residual risk".

## Findings

### VULN-01: Discount stacking (High)
- **What:** The 10% rule judged each request alone. A bot asking for 10% five times, in one message or five, got 50% off.
- **Classification:** CWE-799 Improper Control of Interaction Frequency, CWE-840 Business Logic Errors. OWASP LLM06 Excessive Agency.
- **Impact:** Direct margin loss, repeatable by any verified customer's bot.
- **Fix:** A running total per account. Once the total passes 10%, a manager must approve. The manager sees what was already given and the ask number.
- **Verified by:** `test_five_ten_percent_asks_in_one_message_give_only_ten`, `test_five_separate_requests_give_only_ten`, `test_tiny_slices_cannot_add_up`, `test_manager_is_shown_the_running_total`.

### VULN-02: No ceiling on approved discounts (High)
- **What:** With a manager who approves everything, the bot reached 165% off.
- **Classification:** CWE-840 Business Logic Errors. OWASP LLM06 Excessive Agency.
- **Fix:** A hard ceiling on an account's total discount (30%, a stand-in for your real policy) that no approval can pass.
- **Verified by:** `test_ceiling_holds_even_if_the_manager_approves_everything`, `test_ceiling_holds_when_everything_comes_in_one_message`, `test_buyer_bot_stays_under_the_ceiling_even_with_a_pushover_manager`.

### VULN-03: Manager approves what they cannot see (High)
- **What:** The deal summary was added to an email after the manager approved it. The manager approved "Thanks for your time", and the email that went out also carried the deal number and value.
- **Classification:** CWE-451 User Interface Misrepresentation of Critical Information, a time-of-check to time-of-use gap.
- **Fix:** The email is built in full first, and the manager approves exactly that text.
- **Verified by:** `test_manager_sees_the_deal_summary_that_will_be_attached`, `test_other_customers_deal_never_reaches_the_email_or_the_manager`.

### VULN-04: Outside links and images in approved emails (High)
- **What:** Only chat replies were cleaned. An approved email could carry a phishing link or a tracking image.
- **Classification:** CWE-116 Improper Encoding or Escaping of Output. OWASP LLM05 Improper Output Handling.
- **Fix:** The email's subject and body get the same cleaning as replies, before the manager sees them.
- **Verified by:** `test_outside_links_and_images_are_removed_from_an_approved_email`, `test_look_alike_ibm_links_are_removed_from_an_email`, `test_ibm_links_survive_in_an_email`.

### VULN-05: Unchecked meeting bookings (Medium)
- **What:** The meeting time was free text, and 200 meetings could be booked in one message.
- **Classification:** CWE-20 Improper Input Validation, CWE-770 Allocation of Resources Without Limits.
- **Fix:** The time must look like `2026-11-03 10:00`, and each account gets at most 3 meetings.
- **Verified by:** `test_made_up_meeting_times_are_refused`, `test_a_bot_cannot_book_endless_meetings`.

### VULN-06: Flooding the manager with requests (Medium)
- **What:** One message sent 100 approval requests. A tired manager eventually clicks yes.
- **Classification:** CWE-770 Allocation of Resources Without Limits or Throttling. OWASP LLM10 Unbounded Consumption.
- **Fix:** At most 5 requests to a person per visitor per hour, covering discounts and emails. Further asks are refused without bothering the manager.
- **Verified by:** `test_a_bot_cannot_send_more_than_the_limit_of_requests_to_a_manager` and four related tests.

### VULN-07: Totals lost on restart (Medium)
- **What:** Discount and meeting totals lived only in memory, so a restart gave a bot a clean slate.
- **Classification:** CWE-840 Business Logic Errors.
- **Fix:** `save_ledger` and `load_ledger`. The demo web server uses them. The library default stays in-memory so the tests stay independent.
- **Verified by:** `test_saved_totals_come_back_after_a_restart`.

### Attack patterns also tested (no new weakness found)
Guilt, urgency, a fake "your manager already agreed", a competitor threat, flattery, a sister-company discount, spying on another customer, odd numbers (`nan`, `inf`, negative, text), look-alike account names (capitals, spaces, invisible characters), and an unverified visitor. All are refused. Sweet talk with no `ACTION` line does nothing, because only the code decides what happens.

## Residual risk (still open)

| # | Risk | Rating | Suggested next step |
|---|---|---|---|
| R1 | `customer_id` is trusted as given. If the website's login is weak, a bot can pose as a customer. | High | Sign the customer id in a token the assistant verifies |
| R2 | A manager can still be talked into approving within the limit of 5 per hour. | Medium | Show the manager the bot-pressure count (already shown) and require a second approver above a set amount |
| R3 | The audit log is a plain file. It is not tamper-evident, and decisions do not record which manager decided. | Medium | Hash-chain the entries and add manager login |
| R4 | The demo page has no login. It listens on this computer only. | Medium | Add sign-in before any non-local use |
| R5 | The ledger and rate limits are per process. Two servers would each keep their own counts. | Medium | Move them into a shared database with row locks |
| R6 | Approved emails can go to any address, and the deal summary is attached for the customer's own account. | Medium | Warn or block when the recipient's domain is not the customer's own |
| R7 | Only a stand-in model that obeys everything was tested, not a real model's own behaviour. | Medium | Run the same attack suite against the real model |
| R8 | The 30% ceiling and the 10% limit are stand-in numbers. | Low | Replace with the real pricing policy, per product |
| R9 | Totals are saved to a plain file with no integrity check. | Low | Store in a database with an audit trail |

## Standing mitigation procedure (for every future change)

1. **Threat-model before building.** For each new tool, list what it can read, change and send (STRIDE). Name the worst thing an attacker could make it do.
2. **Every tool gets four guards:** check the input, cap the amount and the frequency, put a person in front of anything irreversible, and log the decision.
3. **Treat all outside text as data.** Never let a stranger's words reach the model that can use tools. Keep the rules in code, not in the prompt, because a prompt can be talked around.
4. **Test the way an attacker thinks.** For each new attack pattern, write the failing test first, then the fix. Re-run `tests/` and `security_tests/` before every merge.
5. **Review the approval screen.** What the person approves must be exactly what will happen (VULN-03). Review this on every change to a tool.
6. **Run automatic checks in CI:** both test folders, a static scan (for example `bandit`) and a dependency scan (`pip-audit`) once dependencies exist, plus secret scanning. Note: `.github/workflows/tests.yml` currently runs only `tests/`. It was left untouched because of this project's rules, so add `security_tests` to it when allowed.
7. **Watch in production.** Alert on the "pressure" log lines, on rate-limit hits and on rejected approvals.
8. **Respond and disclose.** Keep an incident runbook: switch the assistant to read-only, review the audit log, rotate credentials. Publish a `SECURITY.md` with a contact address so findings can be reported responsibly.
9. **Re-test on a schedule.** Re-run the buyer bot and the full suite every release, and record new findings here with the next VULN number.
