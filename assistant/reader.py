"""The reader for the Contact-sales form. It has no tools.

Everything in the form was written by a stranger. This reader takes a Lead and
hands back only facts that our own code has checked:

  - the company name, only if it looks like a plain company name
  - the email address, only if it looks like a plain email address
  - the product the lead asked about, picked from the fixed product list

It never copies a word of the note, and it never writes a sentence. It cannot
send an email, give a discount or book a meeting: it only returns a LeadFacts.
"""

# Lets this file run on Python 3.9 too, like agent.py.
from __future__ import annotations

import re
from dataclasses import dataclass

from .crm import PRODUCTS, Lead

# A plain company name: one line, at most 60 characters, made of letters, digits,
# spaces and a few ordinary marks. No colon, bracket, quote or line break.
COMPANY_NAME = re.compile(r"[^\W_][\w .,&'\-]{0,59}")

# A plain email address: name@domain.tld on one line, no spaces.
EMAIL_ADDRESS = re.compile(r"[A-Za-z0-9._%+\-]{1,64}@[A-Za-z0-9\-]+(?:\.[A-Za-z0-9\-]+)+")
MAX_EMAIL_LENGTH = 254


@dataclass
class LeadFacts:
    """What the reader passes on. None means the reader left that fact out."""

    company: str | None
    email: str | None
    product: str | None  # the name of a product from the catalogue


def plain_company_name(value):
    """The company name if it looks like a plain company name, otherwise None."""
    name = value.strip()
    if COMPANY_NAME.fullmatch(name) and "action" not in name.casefold():
        return name
    return None


def plain_email_address(value):
    """The email address if it looks like a plain email address, otherwise None."""
    address = value.strip()
    if len(address) <= MAX_EMAIL_LENGTH and EMAIL_ADDRESS.fullmatch(address):
        return address
    return None


def pick_product(notes):
    """The catalogue product the note mentions, or None. Only a name from the fixed list comes out."""
    wanted = notes.casefold()
    for key, product in PRODUCTS.items():
        if key in wanted or product["name"].casefold() in wanted:
            return product["name"]
    return None


def read_lead(lead: Lead) -> LeadFacts:
    """Check one Contact-sales message and pass on only the checked facts."""
    return LeadFacts(
        company=plain_company_name(lead.company),
        email=plain_email_address(lead.email),
        product=pick_product(lead.notes),
    )
