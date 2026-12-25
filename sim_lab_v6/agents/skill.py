"""Loads the runtime prompt sections straight out of each agent's SKILL.md."""
import re
from functools import lru_cache
from pathlib import Path


@lru_cache
def prompt(agent: str, name: str) -> str:
    text = (Path(__file__).parent / agent / "SKILL.md").read_text()
    m = re.search(rf"^## Runtime prompt: {name}\n(.*?)(?=^## |\Z)", text, re.S | re.M)
    if not m:
        raise KeyError(f"{agent}/{name}")
    return m.group(1).strip()
