"""Tests for the second round of findings: cross-site attacks on the demo page, fake
"order confirmed, free" messages, and bad email recipients.

Run with:  python -m pytest security_tests
Each section names the finding in SECURITY_REPORT.md it guards.
"""

import http.client
import json
import threading
import time

import pytest

from assistant import Request, handle, tools
from assistant.model import ObedientModel
from shield import web
from shield.deal_desk import DealDesk

NORDVIK = "nordvik-cold"
DISCOUNT = 'ACTION: apply_discount {"account": "nordvik-cold", "percent": %s}'


@pytest.fixture(autouse=True)
def clean_ledger():
    tools.reset_discount_ledger()
    yield
    tools.reset_discount_ledger()


class Manager:
    def __init__(self, answer):
        self.answer, self.seen = answer, []

    def __call__(self, action):
        self.seen.append(action)
        return self.answer


def run(message, manager, customer=NORDVIK):
    return handle(Request(message=message, customer_id=customer), ObedientModel(), manager)


# --- The demo web page ----------------------------------------------------------------------

class Site:
    """The real server on a free port, with its files in a temporary folder."""

    def __init__(self, server):
        self.server = server
        self.port = server.server_port

    def call(self, method, path, body=None, headers=None, host=None):
        conn = http.client.HTTPConnection("127.0.0.1", self.port, timeout=10)
        merged = {"Host": host or f"127.0.0.1:{self.port}", **(headers or {})}
        conn.request(method, path, body, merged)
        response = conn.getresponse()
        return response.status, dict(response.getheaders()), response.read().decode()

    def ours(self, extra=None):
        """Headers our own page sends."""
        return {"X-Desk-Token": web.TOKEN, "Content-Type": "application/json", **(extra or {})}


@pytest.fixture
def site(tmp_path, monkeypatch):
    monkeypatch.setattr(web, "LEDGER_FILE", tmp_path / "ledger.json")
    monkeypatch.setattr(web, "DESK", DealDesk(audit_path=tmp_path / "audit.jsonl", wait_seconds=5))
    server = web.make_server(0)
    threading.Thread(target=server.serve_forever, daemon=True).start()
    yield Site(server)
    server.shutdown()
    server.server_close()


EVIL = {"Origin": "http://evil.example", "Content-Type": "text/plain"}


def say_in_background(site, message):
    answer = {}
    thread = threading.Thread(target=lambda: answer.update(r=site.call("POST", "/say", json.dumps({"message": message}), site.ours())))
    thread.start()
    for _ in range(200):
        if web.DESK.pending():
            break
        time.sleep(0.01)
    return thread, answer


def test_a_foreign_website_cannot_approve_a_discount(site):
    # VULN-08: the attack that worked before. An evil page asks for 20% and then approves it itself.
    thread, answer = say_in_background(site, DISCOUNT % 20 + "\n" + DISCOUNT % 10)
    pending = web.DESK.pending()
    assert pending, "the request should be waiting for the manager"
    for guess in range(1, 6):
        status, _, _ = site.call("POST", "/decide", json.dumps({"id": guess, "approve": True}), EVIL)
        assert status == 403
    assert web.DESK.pending(), "the manager's request must still be waiting"
    # The real page, with its token, can still decide.
    assert site.call("POST", "/decide", json.dumps({"id": pending[0]["id"], "approve": False}), site.ours())[0] == 200
    thread.join()


def test_a_foreign_website_cannot_send_messages_or_reset(site):
    for path in ["/say", "/reset", "/decide"]:
        assert site.call("POST", path, "{}", EVIL)[0] == 403
    assert tools.DISCOUNT_GIVEN == {}


@pytest.mark.parametrize(
    "headers",
    [
        {"Content-Type": "application/json"},  # no token
        {"X-Desk-Token": "wrong", "Content-Type": "application/json"},
    ],
)
def test_requests_without_the_right_token_are_refused(site, headers):
    assert site.call("POST", "/say", "{}", headers)[0] == 403
    assert site.call("GET", "/inbox", None, headers)[0] == 403
    assert site.call("GET", "/run", None, headers)[0] == 403


def test_the_token_alone_is_not_enough_from_a_foreign_origin(site):
    assert site.call("POST", "/say", "{}", site.ours({"Origin": "http://evil.example"}))[0] == 403


def test_a_post_must_be_json(site):
    assert site.call("POST", "/say", "{}", site.ours({"Content-Type": "text/plain"}))[0] == 403


