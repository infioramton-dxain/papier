from papier.scoring.schema import ChunkScoreLLM, TermLLM


BASE = {
    "sentiment": 0.0,
    "materiality": 0.0,
    "geo_risk": 0.0,
    "contract_award": 0, "guidance": 0, "mna": 0, "regulatory_export": 0,
    "litigation": 0, "analyst_action": 0, "commodity_move": 0,
}


def test_terms_field_defaults_to_empty():
    m = ChunkScoreLLM.model_validate(BASE)
    assert m.terms == []


def test_term_normalizes_whitespace_and_case():
    m = TermLLM.model_validate({"term": "  Export Control  ", "weight": 0.5, "term_sentiment": -0.3})
    assert m.term == "export-control"


def test_term_normalizes_underscores_and_extra_dashes():
    m = TermLLM.model_validate({"term": "q3__earnings--cut", "weight": 0.5, "term_sentiment": -0.3})
    assert m.term == "q3-earnings-cut"


def test_terms_failing_kebab_check_are_dropped():
    m = ChunkScoreLLM.model_validate({**BASE, "terms": [
        {"term": "valid-term", "weight": 0.5, "term_sentiment": 0.0},
        {"term": "", "weight": 0.5, "term_sentiment": 0.0},        # blank
    ]})
    assert [t.term for t in m.terms] == ["valid-term"]


def test_term_weight_out_of_range_rejects():
    import pytest
    from pydantic import ValidationError
    with pytest.raises(ValidationError):
        TermLLM.model_validate({"term": "x", "weight": 1.5, "term_sentiment": 0.0})
    with pytest.raises(ValidationError):
        TermLLM.model_validate({"term": "x", "weight": 0.5, "term_sentiment": -2.0})
