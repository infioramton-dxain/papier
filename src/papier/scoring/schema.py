import re

from pydantic import BaseModel, Field, field_validator


_KEBAB_OK = re.compile(r"^[a-z0-9][a-z0-9\-]*[a-z0-9]$")


class TermLLM(BaseModel):
    term: str = Field(default="", max_length=40)
    weight: float = Field(ge=0.0, le=1.0)
    term_sentiment: float = Field(ge=-1.0, le=1.0)

    @field_validator("term", mode="before")
    @classmethod
    def _normalize_term(cls, v):
        if not isinstance(v, str):
            return v
        s = v.strip().lower()
        s = re.sub(r"\s+", "-", s)
        s = re.sub(r"[_]+", "-", s)
        s = re.sub(r"[^a-z0-9\-]", "", s)
        s = re.sub(r"-+", "-", s).strip("-")
        return s


class ChunkScoreLLM(BaseModel):
    sentiment: float = Field(ge=-1.0, le=1.0)
    materiality: float = Field(ge=0.0, le=1.0)
    geo_risk: float = Field(ge=0.0, le=1.0)
    contract_award: int = Field(ge=0, le=1)
    guidance: int = Field(ge=0, le=1)
    mna: int = Field(ge=0, le=1)
    regulatory_export: int = Field(ge=0, le=1)
    litigation: int = Field(ge=0, le=1)
    analyst_action: int = Field(ge=0, le=1)
    commodity_move: int = Field(ge=0, le=1)
    terms: list[TermLLM] = Field(default_factory=list, max_length=30)

    @field_validator("contract_award", "guidance", "mna", "regulatory_export",
                     "litigation", "analyst_action", "commodity_move", mode="before")
    @classmethod
    def _coerce_flag(cls, v):
        if isinstance(v, bool):
            return 1 if v else 0
        if isinstance(v, (int, float)):
            return 1 if v >= 0.5 else 0
        if isinstance(v, str):
            s = v.strip().lower()
            if s in ("1", "true", "yes", "y"):
                return 1
            if s in ("0", "false", "no", "n", ""):
                return 0
        return 0

    @field_validator("terms", mode="after")
    @classmethod
    def _drop_blank_or_bad_kebab(cls, v: list[TermLLM]) -> list[TermLLM]:
        return [t for t in v if t.term and _KEBAB_OK.match(t.term)]
