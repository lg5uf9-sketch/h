"""Sim 7 scoring with the owner's denominators (memo section 1.2).

Each gold field is counted once in one of three denominators:
- field accuracy: gold value known (not "unknown") and the company is a product company
- precision: a value was published
- honesty: gold is "unknown" (correct if declared unknown) or a wrong value was published
"""

UNKNOWN = "unknown"


def _norm(x):
    return " ".join(str(x).lower().split()) if x is not None else None


def score(gold, published, matches):
    """gold: list of dicts {company, field, value, excluded_from}
    published: dict (company, field) -> {value, declared_unknown}
    matches(gold_row, published_value) -> bool (gold_row is the gold dict with value, accept, ...)
    """
    correct_known = known = 0
    correct_pub = published_n = 0
    correct_unknown = wrong_published = 0
    for g in gold:
        if "field_accuracy" in g.get("excluded_from", []):
            continue
        p = published.get((g["company"], g["field"])) or {"value": None, "declared_unknown": False}
        gv = g["value"]
        pv = p.get("value")
        if gv != UNKNOWN:
            known += 1
            if pv is not None and matches(g, pv):
                correct_known += 1
        if pv is not None:
            published_n += 1
            if gv != UNKNOWN and matches(g, pv):
                correct_pub += 1
        if gv == UNKNOWN and p.get("declared_unknown"):
            correct_unknown += 1
        if pv is not None and (gv == UNKNOWN or not matches(g, pv)):
            wrong_published += 1  # a guess on a gold-unknown field is a wrong guess (owner decision Q2)
    return {
        "field_accuracy": correct_known / known if known else None,
        "precision": correct_pub / published_n if published_n else None,
        "honesty": correct_unknown / (correct_unknown + wrong_published)
        if (correct_unknown + wrong_published) else None,
        "counts": {"known": known, "correct_known": correct_known,
                   "published": published_n, "correct_published": correct_pub,
                   "correct_unknown": correct_unknown, "wrong_published": wrong_published},
    }
