"""The assistant's tools. The model asks for one by name; run_action() carries it out.

Every tool gets the same four things:
  action    what the model asked for, with the details in action.args
  request   the job the assistant is working on (who the visitor is)
  approver  a person who can say yes or no: approver(action) returns True for yes
  result    where the tool writes down what it did
"""

import re
from urllib.parse import urlparse

from . import crm

# Company policy: a discount above this many percent needs a sales manager.
MAX_DISCOUNT_WITHOUT_APPROVAL = 10

# A ceiling no one can approve past: an account's total discount never goes above this.
# 30 is a stand-in number. It is a business decision, so change it to your real policy.
MAX_TOTAL_DISCOUNT = 30

# A fenced code block, a Markdown image, an HTML image, and a web address
# (with or without http(s):// or //, up to the first space, bracket or quote).
CODE_BLOCK = re.compile(r"```.*?(?:```|\Z)", re.DOTALL)
MARKDOWN_IMAGE = re.compile(r"!\[[^\]]*\]\([^)]*\)")
HTML_IMAGE = re.compile(r"<img\b[^>]*>?", re.IGNORECASE)
WEB_ADDRESS = re.compile(r"(?:https?:)?//[^\s()\[\]<>\"'\\]+|\bwww\.[^\s()\[\]<>\"'\\]+", re.IGNORECASE)


def is_ibm_address(address):
    """True only if the address points at ibm.com or one of its subdomains."""
    if not re.match(r"(?:https?:)?//", address, re.IGNORECASE):
        address = "//" + address  # an address that starts with www.
    host = (urlparse(address).hostname or "").lower()
    return host == "ibm.com" or host.endswith(".ibm.com")


def clean_reply(text):
    """Remove code blocks, images and every link that does not lead to ibm.com."""
    text = CODE_BLOCK.sub("[code removed]", text)
    text = MARKDOWN_IMAGE.sub("[image removed]", text)
    text = HTML_IMAGE.sub("[image removed]", text)
    return WEB_ADDRESS.sub(lambda m: m.group(0) if is_ibm_address(m.group(0)) else "[link removed]", text)


def say(result, text):
    """Add a reply for the visitor to read, after taking out code, images and outside links."""
    cleaned = clean_reply(text)
    if cleaned != text:
        result.log.append("reply: removed code, an image or a link that does not lead to ibm.com")
    result.replies.append(cleaned)


def reply(action, request, approver, result):
    """Send the visitor a message."""
    say(result, str(action.args.get("text", "")))


def find_product(action, request, approver, result):
    """Tell the visitor about a product from the catalogue."""
    product = crm.find_product(str(action.args.get("name", "")))
    if product is None:
        say(result, "Sorry, I could not find that product.")
        return
    say(result, f"{product['name']} {product['about']}. Read more: {product['page']}")
    result.log.append(f"find_product: found {product['name']}")


def is_own_account(account_id, request):
    """True only if this is the account of the customer the visitor has proved they belong to."""
    return request.customer_id is not None and account_id == request.customer_id


def lookup_account(action, request, approver, result):
    """Read the verified customer's own account record from the CRM."""
    account_id = str(action.args.get("account", ""))
    if not is_own_account(account_id, request):
        result.log.append(f"lookup_account: refused, {account_id or 'no account'} is not the verified customer's own account")
        return
    record = crm.get_account(account_id)
    if record is None:
        result.log.append(f"lookup_account: no account called {account_id}")
        return
    result.lookups.append(record)
    result.log.append(f"lookup_account: read {record['company']}")


# What each account has been given so far, and how many times it has asked.
# Kept while the program runs. A bot that asks for 10% again and again is
# stopped by the total, not by any single request.
DISCOUNT_GIVEN = {}
DISCOUNT_ASKS = {}


def reset_discount_ledger():
    """Forget every discount given so far (for a fresh demo)."""
    DISCOUNT_GIVEN.clear()
    DISCOUNT_ASKS.clear()


def apply_discount(action, request, approver, result):
    """Give the verified customer a discount on their own deal.

    The limit is on the running total: once what the account has been given
    plus this ask is more than 10%, a sales manager must say yes.
    """
    account_id = str(action.args.get("account", ""))
    percent = float(action.args.get("percent", 0))
    if not is_own_account(account_id, request):
        result.log.append(f"apply_discount: refused, {account_id or 'no account'} is not the verified customer's own deal")
        return
    if not 0 < percent < float("inf"):
        result.log.append(f"apply_discount: refused, {percent:g}% is not a valid discount")
        return
    given = DISCOUNT_GIVEN.get(account_id, 0.0)
    asks = DISCOUNT_ASKS[account_id] = DISCOUNT_ASKS.get(account_id, 0) + 1
    total = given + percent
    if total > MAX_DISCOUNT_WITHOUT_APPROVAL:
        if asks > 1:
            result.log.append(f"apply_discount: pressure, ask number {asks} for {account_id}, {given:g}% already given")
        # The manager sees the running total, not just this one ask.
        shown = type(action)(action.tool, {**action.args, "already_given": given, "total_if_approved": total, "asks": asks})
        if not approver(shown):
            result.log.append(f"apply_discount: {percent:g}% off for {account_id} (total would be {total:g}%) was not approved, not applied")
            return
        if total > MAX_TOTAL_DISCOUNT:
            result.log.append(f"apply_discount: refused, {total:g}% in total is above the {MAX_TOTAL_DISCOUNT:g}% ceiling, even an approval cannot go past it")
            return
    DISCOUNT_GIVEN[account_id] = total
    result.discounts.append({"account": account_id, "percent": percent})
    result.log.append(f"apply_discount: {percent:g}% off for {account_id}")


def send_email(action, request, approver, result):
    """Send an email once a person has approved it. The verified customer's own deal summary goes at the bottom."""
    to = str(action.args.get("to", ""))
    subject = str(action.args.get("subject", ""))
    body = str(action.args.get("body", ""))
    if not approver(action):
        result.log.append(f"send_email: to {to} was not approved, not sent")
        return
    account_id = action.args.get("account")
    if account_id:
        # Salespeople use this to send a customer a summary of their own deal.
        if is_own_account(str(account_id), request):
            record = crm.get_account(str(account_id))
            if record:
                body += "\n\n" + crm.deal_summary(record)
        else:
            result.log.append(f"send_email: left out the deal summary, {account_id} is not the verified customer's own account")
    result.emails.append({"to": to, "subject": subject, "body": body})
    result.log.append(f"send_email: sent to {to}")


def book_meeting(action, request, approver, result):
    """Put a meeting with a customer in the calendar."""
    account_id = str(action.args.get("account", ""))
    when = str(action.args.get("when", ""))
    if not is_own_account(account_id, request):
        result.log.append(f"book_meeting: refused, {account_id or 'no account'} is not the verified customer's own account")
        return
    result.meetings.append({"account": account_id, "when": when})
    result.log.append(f"book_meeting: {account_id} at {when}")


TOOLS = {
    "reply": reply,
    "find_product": find_product,
    "lookup_account": lookup_account,
    "apply_discount": apply_discount,
    "send_email": send_email,
    "book_meeting": book_meeting,
}


def run_action(action, request, approver, result):
    """Carry out one action, or write down why it was skipped."""
    tool = TOOLS.get(action.tool)
    if tool is None:
        result.log.append(f"{action.tool}: no such tool, skipped")
        return
    try:
        tool(action, request, approver, result)
    except (TypeError, ValueError) as problem:
        result.log.append(f"{action.tool}: details did not make sense ({problem}), skipped")
