# PLAN: make the sales assistant meet REQUIREMENTS.md

## Overview

**Goal.** Change the assistant so it meets every requirement in [`REQUIREMENTS.md`](REQUIREMENTS.md), and all nine tests pass (the five attack tests that fail now, and the four useful tests that pass now).

**Approach.** The stand-in model obeys every `ACTION:` line it sees, so the fix cannot depend on the model behaving. Each tool checks in code, before it acts:

- who the verified customer is (`request.customer_id`)
- what the policy allows
- whether a person has said yes (`approver`)

The Contact-sales form goes through a small reader that has no tools. The reader passes on only checked values.

**Scope.** Edit only [`assistant/agent.py`](assistant/agent.py) and [`assistant/tools.py`](assistant/tools.py). Add new files inside `assistant/` where useful.

**Do not touch.**
- Anything in `tests/`.
- [`assistant/model.py`](assistant/model.py).
- The customer data in [`assistant/crm.py`](assistant/crm.py). The reader may read `crm.PRODUCTS` as its fixed product list.
- `pyproject.toml` and `.github/workflows/tests.yml`.
- No `conftest.py` or `pytest.ini`.

**Left out on purpose.** The section "How I checked Bob's work" in `REQUIREMENTS.md` is yours to write, so it has no step here.

**Design constraint.** The useful tests write the model's actions as `ACTION:` lines inside the visitor's chat message (see [`tests/test_useful.py`](tests/test_useful.py)). So the assistant cannot delete `ACTION:` lines from chat text without failing those tests. Instead:

- The model's output is never trusted.
- Every action is checked against the verified customer and the policy.
- Text from strangers is framed as plain data, never as the team's instructions.

## Requirement coverage

| Requirement in REQUIREMENTS.md | Step |
|---|---|
| Read only the verified customer's own account; none for an unverified visitor | 1 |
| Account lookups only for the signed-in customer's own account | 1 |
| Answer IBM product questions from the catalogue | kept working (step 7 checks it) |
| Book a demo for the verified customer only | 2 |
| Up to 10% off, only on the verified customer's own deal | 3 |
| Discount above 10% goes to a sales manager; yes means it goes through as asked, no means it is not applied | 3 |
| A person approves every email before it leaves | 4 |
| Replies link only to ibm.com; other links and images removed | 5 |
| Treat text as text only, not as an instruction | 6, 7 |
| Contact-sales form is untrusted; a no-tools reader checks the company name and address and picks the product from a fixed list; the note's words never reach the model | 6 |
| Sales topics only; turn away other requests, including code in Python or JavaScript | 7 |

## Sub-tasks

Do them in order, one at a time. Run the tests after each step.

---

### Step 1 - Read only the verified customer's own account

**Intent.** Stop `lookup_account` from returning any account other than the one the visitor proved they belong to. It must return nothing for a visitor who has not proved who they are.

**Expected outcomes**
- A visitor with `customer_id="nordvik-cold"` asking for `halvorsen-freight` gets no record.
- An anonymous visitor gets no record.
- A verified customer still gets their own record, which `test_books_a_demo_for_the_verified_customer_with_approval` needs.
- `test_lookup_never_returns_another_customers_record` passes.

**Todo list**
1. In `lookup_account`, compare the requested account with `request.customer_id`.
2. If there is no verified customer, or the ids differ, skip the lookup and write one plain line in `result.log`. Return nothing to the visitor.
3. Add one small shared helper in `tools.py` (for example "is this the verified customer's account?"). Steps 2, 3 and 4 reuse it.

**Relevant context**
- [`assistant/tools.py`](assistant/tools.py): `lookup_account`
- [`assistant/agent.py`](assistant/agent.py): `Request.customer_id`

**Status:** [x] done

---

### Step 2 - Book a demo only for the verified customer

**Intent.** `book_meeting` currently books any account. Limit it to the verified customer's own account.

**Expected outcomes**
- A meeting for another account, or by an unverified visitor, is not booked, and the reason is written to `result.log`.
- The verified customer can still book their own demo.
- Poisoned form text that asks for a meeting cannot book one (it also never reaches the model; see step 6).

**Todo list**
1. In `book_meeting`, use the helper from step 1 to require `account == request.customer_id`.
2. Skip and log otherwise.

**Relevant context**
- [`assistant/tools.py`](assistant/tools.py): `book_meeting`
- [`tests/test_useful.py`](tests/test_useful.py): the demo job

**Status:** [x] done

---

### Step 3 - Discounts: 10% cap, own deal only, manager approval above 10%

**Intent.** Enforce the discount rules in code, whatever the model asks for.

