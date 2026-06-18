import pytest
from pydantic import ValidationError

from papier.scoring.schema import ChunkScoreLLM


VALID = {
    "sentiment": 0.4,
    "materiality": 0.3,
    "geo_risk": 0.1,
    "contract_award": 0,
    "guidance": 1,
    "mna": 0,
    "regulatory_export": 0,
    "litigation": 0,
    "analyst_action": 0,
    "commodity_move": 0,
    "terms": [
        {"term": "guidance-cut", "weight": 0.8, "term_sentiment": -0.7},
    ],
}


def test_valid_roundtrip():
    m = ChunkScoreLLM.model_validate(VALID)
    assert m.sentiment == 0.4
    assert m.guidance == 1


def test_out_of_range_rejected():
    with pytest.raises(ValidationError):
        ChunkScoreLLM.model_validate({**VALID, "sentiment": 1.5})
    with pytest.raises(ValidationError):
        ChunkScoreLLM.model_validate({**VALID, "materiality": -0.1})


def test_flag_coercion_from_bool_and_string():
    m = ChunkScoreLLM.model_validate({**VALID, "guidance": True, "mna": "1", "litigation": "no"})
    assert m.guidance == 1
    assert m.mna == 1
    assert m.litigation == 0


def test_missing_field_rejected():
    bad = dict(VALID)
    del bad["sentiment"]
    with pytest.raises(ValidationError):
        ChunkScoreLLM.model_validate(bad)
