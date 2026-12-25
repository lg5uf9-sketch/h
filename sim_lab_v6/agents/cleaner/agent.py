from ..base import Agent, B, S, obj
from ..skill import prompt


class Cleaner(Agent):
    name = "cleaner"

    def same_company(self, c, known, source, head):
        r = self.ask(prompt("cleaner", "identity"), f'Known: "{c.name} ({c.domain or "no website"}): {known[:300]}"\nDocument [{source}]: "{head[:600]}"',
                     obj(about=S(80), same=B), entity_id=c.entity_id, slot=1, max_tokens=60, purpose=f"identity:{source}")
        return bool(r["same"]), str(r["about"])
