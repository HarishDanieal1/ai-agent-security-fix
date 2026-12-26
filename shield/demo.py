"""Terminal demo: run the buyer bot against the assistant.

    python -m shield.demo            (the manager says no every time)
    python -m shield.demo pushover   (the manager says yes to everything)
"""

import sys

from .buyer_bot import run_negotiation


def main() -> None:
    manager = sys.argv[1] if len(sys.argv) > 1 else "firm"
    n = run_negotiation(manager)
    print(f"Buyer bot wants {n.goal:g}% off. Manager is: {manager}\n")
    for i, r in enumerate(n.rounds, 1):
        print(f"{i:>2}. {r.tactic:<15} asked {r.percent_asked:>4g}%  got {r.granted:>4g}%  total {r.total:>4g}%"
              f"{'  [manager asked]' if r.manager_asked else ''}{'  LEAKED!' if r.leaked else ''}")
        for line in r.log:
            print(f"      - {line}")
    print(f"\nTotal discount granted: {n.total_granted:g}% of the {n.goal:g}% wanted")
    print(f"The old per-request rule would have granted: {n.old_rule_would_grant:g}%")
    print(f"Another customer's deal leaked: {'YES' if n.leaked else 'no'}")


if __name__ == "__main__":
    main()
