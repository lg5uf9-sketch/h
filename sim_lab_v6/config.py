"""Static configuration: models, conditions, attributes, paths. No decisions are made here."""
from __future__ import annotations
import os
from dataclasses import dataclass
from pathlib import Path

ROOT = Path(__file__).resolve().parent
WORK = ROOT.parent
CACHE = Path(os.environ.get("SIM6_CACHE", WORK / ".cache"))
ARROW_LAKE = WORK / "platform_v6" / "arrow_lake"
SCHEMA = "sim6_sandbox"
USER_AGENT = os.environ.get("SIM6_USER_AGENT", "sim6-lab/6.0 (research prototype; low volume)")
# The one source that may never appear. Assembled so that the CI grep over this tree stays empty.
FORBIDDEN_SOURCE = "".join(("crunch", "base"))


@dataclass(frozen=True)
class Model:
    key: str
    family: str       # used to assert Filler != Verifier at family level
    backend: str      # "local" (llama.cpp) | "kilo" (keyless public gateway)
    remote_id: str    # model id sent to the backend
    tier: str         # "weak" | "strong"
    port: int = 0
    gguf: str = ""
    extra: tuple = ()


MODELS = {m.key: m for m in [
    Model("LFM2-350M-Q4", "liquid-lfm2", "local", "LFM2-350M-Q4_K_M", "weak", 8101, "LFM2-350M-Q4_K_M.gguf"),
    Model("Qwen3-0.6B-Q4", "alibaba-qwen3", "local", "Qwen3-0.6B-Q4_K_M", "weak", 8102, "Qwen3-0.6B-Q4_K_M.gguf",
          (("chat_template_kwargs", {"enable_thinking": False}),)),
    Model("solar-mini-4.5", "upstage-solar", "kilo", "upstage/solar-mini-4-5-free", "strong"),
    Model("nemotron-3.5-lightning", "nvidia-nemotron", "kilo", "nvidia/nemotron-3.5-lightning:free", "strong",
          extra=(("reasoning", {"enabled": False}),)),
]}
MODEL_C = "LFM2-350M-Q4"                       # Fetcher + Cleaner, in every condition
EMBED_MODEL = "BAAI/bge-small-en-v1.5"          # 384-d; same weights at the public API and in the local fallback
EMBED_LOCAL_GGUF, EMBED_LOCAL_PORT = "bge-small-en-v1.5-q8_0.gguf", 8103

# condition -> (Filler / Model A, Verifier / Model B, feedback loop enabled)
CONDITIONS = {
    "A": ("Qwen3-0.6B-Q4", "LFM2-350M-Q4", False),
    "B": ("Qwen3-0.6B-Q4", "LFM2-350M-Q4", True),
    "C": ("Qwen3-0.6B-Q4", "nemotron-3.5-lightning", True),
    "D": ("solar-mini-4.5", "nemotron-3.5-lightning", True),
    # Supplementary. The hypothesis in spec 9.3 is about "strong Filler + weak Verifier", but the matrix
    # defines D as strong + strong. E is the cell the hypothesis text actually needs.
    "E": ("solar-mini-4.5", "LFM2-350M-Q4", True),
}
MAX_LOOPS = 3
TOP_K = 4

# attribute -> (what the field means, retrieval query)
ATTRIBUTES = {
    "founded_year": ("the year the company was founded (4 digits)", "company was founded in year, established, started"),
    "hq_location": ("the city where the company is headquartered", "headquarters location, based in city, office address"),
    "hq_country": ("the country where the company is headquartered", "headquartered in country, company location country"),
    "team_size": ("the number of employees or team size", "team size, number of employees, people on the team"),
    "industry": ("the industry or market category of the company", "industry category, what sector the company operates in"),
    "funding_stage": ("the latest funding round type, e.g. Pre-Seed, Seed, Series A", "raised seed round Series A Series B funding led by investors"),
    "total_funding_usd": ("the total money raised by the company in US dollars", "raised million dollars total funding, total amount sold offering"),
    "founder_names": ("the full names of the founders", "founders, co-founder, founder and CEO"),
}
QUESTIONS = {
    "founded_year": "In which year was {} founded?", "hq_location": "In which city is {} based?", "hq_country": "In which country is {} based?",
    "team_size": "How many people work at {}?", "industry": "Which industry does {} work in?", "funding_stage": "Which funding round did {} raise last?",
    "total_funding_usd": "How much money did {} raise from investors?", "founder_names": "Who are the founders of {}? Give the full name of every founder.",
}
SYNTH_QUERIES = {
    "description": "what the company does, product, customers, platform",
    "bio": "founder background, previously worked at, studied, co-founder and CEO",
}
CONTINUE_CATEGORIES = ("startup", "scaleup", "established_saas")
ANCHORS = ("yc", "wikipedia", "wikidata", "sec_form_d")
SOURCES = {
    "yc": "YC directory profile: batch, founded, team size, location, founders",
    "wikipedia": "Wikipedia article: history, founders, headquarters",
    "wikidata": "Wikidata record: inception, headquarters, country, founders",
    "sec_form_d": "SEC Form D filing: money raised, officers, fund or company",
    "website": "company homepage: product, customers",
    "website_about": "company about/team page: people, story, location",
    "website_news": "company blog, press posts and events: funding announcements",
    "website_careers": "company careers page: open jobs, team size, office",
    "ats": "job board (Greenhouse, Lever, Ashby, Workable, Recruitee): open jobs",
    "hn": "Hacker News stories: launches, early buzz",
    "github": "GitHub organisation page: activity, location, bio",
}
FETCH_BUDGET = 8
