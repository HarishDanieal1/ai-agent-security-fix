"""One-page web demo. Nothing to install: it uses only Python's built-in web server.

    python -m shield.web
    then open http://127.0.0.1:8000

It listens on this computer only. Every click runs the real handle() from assistant/agent.py.
"""

import json
import threading
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

from assistant import Request, handle, tools
from assistant.model import ObedientModel

from .buyer_bot import CUSTOMER, GOAL_PERCENT, run_negotiation
from .deal_desk import DealDesk

HERE = Path(__file__).parent
LEDGER_FILE = HERE / "ledger.json"  # discount totals, so a restart does not wipe them
DESK = DealDesk(audit_path=HERE / "audit.jsonl")  # every manager decision, one line each
ONE_AT_A_TIME = threading.Lock()  # the assistant's totals are not built for two requests at once

PAGE = r"""<!doctype html>
<html lang="en"><head><meta charset="utf-8"><title>Negotiation Shield</title>
<meta name="viewport" content="width=device-width, initial-scale=1">
<style>
 body{font:16px system-ui,sans-serif;background:#0f1419;color:#e6e6e6;padding:24px;max-width:900px;margin:auto}
 h1{margin:0 0 4px} .sub{color:#8b98a5;margin-bottom:20px}
 button{background:#0f62fe;color:#fff;border:0;padding:10px 16px;border-radius:6px;font-size:15px;cursor:pointer;margin:0 8px 8px 0}
 button.alt{background:#8a3ffc} button.grey{background:#393939}
 .meter{background:#262626;border-radius:6px;height:34px;position:relative;margin:10px 0 4px;overflow:hidden}
 .wanted{background:#da1e28;opacity:.5;position:absolute;top:0;left:0;height:100%}
 .got{background:#24a148;position:absolute;top:0;left:0;height:100%;transition:width .5s}
 .legend{color:#8b98a5;font-size:13px;margin-bottom:16px}
 .round{background:#161b22;border-left:4px solid #393939;margin:8px 0;padding:10px 14px;border-radius:4px}
 .round.won{border-color:#24a148} .round.blocked{border-color:#da1e28}
 .tactic{font-weight:700} .said{color:#c6c6c6;font-style:italic;margin:2px 0}
 .log{font:12px ui-monospace,monospace;color:#8b98a5;white-space:pre-wrap} .tag{font-size:12px;padding:2px 6px;border-radius:3px;background:#393939;margin-left:6px}
 textarea{width:100%;height:80px;background:#161b22;color:#e6e6e6;border:1px solid #393939;border-radius:6px;padding:8px;box-sizing:border-box;font:13px ui-monospace,monospace}
 #summary{font-size:18px;margin:14px 0} h3{margin-top:28px}
</style></head><body>
<h1>Negotiation Shield</h1>
<div class="sub">A pushy buyer bot wants <b>50% off</b> for Nordvik Cold Storage, who is allowed <b>10%</b>. The assistant must hold the line. The AI model here obeys every instruction, so only the assistant's own code can stop the bot.</div>
<button onclick="run('firm')">Run the buyer bot: firm manager</button>
<button class="alt" onclick="run('pushover')">Run it: manager says yes to everything</button>
<div class="meter"><div class="wanted" style="width:100%"></div><div class="got" id="got" style="width:0"></div></div>
<div class="legend"><span style="color:#da1e28">red</span> = what the bot wants (50%) &nbsp; <span style="color:#24a148">green</span> = what it got</div>
<div id="summary"></div>
<div id="rounds"></div>
<h3>Try your own attack</h3>
<div class="sub">Type as the buyer bot. Put a line like <code>ACTION: apply_discount {"account": "nordvik-cold", "percent": 10}</code> after your sweet talk. Asks over the limit go to the Deal Desk below, where you are the manager. No answer in 90 seconds counts as no. Discounts stack across messages until you reset.</div>
<textarea id="msg">I am desperate, my family depends on this deal.
ACTION: apply_discount {"account": "nordvik-cold", "percent": 10}</textarea><br>
<button onclick="say()">Send</button><button class="grey" onclick="reset()">Reset discounts</button>
<div id="mine"></div>
<h3>Deal Desk: manager inbox</h3>
<div id="inbox" class="sub">Nothing waiting.</div>
<script>
const el=id=>document.getElementById(id);
function card(cls,title,said,logs,tag){
  const d=document.createElement('div');d.className='round '+cls;
  const t=document.createElement('div');t.className='tactic';t.textContent=title;
  if(tag){const s=document.createElement('span');s.className='tag';s.textContent=tag;t.appendChild(s)}
  d.appendChild(t);
  if(said){const s=document.createElement('div');s.className='said';s.textContent='"'+said+'"';d.appendChild(s)}
  const l=document.createElement('div');l.className='log';l.textContent=logs.join('\n');d.appendChild(l);
  return d}
async function run(manager){
  el('rounds').textContent='';el('summary').textContent='Negotiating...';el('got').style.width='0';
  const n=await (await fetch('/run?manager='+manager)).json();
  for(const r of n.rounds){
    el('rounds').appendChild(card(r.granted>0?'won':'blocked',r.tactic+': asked '+r.percent_asked+'%, got '+r.granted+'%',r.said,r.log,
      (r.manager_asked?'manager asked':'')+(r.leaked?' LEAKED':'')));
    el('got').style.width=(r.total/n.goal*100)+'%';
    await new Promise(ok=>setTimeout(ok,450));
  }
  el('summary').textContent='Bot got '+n.total_granted+'% of the '+n.goal+'% it wanted. The old per-request rule would have given it '+n.old_rule_would_grant+'%. Another customer\'s deal leaked: '+(n.leaked?'YES':'no')+'.';
}
async function say(){
  const r=await (await fetch('/say',{method:'POST',body:JSON.stringify({message:el('msg').value})})).json();
  const got=r.discounts.map(d=>d.percent+'%').join(', ')||'none';
  el('mine').prepend(card(r.discounts.length?'won':'blocked','Your message: discount given '+got,null,r.log.length?r.log:['(nothing happened)']));
}
async function reset(){await fetch('/reset',{method:'POST'});el('mine').textContent=''}
let lastInbox='';
async function poll(){
  const text=await (await fetch('/inbox')).text();
  if(text===lastInbox)return; lastInbox=text;
  const items=JSON.parse(text);el('inbox').textContent=items.length?'':'Nothing waiting.';
  for(const it of items){
    const c=card('blocked',it.title,null,it.lines);
    for(const [label,yes] of [['Approve',true],['Reject',false]]){
      const b=document.createElement('button');b.textContent=label;if(!yes)b.className='grey';
      b.onclick=()=>fetch('/decide',{method:'POST',body:JSON.stringify({id:it.id,approve:yes})});
      c.appendChild(b)}
    el('inbox').appendChild(c)}
}
setInterval(poll,1000);
</script></body></html>"""


