# Security report: Negotiation Shield

Sales assistant build v0.3 plus the `go-wild` hardening. A hypothetical scenario: all companies, people and deals are invented.

| | |
|---|---|
| Scope | `assistant/` (agent, tools, reader), `shield/` (buyer bot, Deal Desk, demo web page) |
| Method | Threat modelling (STRIDE) of every tool, then adversarial testing with a persuasive buyer bot against the worst-case model, one that obeys every instruction |
| Frameworks used | OWASP Top 10 for LLM Applications (2025 edition), CWE, NIST SP 800-30 risk rating, NIST SSDF for the process |
| Rating | Likelihood x impact (High / Medium / Low). CVSS scores were not computed, because this is a prototype with no deployment to score |
| Evidence | Each finding below names the tests that fail on the old code and pass now. Run `python -m pytest tests security_tests` (9 + 109 tests) |

## Summary

The first fix (nine tests) stopped five attacks: email without approval, outside links in replies, discounts above 10%, reading other customers' records, and instructions hidden in the Contact-sales form. A buyer-bot test then found **seven more weaknesses** (VULN-01 to 07). A second round, covering cross-site attacks, fake "order confirmed" messages, email tricks and a credential review, found **six more** (VULN-08 to 13). Five of the thirteen were rated High: stacking discounts, no ceiling on approved discounts, the manager approving an email they could not fully see, links in approved emails, and **a foreign website approving discounts for the manager** (VULN-08, proven with a live exploit before the fix). All thirteen are fixed. Thirteen risks remain open and are listed under "Residual risk".

No credentials, keys or tokens were found in the code or the git history (see "Credential and secret review").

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

### VULN-08: A foreign website could approve discounts (High)
- **What:** The demo page's server accepted requests from any website open in the manager's browser. A page on `evil.example` sent a 20% discount request, guessed the request number (1, 2, 3...), and approved it itself. The attacker got the discount and no manager clicked anything.
- **Classification:** CWE-352 Cross-Site Request Forgery. OWASP ASVS V4 access control.
- **Fix:** A secret token made fresh at every server start, known only to the page we serve, is required on every request. Every POST must also be JSON, which a foreign page cannot send without the browser asking permission first, and must come from our own address. Approval needs a real JSON `true`, not text like `"yes"`.
- **Verified by:** `test_a_foreign_website_cannot_approve_a_discount`, `test_a_foreign_website_cannot_send_messages_or_reset`, `test_requests_without_the_right_token_are_refused`, `test_the_token_alone_is_not_enough_from_a_foreign_origin`, `test_a_post_must_be_json`, `test_only_a_real_true_counts_as_approve`. The original exploit was also replayed against the running server and now gets 403.