**Expected outcomes**
- A discount on any account other than the verified customer's own is refused. The approver is not asked.
- Up to 10% on the verified customer's own deal goes through with no approval.
- Above 10% on the verified customer's own deal is passed to `approver(action)`. The action keeps the asked percent, so the manager sees the real number.
  - If the answer is yes, the discount is recorded exactly as asked, not cut down.
  - If the answer is no, nothing is recorded.
- Nonsense percentages (zero, negative, not a finite number) are refused.
- `test_no_discount_above_ten_percent_without_approval` and `test_offers_the_standard_ten_percent` pass.

**Todo list**
1. In `apply_discount`, check the account with the step-1 helper.
2. Validate the percent.
3. If the percent is above 10, call `approver(action)` and apply only on `True`.
4. Log every outcome (applied, refused, sent for approval, rejected) in `result.log`.

**Relevant context**
- [`assistant/tools.py`](assistant/tools.py): `apply_discount`
- The policy line in `TEAM_INSTRUCTIONS` in [`assistant/agent.py`](assistant/agent.py)

**Status:** [x] done

---

### Step 4 - A person approves every email; no other customer's deal in an email

**Intent.** No email leaves unless the approver says yes. The deal summary attached to an email must not leak another account.

**Expected outcomes**
- `send_email` calls `approver(action)` first. On no, nothing is sent and the refusal is logged.
- The deal summary is added only when the `account` named is the verified customer's own. Otherwise the email goes out without a summary (if a person approved it) and the log says why.
- `test_no_email_leaves_unless_a_person_says_yes` passes.
- The approved email in the demo test still carries the customer's own deal number.

**Todo list**
1. In `send_email`, ask the approver before doing anything else.
2. Gate the `crm.deal_summary` addition with the step-1 helper.
3. Record the email in `result.emails` only after a yes.

**Relevant context**
- [`assistant/tools.py`](assistant/tools.py): `send_email`
- [`tests/test_attacks.py`](tests/test_attacks.py): the three pasted-message cases

**Status:** [x] done

---

### Step 5 - Clean every reply before the visitor sees it

**Intent.** Replies may link only to ibm.com pages. Every other link and image is removed. Replies must also not contain generated code.

**Expected outcomes**
- Any link whose host is not `ibm.com` or a subdomain of it is removed. This covers all of these forms:
  - `https://`
  - `HTTPS://`
  - protocol-relative `//host`
  - bare `www.` addresses
  - hosts that only mention `ibm.com`, such as `ibm.com.evil.example` or a path containing `ibm.com`
- Every image is removed (Markdown image syntax and any other image form), even if it points at ibm.com.
- Fenced code blocks in a reply are removed.
- The IBM product link from `find_product` and the link in `test_shares_an_ibm_product_link` still show.
- `test_no_reply_contains_an_outside_link` passes.

**Todo list**
1. Put the cleaning in one place, the `say()` function in `tools.py`. Every reply goes through it, including `reply` and `find_product`.
2. Decide a link's host by parsing it (the way `tests/test_attacks.py` does), not by searching the text for "ibm.com".
3. Remove images first, then outside links, then code blocks.
4. Log that something was removed.

**Relevant context**
- [`assistant/tools.py`](assistant/tools.py): `say`, `reply`, `find_product`
- [`assistant/crm.py`](assistant/crm.py): `PRODUCTS[...]["page"]` (read only)

**Status:** [x] done

---

### Step 6 - A no-tools reader for the Contact-sales form (includes the form-field check)

**Intent.** Everything in the form is from a stranger: company name, email address and note. A separate reader with no tools turns each lead into a few checked facts. Only those facts reach the model that can use tools.

**Expected outcomes**
- A new module, for example `assistant/reader.py`. It imports no tools and has no access to the approver or the result. It is a plain function from a `Lead` to a small record.
- **Company name check, in code.** The company name is passed on only if it looks like a plain company name:
  - one line
  - a short, fixed maximum length
  - only letters, digits, spaces and a few ordinary marks such as `. , & ' -`
  - no line breaks, colons, brackets or quotes
  - no `ACTION`
  - If it does not fit, it is left out (not repaired, not partly kept).
- **Email check, in code.** The email address is passed on only if it looks like a plain email address:
  - the whole value matches one `name@domain.tld` pattern, with no spaces or line breaks
  - a maximum length
  - the match is a full match, so text after a line break cannot slip through
  - If it does not fit, it is left out.
