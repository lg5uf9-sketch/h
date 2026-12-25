from ...config import ANCHORS, FETCH_BUDGET, SOURCES
from ..base import A, Agent, E, obj
from ..skill import prompt

_menu = lambda keys: "\n".join(f"- {k}: {SOURCES[k]}" for k in keys)


REGISTERS = {"startup directory": "yc", "encyclopedia": "wikipedia", "fund filings": "sec_form_d"}
PAGES = [k for k in SOURCES if k not in ANCHORS]


class Fetcher(Agent):
    name = "fetcher"

    def plan(self, c):
        """Two plain questions: which register can confirm this organisation, then which of its pages to read and in what order.
        Code only leaves out sources that cannot exist (no website, no website pages). One long list made the small model open with SEC filings every time."""
        reg = {k: v for k, v in REGISTERS.items() if c.url or v != "yc"}
        r = self.ask(prompt("fetcher", "register"), f"{c.name}, {c.url or 'no website'}", obj(answer=E(reg)), entity_id=c.entity_id, slot=0, max_tokens=20, purpose="register")
        order = [reg[r["answer"]]]
        if c.url:
            r = self.ask(prompt("fetcher", "pages"), f"Company: {c.name}\nWebsite: {c.url}\nSources:\n{_menu(PAGES)}\nChoose up to {FETCH_BUDGET - 1}.", obj(order=A(E(PAGES), 5, FETCH_BUDGET - 1)),
                         entity_id=c.entity_id, slot=0, max_tokens=120, purpose="pages")
            order += r["order"]
        return list(dict.fromkeys(order))

    def extra(self, c, need, remaining):
        r = self.ask(prompt("fetcher", "extra"), f"Company: {c.name}\nThe checker asks: {need[:400]}\nSources not read yet:\n{_menu(remaining)}",
                     obj(source=E([*remaining, "none"])), entity_id=c.entity_id, slot=0, max_tokens=30, purpose="extra")
        return None if r["source"] == "none" else r["source"]