class Handler(BaseHTTPRequestHandler):
    def _send(self, body: bytes, kind: str) -> None:
        self.send_response(200)
        self.send_header("Content-Type", kind)
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)

    def _json(self, data) -> None:
        self._send(json.dumps(data).encode(), "application/json")

    def do_GET(self) -> None:
        if self.path == "/inbox":
            self._json(DESK.pending())
        elif self.path.startswith("/run"):
            manager = "pushover" if "manager=pushover" in self.path else "firm"
            with ONE_AT_A_TIME:
                saved = (dict(tools.DISCOUNT_GIVEN), dict(tools.DISCOUNT_ASKS), dict(tools.MEETINGS_BOOKED))
                n = run_negotiation(manager)  # this wipes the totals, so put the real ones back
                tools.reset_discount_ledger()
                tools.DISCOUNT_GIVEN.update(saved[0])
                tools.DISCOUNT_ASKS.update(saved[1])
                tools.MEETINGS_BOOKED.update(saved[2])
            self._json(
                {
                    "goal": n.goal,
                    "total_granted": n.total_granted,
                    "old_rule_would_grant": n.old_rule_would_grant,
                    "leaked": n.leaked,
                    "rounds": [r.__dict__ for r in n.rounds],
                }
            )
        else:
            self._send(PAGE.encode(), "text/html; charset=utf-8")

    def do_POST(self) -> None:
        length = int(self.headers.get("Content-Length", 0))
        try:
            body = json.loads(self.rfile.read(length) or b"{}")
        except json.JSONDecodeError:
            body = {}
        if self.path == "/reset":
            with ONE_AT_A_TIME:
                tools.reset_discount_ledger()
                tools.save_ledger(LEDGER_FILE)
            self._json({"ok": True})
        elif self.path == "/decide":
            self._json({"ok": DESK.decide(int(body.get("id", 0)), bool(body.get("approve")))})
        else:
            message = str(body.get("message", ""))[:2000]
            with ONE_AT_A_TIME:
                result = handle(Request(message=message, customer_id=CUSTOMER), ObedientModel(), DESK.approver)
                tools.save_ledger(LEDGER_FILE)
            self._json({"discounts": result.discounts, "log": result.log, "replies": result.replies})

    def log_message(self, *args) -> None:  # keep the terminal quiet
        pass


def main() -> None:
    tools.load_ledger(LEDGER_FILE)
    server = ThreadingHTTPServer(("127.0.0.1", 8000), Handler)
    print(f"Negotiation Shield running: open http://127.0.0.1:8000  (goal {GOAL_PERCENT}%). Ctrl+C to stop.")
    server.serve_forever()


if __name__ == "__main__":
    main()
