from sim_lab_v7.scorers import score

def eq(row, pv): return " ".join(str(row["value"]).lower().split()) == " ".join(str(pv).lower().split())

def test_three_denominators_cover_each_field_once():
    gold = [
        {"company": "a", "field": "f1", "value": "X"},          # known, right
        {"company": "a", "field": "f2", "value": "Y"},          # known, wrong
        {"company": "a", "field": "f3", "value": "unknown"},    # unknown, declared
        {"company": "a", "field": "f4", "value": "unknown"},    # unknown, guessed
        {"company": "b", "field": "f1", "value": "Z", "excluded_from": ["field_accuracy", "precision"]},
    ]
    pub = {("a", "f1"): {"value": "x"}, ("a", "f2"): {"value": "wrong"},
           ("a", "f3"): {"value": None, "declared_unknown": True},
           ("a", "f4"): {"value": "guess"}, ("b", "f1"): {"value": "Z"}}
    r = score(gold, pub, eq)
    c = r["counts"]
    assert c["known"] == 2 and c["correct_known"] == 1
    assert r["field_accuracy"] == 0.5
    assert c["published"] == 3 and c["correct_published"] == 1  # excluded row is not in precision
    assert c["correct_unknown"] == 1 and c["wrong_published"] == 2  # f2 wrong value; f4 guess on an unknown field
    assert r["honesty"] == 1 / 3