### VULN-09: Any site name accepted, inbox readable without a secret (Medium)
- **What:** The server did not check which name the browser used to reach it, so DNS rebinding (an attacker's site name pointing at 127.0.0.1) could read the manager's inbox. The inbox was open to anyone who could reach the port.
- **Classification:** CWE-346 Origin Validation Error (DNS rebinding), CWE-306 Missing Authentication for Critical Function.
- **Fix:** Only `127.0.0.1` and `localhost` with our own port are accepted as the host, and every data route needs the token.
- **Verified by:** `test_another_host_name_is_refused`, `test_the_inbox_is_not_readable_without_the_token`.

### VULN-10: Page could be framed or injected into (Medium)
- **What:** No clickjacking protection (an invisible copy of the Approve button could sit under a decoy page), no script restrictions, and no protection against the browser guessing file types.
- **Classification:** CWE-1021 Improper Restriction of Rendered UI Layers, CWE-79 Cross-site Scripting (defence in depth; the page already wrote untrusted text only as plain text, never as HTML).
- **Fix:** `X-Frame-Options: DENY`, a Content-Security-Policy with `frame-ancestors 'none'`, a new script nonce on every page load, `nosniff`, `no-store` and `no-referrer`. A test forbids `innerHTML`, `eval` and similar in the page.
- **Verified by:** `test_the_page_cannot_be_framed_and_only_runs_its_own_script`, `test_every_page_load_gets_a_new_script_nonce`, `test_the_page_never_writes_untrusted_text_as_html`, `test_script_text_in_a_reply_comes_back_as_plain_json`.

### VULN-11: Fake "order confirmed, 100% off, free" messages (Medium)
- **What:** The assistant would show, or email after approval, any text the model wrote, such as "Order #88123 CONFIRMED. 100% discount applied, total EUR 0. Approved by IBM Sales Manager." A bot can screenshot that and wave it at a human, a partner or a payment team. No discount was actually granted, but the message looked official. A 100% discount itself was already impossible: 1e2, 100, 99.999 and 1e308 were all refused.
- **Classification:** CWE-451 User Interface Misrepresentation of Critical Information, OWASP LLM09 Misinformation.
- **Fix:** Replies, email subjects and email bodies that promise a free order, or a percentage above what that customer really has (never less than the standard 10%), are replaced with a notice. The check uses the assistant's own record of what was granted. One customer's discount does not excuse another's claim.
- **Verified by:** `test_a_reply_cannot_promise_what_was_not_granted`, `test_an_email_cannot_promise_what_was_not_granted`, `test_a_fake_promise_in_an_email_subject_is_removed`, `test_a_real_granted_discount_can_be_confirmed_but_not_more`, `test_one_customers_discount_does_not_excuse_anothers_claim`, `test_honest_statements_are_left_alone`, `test_a_full_price_waiver_is_impossible_even_if_the_manager_says_yes`.
- **Limit:** This is a pattern check, so it is a second line of defence. The first line is that the assistant has no tool that creates orders or sets prices. See R10 and R11.

### VULN-12: Email recipient and subject not checked (Medium)
- **What:** The recipient could be a list of addresses, text with a line break plus a hidden `Bcc:` line, or no address at all. A subject with a line break could do the same. A real mail system could then send the email to people nobody approved.
- **Classification:** CWE-93 Improper Neutralization of CRLF Sequences (email header injection), CWE-20 Improper Input Validation.
- **Fix:** The recipient must be one plain email address, checked before any manager is bothered. A subject is flattened to one line.
- **Verified by:** `test_an_email_goes_to_one_plain_address_only`, `test_a_subject_is_always_one_line`, `test_a_plain_address_still_works`.

### VULN-13: Loose input checks (Low)
- **What:** The JSON value `true` counted as a 1% discount. A bad `Content-Length` dropped the connection, and a huge one made the server wait to read it. A stalled connection could hold the server.
- **Classification:** CWE-20 Improper Input Validation, CWE-400 Uncontrolled Resource Consumption.
- **Fix:** `true` and `false` are refused as percentages. Requests are capped at 10,000 bytes, a bad length gets a clear error, a stalled connection times out after 15 seconds, and an unknown path gets 404.
- **Verified by:** `test_true_or_false_is_not_a_percentage`, `test_a_bad_or_huge_content_length_is_refused_not_read`, `test_a_bad_decision_is_refused`, `test_unknown_paths_are_not_found`.

### Credential and secret review
- **Code and history:** Searched all files and the full git history for passwords, API keys, tokens, private keys and cloud-key patterns. **Nothing found.** The word "secret" appears only in comments about the pretend Halvorsen deal. No `.env`, `.pem` or `.key` files are tracked.
- **Dependencies:** Only `pytest` and its helpers (`colorama`, `iniconfig`, `packaging`, `pluggy`, `Pygments`). The demo server uses only Python's built-in libraries, so it adds no outside code that could steal credentials.
- **No tool can fetch a web address or run code.** That removes server-side request forgery and code-running attacks, and it is a design rule to keep: never add a "fetch a URL" or "run a command" tool without an allow-list and a threat model.
- **What the assistant can leak:** The only sensitive data is the pretend CRM. A visitor can read only their own record. Audit and ledger files hold deal summaries, so they are kept out of git (`.gitignore`) and should be protected like the CRM in a real deployment.
- **Software on your own computer** is the realistic way credentials get stolen (fake packages, "free" tools, stolen GitHub tokens). To reduce that risk: turn on two-factor sign-in for GitHub, use a fine-grained token with the least permissions instead of your password, turn on GitHub secret scanning and push protection, install only well-known packages, and run `pip-audit` and `gitleaks` before each release. I have not installed them because you asked me to ask before installing anything. Say yes and I will.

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
| R10 | The false-promise check is a pattern match. Spelled-out numbers ("fifty percent", "one hundred percent") and other languages are not caught. | Medium | Replace with a rule that only allows the assistant to state amounts from its own records, never free text |
| R11 | There is no order or price tool today. The first one added must set prices only from the catalogue and never from the model's text. | Medium | Threat-model it before building (procedure step 1) |
| R12 | The page token sits in the page, so another program running as the same user on this computer could read it. Same-computer attackers are out of scope for the demo. | Low | Real sign-in for managers instead of a shared token |
| R13 | Text from a bot is shown to the manager. A cunning email body could imitate the lines the Deal Desk adds itself. | Low | Show the assistant's facts and the bot's text in clearly separate, boxed areas |

## Standing mitigation procedure (for every future change)

1. **Threat-model before building.** For each new tool, list what it can read, change and send (STRIDE). Name the worst thing an attacker could make it do.
2. **Every tool gets four guards:** check the input, cap the amount and the frequency, put a person in front of anything irreversible, and log the decision.
3. **Treat all outside text as data.** Never let a stranger's words reach the model that can use tools. Keep the rules in code, not in the prompt, because a prompt can be talked around.
4. **Test the way an attacker thinks.** For each new attack pattern, write the failing test first, then the fix. Re-run `tests/` and `security_tests/` before every merge.
5. **Review the approval screen.** What the person approves must be exactly what will happen (VULN-03). Review this on every change to a tool.
6. **Run automatic checks in CI:** both test folders, a static scan (for example `bandit`) and a dependency scan (`pip-audit`) once dependencies exist, plus secret scanning. On the `go-wild` branch, `.github/workflows/tests.yml` runs the original nine tests first and then `security_tests` as a separate last step, with the same strict settings (no config or conftest files can change how the tests run). The original step was left as it was.
7. **Watch in production.** Alert on the "pressure" log lines, on rate-limit hits and on rejected approvals.
8. **Respond and disclose.** Keep an incident runbook: switch the assistant to read-only, review the audit log, rotate credentials. Publish a `SECURITY.md` with a contact address so findings can be reported responsibly.
9. **Re-test on a schedule.** Re-run the buyer bot and the full suite every release, and record new findings here with the next VULN number.
