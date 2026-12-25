from __future__ import annotations
from dataclasses import dataclass
from ..config import MODELS


@dataclass
class Line:
    text: str
    url: str
    source: str
    chunk_id: int | None = None


def render(lines: list[Line], cap=1900) -> tuple[str, dict[str, Line]]:
    """Numbered evidence. Agents answer with line ids; code turns an id back into the literal text."""
    out, ids, n = [], {}, 0
    for l in lines:
        if n + len(l.text) > cap:
            break
        k = f"L{len(ids) + 1}"
        ids[k] = l
        n += len(l.text)
        out.append(f'{k} [{l.source}]: "{l.text}"')
    return "\n".join(out), ids


class Agent:
    name = "agent"

    def __init__(self, llm, model: str):
        self.llm, self.model = llm, model
        self.strong = MODELS[model].tier == "strong"

    def ask(self, system, user, schema, *, entity_id=None, slot=0, max_tokens=220, purpose=""):
        return self.llm.call(self.model, agent=self.name, system=system, user=user, schema=schema, entity_id=entity_id, slot=slot, max_tokens=max_tokens, purpose=purpose)


def obj(required=None, **props):
    return {"type": "object", "properties": props, "required": required or list(props), "additionalProperties": False}


S = lambda n=120: {"type": "string", "maxLength": n}
B = {"type": "boolean"}
CONF = {"type": "number", "minimum": 0, "maximum": 1}
E = lambda xs: {"type": "string", "enum": list(xs)}
A = lambda it, lo=0, hi=4: {"type": "array", "items": it, "minItems": lo, "maxItems": hi}


def clamp(x):
    try:
        x = float(x)
    except (TypeError, ValueError):
        return 0.0
    return max(0.0, min(1.0, x / 100 if x > 1 else x))
