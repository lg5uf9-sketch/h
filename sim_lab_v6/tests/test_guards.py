"""Spec sections 0, 5.3, 11 and 14 as executable checks. No network, no model, no database."""
import json, re, subprocess
from pathlib import Path
import pytest
from sim_lab_v6 import clean, llm, supervisor
from sim_lab_v6.agents.base import Line
from sim_lab_v6.agents.filler.agent import Filler, locate
from sim_lab_v6.agents.verifier.agent import Verifier
from sim_lab_v6.arrow_writer import money
from sim_lab_v6.config import CONDITIONS, FORBIDDEN_SOURCE, MODELS, ROOT
from sim_lab_v6.contracts import EvidenceRef, FieldDraft, HintClaim, SynthDraft, SynthSentence, VerifierVerdict
from sim_lab_v6.evaluate import CORE, match

CODE = [p for p in ROOT.rglob("*") if p.is_file() and p.suffix in (".py", ".md", ".sql", ".json") and "__pycache__" not in p.parts]
PY = [p for p in CODE if p.suffix == ".py" and p.parent.name != "tests"]


def test_forbidden_source_is_nowhere():
    assert not [p for p in CODE if FORBIDDEN_SOURCE in p.read_text().lower()]


def test_no_confidence_threshold_in_code():
    assert not [(p.name, m.group(0)) for p in PY for m in re.finditer(r"confidence\"?\]?\)?\s*(>=|<=|>|<)\s*[\w.]+", p.read_text())]


def test_publish_never_looks_at_the_source():
    src = (ROOT / "pipeline.py").read_text()
    gate = next(l for l in src.split("\n") if "self._publish(" in l and "def" not in l)
    before = src[:src.index(gate)].rstrip().split("\n")[-1]
    assert "source" not in before and "confidence" not in before and 'v.verdict == "supported"' in before and "quote_found" in before


@pytest.mark.parametrize("cond", CONDITIONS)
def test_filler_and_verifier_never_share_a_family(cond):
    f, v, _ = CONDITIONS[cond]
    llm.assert_different_models(f, v)


def test_same_model_crashes():
    with pytest.raises(SystemExit):
        llm.assert_different_models("LFM2-350M-Q4", "LFM2-350M-Q4")


def test_verdict_without_instructions_is_a_contract_violation():
    with pytest.raises(ValueError):
        VerifierVerdict(verdict="insufficient", confidence=0.9, reasoning="no")
    VerifierVerdict(verdict="insufficient", confidence=0.9, reasoning="no", instructions=["read /about"])


def test_hint_confidence_stays_below_claims():
    with pytest.raises(ValueError):
        HintClaim(entity_id="x", attribute="a", value=1, hint_type="pattern", source="s", confidence=0.7)


def test_draft_needs_a_quote():
    with pytest.raises(ValueError):
        FieldDraft(attribute="founded_year", value="2020")
    FieldDraft(attribute="founded_year", declared_unknown=True)


def test_value_absent_from_evidence_becomes_a_guess_not_a_claim():
    ids = {"L1": Line("Acme makes invoices easy for hospitals", "https://acme.io", "website")}
    d, guess = Filler._draft("founded_year", {"value": "2019"}, ids, [])
    assert d.declared_unknown and guess == "2019"


def test_value_in_evidence_is_quoted_literally():
    ids = {"L1": Line("Acme makes invoices easy for hospitals", "https://acme.io", "website"), "L2": Line("Founded in 2021 by Jo Lee in Lisbon", "https://acme.io/about", "website_about")}
    d, _ = Filler._draft("founded_year", {"value": "2021"}, ids, [])
    assert d.evidence_quote == "Founded in 2021 by Jo Lee in Lisbon" and str(d.evidence_url) == "https://acme.io/about"


def test_locate_does_not_match_inside_numbers():
    L = [Line("raised $17M in total funding", "https://a.io", "x")]
    assert not locate("7M", L) and locate("$17M", L)


def test_router_reads_labels_only():
    assert supervisor.next_stage("judged", "agency", True) == "stop" and supervisor.next_stage("judged", "spv_fund", True) == "stop"
    assert supervisor.next_stage("judged", "unclear", True) == "human_queue"
    assert supervisor.next_stage("judged", "startup", False) == "unverified" and supervisor.next_stage("judged", "scaleup", True) == "field_fill"


def test_quote_check_is_literal():
    page = clean.norm("Founded in 2021 by Jo Lee, Acme has 9 employees")
    assert clean.quote_in("Founded in 2021 by Jo Lee", page) and not clean.quote_in("Founded in 2022 by Jo Lee", page)


