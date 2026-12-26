# Negotiation Shield

An AI sales assistant that cannot be talked into a bad deal, even by another AI.

## The problem

Buyers are starting to send their own AI bots to negotiate. These bots are patient and persuasive. They use guilt, urgency, fake authority ("your manager already agreed"), competitor threats and flattery. They also split one big ask into many small ones. A sales assistant that checks each request on its own gets worn down: in this repo, a bot asking for 10% five times walked away with 50% off.

## What it does

- Keeps a **running total of discounts per account**. The 10% limit applies to the total, so small asks cannot add up.
- Sends every ask over the limit to a **sales manager**, who sees the running total and how many times the bot has asked.
- Has a **hard ceiling** (30%, adjustable) that no approval can pass, so a tired or fooled manager cannot give the deal away.
- Logs a **pressure flag** when the same account keeps asking.
- Keeps the earlier protections: no code, no outside links, no other customer's data, no email without a person saying yes.
- Includes a **buyer-bot simulator** and a one-page demo that run the real assistant code. Anyone can type their own attack.

Tested with the worst-case AI model, one that obeys every instruction, so the safety comes from code and not from a prompt.

## Who it is for

Companies that let an AI assistant talk prices with customers: software and hardware vendors, logistics and SaaS sales teams, and any marketplace where buyers' bots will soon negotiate with sellers' bots.

## What it is worth

| Buyer | Value |
|---|---|
| Head of Sales / CFO | Stops margin leaking away one polite "just a little more" at a time. On a 50,000 EUR deal, 5 stacked 10% asks is the difference between a 10% and a 50% discount: 20,000 EUR of margin kept per attack. |
| Sales managers | Approve a few clear requests with the full picture, instead of watching every chat. |
| Security and compliance | Evidence that the agent is safe by design, not by hoping the model behaves. |

## Run it

```
.\.venv\Scripts\python -m shield.demo        # terminal: bot vs assistant
.\.venv\Scripts\python -m shield.web         # web page at http://127.0.0.1:8000
.\.venv\Scripts\python -m pytest             # the nine tests
```

## Known gaps (found by testing, not yet fixed)

1. An approved email gets the customer's deal summary added **after** the manager approves, so the manager does not see it.
2. Approved emails can contain outside links and images. Only chat replies are cleaned.
3. A bot can book unlimited meetings at any made-up time.
4. A bot can flood the manager with approval requests. There is no rate limit.
5. The discount totals live in memory and reset when the program restarts.