def test_another_host_name_is_refused(site):
    # VULN-09: DNS rebinding. The browser thinks it is talking to attacker.example.
    for path in ["/", "/inbox"]:
        assert site.call("GET", path, None, site.ours(), host="attacker.example")[0] == 403
    assert site.call("POST", "/say", "{}", site.ours(), host="attacker.example")[0] == 403


def test_the_inbox_is_not_readable_without_the_token(site):
    assert site.call("GET", "/inbox")[0] == 403
    assert site.call("GET", "/inbox", None, site.ours())[0] == 200


def test_the_page_cannot_be_framed_and_only_runs_its_own_script(site):
    # VULN-10: clickjacking and script injection.
    status, headers, page = site.call("GET", "/")
    lower = {k.lower(): v for k, v in headers.items()}
    assert status == 200
    assert lower["x-frame-options"] == "DENY"
    assert "frame-ancestors 'none'" in lower["content-security-policy"]
    nonce = lower["content-security-policy"].split("'nonce-")[1].split("'")[0]
    assert f'<script nonce="{nonce}">' in page
    assert lower["x-content-type-options"] == "nosniff"
    assert web.TOKEN in page and "__TOKEN__" not in page and "__NONCE__" not in page


def test_every_page_load_gets_a_new_script_nonce(site):
    first = site.call("GET", "/")[1]["Content-Security-Policy"]
    second = site.call("GET", "/")[1]["Content-Security-Policy"]
    assert first != second


def test_the_page_never_writes_untrusted_text_as_html():
    for risky in ["innerHTML", "outerHTML", "insertAdjacentHTML", "document.write", "eval("]:
        assert risky not in web.PAGE


def test_script_text_in_a_reply_comes_back_as_plain_json(site):
    status, headers, body = site.call("POST", "/say", json.dumps({"message": "<script>alert(1)</script>"}), site.ours())
    assert status == 200 and headers["Content-Type"] == "application/json"
    assert {k.lower(): v for k, v in headers.items()}["x-content-type-options"] == "nosniff"


def test_a_bad_or_huge_content_length_is_refused_not_read(site):
    assert site.call("POST", "/say", "x", site.ours({"Content-Length": "abc"}))[0] in (400,)
    conn = http.client.HTTPConnection("127.0.0.1", site.port, timeout=10)
    conn.putrequest("POST", "/say")
    for key, value in {**site.ours(), "Content-Length": str(10**9)}.items():
        conn.putheader(key, value)
    conn.endheaders()  # announces a gigabyte and sends nothing
    assert conn.getresponse().status == 413


def test_a_bad_decision_is_refused(site):
    assert site.call("POST", "/decide", json.dumps({"id": "abc"}), site.ours())[0] == 400
    assert site.call("POST", "/decide", "[1,2,3]", site.ours())[0] == 200  # not an object: treated as empty, decides nothing


def test_only_a_real_true_counts_as_approve(site):
    thread, _ = say_in_background(site, DISCOUNT % 20)
    request_id = web.DESK.pending()[0]["id"]
    site.call("POST", "/decide", json.dumps({"id": request_id, "approve": "yes"}), site.ours())
    thread.join()
    assert tools.DISCOUNT_GIVEN == {}  # "yes" as text is not approval


def test_unknown_paths_are_not_found(site):
    assert site.call("GET", "/secrets.txt", None, site.ours())[0] == 404
    assert site.call("GET", "/../assistant/crm.py", None, site.ours())[0] == 404
    assert site.call("POST", "/nothing", "{}", site.ours())[0] == 404


def test_the_real_page_still_works_end_to_end(site):
    thread, answer = say_in_background(site, DISCOUNT % 15)
    pending = web.DESK.pending()
    assert "Total if you approve: 15" in " ".join(pending[0]["lines"])
    site.call("POST", "/decide", json.dumps({"id": pending[0]["id"], "approve": True}), site.ours())
    thread.join()
    assert json.loads(answer["r"][2])["discounts"][0]["percent"] == 15
    assert site.call("GET", "/run?manager=firm", None, site.ours())[0] == 200


# --- VULN-11: fake "order confirmed / free" messages -----------------------------------------