def test_unbacked_words_are_found():
    d = SynthDraft(kind="bio", subject="Jo Lee", used_quote_ids=["S1.1"], sentences=[SynthSentence(text="Jo Lee worked at Google for 7 years.", evidence=[EvidenceRef(quote="Jo Lee is the founder of Acme", url="https://acme.io", source="website")])])
    assert "Google" in Verifier._unbacked(d) and "7" in Verifier._unbacked(d)


def test_bracket_repair_adds_only_closers():
    assert llm.parse_json('{"a":{"b":[1,2]}', complete=True) == {"a": {"b": [1, 2]}}
    with pytest.raises(json.JSONDecodeError):
        llm.parse_json('{"a": "cut off in the mid', complete=True)


def test_money():
    assert money("$18M") == 18_000_000 and money("$5.35 million") == 5_350_000 and money("US$500,000") == 500_000


GOLD = ROOT / "test_set" / "gold_answers.json"


@pytest.mark.skipif(not GOLD.exists(), reason="test set not built yet")
def test_test_set_shape():
    comp, gold = json.loads((ROOT / "test_set" / "companies_30.json").read_text()), json.loads(GOLD.read_text())
    dev = {d["id"] for d in json.loads((ROOT / "dev" / "dev_companies.json").read_text())}
    assert len(comp) >= 30 and not dev & {c["id"] for c in comp}
    n = lambda k: sum(c["expected_category"] == k for c in comp)
    assert n("startup") >= 15 and n("scaleup") >= 3 and n("established_saas") >= 2 and n("agency") >= 3 and n("spv_fund") >= 3 and sum(bool(c["edge_case"]) for c in comp) >= 3
    assert len({g["hq_country"]["value"] for g in gold.values()} - {None, "United States"}) >= 5
    for c in comp:
        g = gold[c["id"]]
        assert len(g) >= 16
        for f, x in g.items():
            assert x["value"] is None or (x["source_url"].startswith("https://") and x["literal_on_page"]), (c["id"], f)
        assert all(match(f, g[f]["value"], g[f]) for f in CORE if g[f]["value"])


def test_skill_files_are_complete():
    for a in ("fetcher", "cleaner", "startup_judge", "filler", "verifier"):
        t = (ROOT / "agents" / a / "SKILL.md").read_text()
        assert t.startswith("---") and 2 <= len(re.findall(r"^## Skill \d", t, re.M)) <= 3, a


def test_verdict_keys_are_matched_whatever_the_model_calls_them():
    from sim_lab_v6.agents.verifier.agent import by_case
    v = {"verdict": "supported"}
    assert by_case({"CASE description": v}, ["description"]) == {"description": v} == by_case(v, ["description"])
    assert by_case({"CASE bio": v, "team_size": v}, ["bio", "team_size"]) == {"bio": v, "team_size": v}


def test_ended_companies_need_an_explicit_statement():
    from sim_lab_v6.agents.startup_judge.agent import ENDED
    assert ENDED.search("Nimbus is now part of Oracle") and ENDED.search("Loopy is shutting down")
    assert not ENDED.search("funded by Standard Capital with participation from FundersClub")


def test_us_is_not_a_pronoun():
    L = [Line("customers think of us as a partner", "https://a.io", "x"), Line("San Francisco, US", "https://a.io", "x")]
    assert [l.text for l in locate("US", L)] == ["San Francisco, US"]


def test_a_founder_list_with_a_stranger_is_wrong():
    g = {"value": "Zeno Rocha, Bu Kinoshita", "accept": ["Zeno Rocha", "Bu Kinoshita"]}
    assert match("founder_names", "Zeno Rocha", g) and match("founder_names", "Bu Kinoshita and Zeno Rocha", g)
    assert not match("founder_names", "Zeno Rocha, Paul Copplestone", g)


def test_founder_claim_keeps_only_names_in_its_quote():
    ids = {"L1": Line("Founded in 2025 by Rene Brandel and Ian Saultz, Casco", "https://a.io", "yc"), "L2": Line("Paul Copplestone, CEO of a customer", "https://a.io", "website")}
    d, rest = Filler._draft("founder_names", {"value": ["Rene Brandel", "Ian Saultz", "Paul Copplestone"]}, ids, [])
    assert d.value == "Rene Brandel, Ian Saultz" and "Ian Saultz" in d.evidence_quote and rest == "Paul Copplestone"


def test_bio_lines_stop_at_the_next_founder():
    from sim_lab_v6.pipeline import own_block
    t = ["Active Founders Zeno Rocha", "Previously VP at WorkOS", "Bu Kinoshita Founder", "First hire at WorkOS"]
    L = [Line(x, "https://a.io", "yc", 1) for x in t]
    assert [l.text for l in own_block(L, "Bu Kinoshita", ["Zeno Rocha"])] == t[2:] and [l.text for l in own_block(L, "Zeno Rocha", ["Bu Kinoshita"])] == t[:2]
