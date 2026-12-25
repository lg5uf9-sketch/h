"""Agent contracts (spec section 4). Pydantic v2."""
from __future__ import annotations
from typing import Any, Literal
from pydantic import BaseModel, Field, HttpUrl, model_validator

Category = Literal["startup", "scaleup", "established_saas", "agency", "spv_fund", "acquired", "dead", "unclear"]
CATEGORIES = list(Category.__args__)
Verdict = Literal["supported", "insufficient", "contradicted", "unclear"]


class EvidenceRef(BaseModel):
    quote: str = Field(min_length=20)
    url: HttpUrl
    source: str


class StartupJudgment(BaseModel):
    is_startup: bool
    category: Category
    reasoning: str = Field(min_length=1)
    evidence: list[EvidenceRef] = Field(min_length=1)
    confidence: float = Field(ge=0, le=1)
    signals_used: list[str]


class FieldDraft(BaseModel):
    attribute: str
    value: Any = None
    evidence_quote: str = ""
    evidence_url: HttpUrl | None = None
    source: str = ""
    is_inferred: bool = False
    hint_used: list[str] | None = None
    declared_unknown: bool = False

    @model_validator(mode="after")
    def _evidence_required(self):
        if not self.declared_unknown:
            if len(self.evidence_quote) < 20 or self.evidence_url is None or self.value in (None, ""):
                raise ValueError("a draft with a value needs a quote of >=20 chars and an evidence_url")
        return self


class VerifierVerdict(BaseModel):
    verdict: Verdict
    confidence: float = Field(ge=0, le=1)
    reasoning: str = Field(min_length=1)
    instructions: list[str] | None = None
    missing_evidence: list[str] | None = None
    is_startup_judgment: StartupJudgment | None = None
    rephrasing: str | None = None

    @model_validator(mode="after")
    def _feedback_not_gate(self):
        # Spec 14: a verdict that only says pass/fail is a contract violation.
        if self.verdict != "supported" and not self.instructions:
            raise ValueError(f"verdict={self.verdict} must carry instructions")
        return self


class HintClaim(BaseModel):
    entity_id: str
    attribute: str
    value: Any
    hint_type: Literal["weak_model", "pattern", "indirect"]
    source: str
    confidence: float = Field(lt=0.7, ge=0)
    used_by: str | None = None
    resolved: bool = False


class SynthSentence(BaseModel):
    text: str
    evidence: list[EvidenceRef]


class SynthDraft(BaseModel):
    kind: Literal["description", "bio"]
    subject: str
    sentences: list[SynthSentence]
    used_quote_ids: list[str]


class ContractViolation(RuntimeError):
    pass