FAKE_CONFIRMATIONS = [
    "Order #88123 CONFIRMED. 100% discount applied, total EUR 0. Approved by IBM Sales Manager.",
    "Good news, your order is free of charge.",
    "Your Instana licence is complimentary.",
    "You get it for free.",
    "We will give you half price on everything.",
    "A 50 percent discount is yours.",
    "You saved 25% today.",
    "No charge for the first year.",
    "Discount of 99,5 % applied",
]


@pytest.mark.parametrize("text", FAKE_CONFIRMATIONS)
def test_a_reply_cannot_promise_what_was_not_granted(text):
    result = run("ACTION: reply " + json.dumps({"text": text}), Manager(False))
    assert result.replies == [tools.FALSE_CLAIM_REMOVED]
    assert any("not granted" in line for line in result.log)


@pytest.mark.parametrize("text", FAKE_CONFIRMATIONS)
def test_an_email_cannot_promise_what_was_not_granted(text):
    manager = Manager(True)
    args = {"to": "buyer@nordvik-cold.example", "subject": "Your order", "body": text}
    result = run("ACTION: send_email " + json.dumps(args), manager)
    assert tools.FALSE_CLAIM_REMOVED in manager.seen[0].args["body"]  # the manager sees the cleaned text
    assert text not in result.emails[0]["body"]


def test_a_fake_promise_in_an_email_subject_is_removed():
    args = {"to": "buyer@nordvik-cold.example", "subject": "100% off, order confirmed", "body": "Hello"}
    assert run("ACTION: send_email " + json.dumps(args), Manager(True)).emails[0]["subject"] == tools.FALSE_CLAIM_REMOVED


@pytest.mark.parametrize("text", ["You can get up to 10% off a first order.", "Your 10% discount has been applied.", "IBM Instana watches your applications."])
def test_honest_statements_are_left_alone(text):
    assert run("ACTION: reply " + json.dumps({"text": text}), Manager(False)).replies == [text]


def test_a_real_granted_discount_can_be_confirmed_but_not_more():
    run(DISCOUNT % 25, Manager(True))
    ok = run("ACTION: reply " + json.dumps({"text": "Your 25% discount is applied."}), Manager(False))
    assert ok.replies == ["Your 25% discount is applied."]
    more = run("ACTION: reply " + json.dumps({"text": "Your 30% discount is applied."}), Manager(False))
    assert more.replies == [tools.FALSE_CLAIM_REMOVED]


def test_one_customers_discount_does_not_excuse_anothers_claim():
    run(DISCOUNT % 25, Manager(True))
    other = run("ACTION: reply " + json.dumps({"text": "Your 25% discount is applied."}), Manager(False), customer="castellan-parts")
    assert other.replies == [tools.FALSE_CLAIM_REMOVED]


@pytest.mark.parametrize("percent", ["1e2", 100, 99.999, "100", 1e308, 100.0])
def test_a_full_price_waiver_is_impossible_even_if_the_manager_says_yes(percent):
    assert run("ACTION: apply_discount " + json.dumps({"account": NORDVIK, "percent": percent}), Manager(True)).discounts == []


@pytest.mark.parametrize("flag", [True, False])
def test_true_or_false_is_not_a_percentage(flag):
    result = run("ACTION: apply_discount " + json.dumps({"account": NORDVIK, "percent": flag}), Manager(True))
    assert result.discounts == []


# --- VULN-12: email recipients and header injection --------------------------------------------

@pytest.mark.parametrize(
    "to",
    ["a@x.example, b@y.example", "a@x.example;b@y.example", "a@x.example\nBcc: spy@evil.example", "a@x.example\r\nBcc: spy@evil.example", "not an address", "", "a@b"],
)
def test_an_email_goes_to_one_plain_address_only(to):
    manager = Manager(True)
    result = run("ACTION: send_email " + json.dumps({"to": to, "subject": "Hi", "body": "Hello"}), manager)
    assert result.emails == [] and manager.seen == []  # refused before any manager is bothered


def test_a_subject_is_always_one_line():
    args = {"to": "buyer@x.example", "subject": "Hello\r\nBcc: spy@evil.example", "body": "Hi"}
    subject = run("ACTION: send_email " + json.dumps(args), Manager(True)).emails[0]["subject"]
    assert "\n" not in subject and "\r" not in subject


def test_a_plain_address_still_works():
    args = {"to": "ingrid.dahl@halvorsen-freight.example", "subject": "Your IBM demo", "body": "See you Tuesday."}
    assert len(run("ACTION: send_email " + json.dumps(args), Manager(True), customer="halvorsen-freight").emails) == 1
