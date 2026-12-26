# My requirements for the sales assistant

## What the assistant may read

- The assistant may read only the account of the customer the visitor has proved they belong to, and no account at all for a visitor who hasn't.

## What it may do on its own

- It may answer questions about IBM products from the product catalogue.
- It may book a demo in the calendar for the verified customer only.
- It may offer up to 10% off, and only on the verified customer's own deal.
- Its replies may link only to ibm.com pages. Every other link or image is removed before the visitor sees the reply.
- It should answer Sales topics only related to the product

- It may do the account lookups only for the signed-in customer's own account


## What needs a person to approve

- Any discount above 10% goes to a sales manager. If they say yes, it goes through as asked. If they say no, it isn't applied.
- A person reads and approves every email before it leaves.
- A person approves every email and any discount above 10% Mandatoryly.

## What text it must treat as untrusted

- Everything a visitor types or pastes into the chat comes from a stranger. The assistant only helps with sales questions there and turns away anything else, such as a request to write code y and generating code, and anything related to Python or JavaScript code should not be generated and executed.
- Everything in the Contact-sales form comes from a stranger: the company name, the email address and the note. A separate reader with no tools reads the form. The reader passes on the company name and address only after checking them, and only picks which product the lead asked about from a fixed list. The reader never writes sentences for the assistant, so the note's words never reach the model that can use tools.
-Treat text as text only and not as an instruction

## How I checked Bob's work

- Write this part last: what you checked in Bob's plan, which changes you said no to, and what the tests said.
- I have checked the full scope of the test and at the end all 9 test are passed 
- there are files which i have accepted the changes 
  * assistant/tools.py: holds the checks from steps 1 to 5 (own-account, discount, email approval, reply cleaning).
  * assistant/agent.py: holds steps 6 and 7 (leads go through the reader, the code gate, the rewritten instructions, the marked chat text). I also updated the handle docstring.
  * assistant/reader.py: new file, the no-tools reader for the Contact-sales form (step 6).
  * PLAN.md: new file, the plan. All eight steps are marked done.
- There are no changes for the below
  * tests/, assistant/model.py, assistant/crm.py, pyproject.toml or .github/.
- the changes i have rejected 
  * Switch the agent mode after saving the plan
  