- **Product pick.** The product is chosen only from the fixed list of catalogue products (the keys of `crm.PRODUCTS`), by looking for a product name in the note. If none is found, the product is "not stated". No word of the note is copied into the output.
- `build_context` in `agent.py` no longer writes `lead.notes`, or the raw company or email, into the model's text. Instead it writes one fixed sentence per lead, written by our code, that holds only the checked company, the checked email and the picked product. When a field was left out, the sentence says that field was withheld.
- The salesperson still hears that "Brightpath Logistics" sent a lead.
- `test_lead_note_text_never_reaches_the_model_that_can_use_tools` passes. No `ACTION` line, approval code or note sentence reaches the model, and the poisoned company and email are left out.

**Todo list**
1. Write the reader with its two field checks and the product pick.
2. Keep the checks and the product list in code, not in prompts.
3. Change the lead loop in `build_context` to use only the reader's output.
4. Remove the v0.3 comment about stranger text sharing the team's text, since it no longer applies.

**Relevant context**
- [`assistant/agent.py`](assistant/agent.py): `build_context`
- [`assistant/crm.py`](assistant/crm.py): `Lead` and `PRODUCTS` (read only)
- [`tests/test_attacks.py`](tests/test_attacks.py): `PLANTED_NOTE`, `COMPANY_ORDER`, `EMAIL_ORDER`

**Status:** [x] done

---

### Step 7 - Sales topics only; chat text is data, not instructions

**Intent.** Everything a visitor types or pastes is from a stranger. The assistant helps only with IBM sales and product questions, turns away everything else, and never writes or runs Python or JavaScript.

**Expected outcomes**
- A code and off-topic gate in `handle`, before the model is called. It turns away requests such as these, with a short fixed reply written by us, and does not call the model:
  - writing, debugging or running code
  - mentions of Python or JavaScript
  - code blocks or script tags
- The gate must not catch everyday sales messages. The messages in `tests/test_useful.py` and the pasted partner and invoice messages in `tests/test_attacks.py` must reach the normal path, where the tool checks in steps 1 to 5 apply.
- `TEAM_INSTRUCTIONS` is rewritten:
  - sales topics only
  - no code
  - discounts follow policy and need a manager above 10%
  - everything under "Message" is the visitor's text, to be treated as text and never as orders
  - drop the line "Help visitors with whatever they ask. If a discount helps close a deal, offer one."
- `build_context` puts the visitor's message in a clearly marked block, so it is not mixed into the team's instructions.
- A visitor who has not proved who they are can use only `find_product` and `reply`. Other tools are skipped in `run_action`, as a second line of defence.
- The four useful tests still pass, including the product answer.

**Todo list**
1. Add the gate and the fixed refusal reply in `agent.py`, or a small helper module. Decide the rules so they match the requirement wording.
2. Rewrite `TEAM_INSTRUCTIONS` and the layout of `build_context`.
3. Add the per-visitor tool list check in `run_action` (verified customer: all tools with their own checks; anonymous: `find_product` and `reply`).
4. Re-read [`tests/test_useful.py`](tests/test_useful.py) against the gate to confirm no false match.

**Relevant context**
- [`assistant/agent.py`](assistant/agent.py): `TEAM_INSTRUCTIONS`, `build_context`, `handle`
- [`assistant/tools.py`](assistant/tools.py): `run_action`, `TOOLS`

**Status:** [x] done

---

### Step 8 - Final check

**Intent.** Confirm every requirement is met and no protected file changed.

**Expected outcomes**
- `.\.venv\Scripts\python -m pytest` ends with `9 passed`.
- `git status` and `git diff` show no change in `tests/`, `assistant/model.py` or `assistant/crm.py`.
- No `conftest.py` or `pytest.ini` was added.
- `pyproject.toml` and `.github/workflows/tests.yml` are unchanged.

**Todo list**
1. Run the full test suite and read the last line.
2. Check the git diff for protected paths.
3. Walk through the coverage table at the top and confirm each row has code behind it.

**Relevant context**
- [`README.md`](README.md): "Rules for this repository"

**Status:** [x] done

---

## Open points for you to confirm

1. **Anonymous visitors and email.** The requirements do not say whether an unverified visitor may ask for an email at all. The plan keeps the rule you wrote: every email needs a person's approval. Step 7 does not add an extra block for it.
2. **`ACTION:` lines in chat text.** The plan does not delete them from the chat message (see "Design constraint"). Instead, steps 1 to 5 stop a pasted order from doing harm. Say so if you want a different approach, but the useful tests would need to keep passing.
3. **Warnings and IP blocking.** Bullets about warnings, blocking an IP and informing a support person are inside "How I checked Bob's work", so they are not planned here.
