"""LLM contract checks: level 1 (whole answer unusable) and level 2 (one fact removed, posting kept)."""

import copy
import json
from pathlib import Path

import pytest

from src.errors import IntegrationError
from src.input_validation import validate_record
from src.llm_validation import check_answer
from src.scoring import count_facts

EXAMPLES = Path(__file__).parent.parent / "examples"
JOB = validate_record(json.loads((EXAMPLES / "input_valid.json").read_text()), now=2_000_000_000)
TEXT = JOB["description_text"]
GOOD = json.loads((EXAMPLES / "llm_response.json").read_text())


def answer(**changes):
    data = copy.deepcopy(GOOD)
    for path, value in changes.items():
        target = data
        keys = path.split("__")
        for k in keys[:-1]:
            target = target[k]
        target[keys[-1]] = value
    return json.dumps(data)


def warnings_for(raw):
    return check_answer(raw, TEXT, JOB["job_id"])


def test_example_answer_passes_without_warnings():
    clean, warnings = warnings_for(json.dumps(GOOD))
    assert warnings == []
    assert count_facts(clean["facts"]) == 4  # the Day 1 hand calculation: score 50, label read


# ---------------------------------------------------------------- level 1: required failure cases


def test_invalid_json_is_level_1():
    with pytest.raises(IntegrationError) as err:
        warnings_for("Sure! Here are the facts: salary unknown")
    assert err.value.code == "LLM_INVALID_JSON"


def test_json_array_is_not_an_answer():
    with pytest.raises(IntegrationError) as err:
        warnings_for("[1, 2]")
    assert err.value.code == "LLM_INVALID_JSON"


def test_code_fence_around_json_is_tolerated():
    clean, _ = warnings_for("```json\n" + json.dumps(GOOD) + "\n```")
    assert clean["facts"]["experience_required"] == GOOD["facts"]["experience_required"]


@pytest.mark.parametrize("missing", ["summary", "facts", "boilerplate_phrases"])
def test_missing_top_level_field_is_level_1(missing):
    data = copy.deepcopy(GOOD)
    del data[missing]
    with pytest.raises(IntegrationError) as err:
        warnings_for(json.dumps(data))
    assert err.value.code == "LLM_MISSING_FIELD" and err.value.field == missing


def test_missing_fact_is_level_1():
    data = copy.deepcopy(GOOD)
    del data["facts"]["salary"]
    with pytest.raises(IntegrationError) as err:
        warnings_for(json.dumps(data))
    assert err.value.code == "LLM_MISSING_FIELD" and err.value.field == "facts.salary"


@pytest.mark.parametrize(
    "change, field",
    [
        ({"facts": "none"}, "facts"),
        ({"facts__tools_and_tech": "Jira"}, "facts.tools_and_tech"),
        ({"facts__salary": 70000}, "facts.salary"),
        ({"facts__remote_policy": {"value": "sometimes", "quote": None}}, "facts.remote_policy.value"),
        ({"summary": None}, "summary"),
    ],
)
def test_wrong_shape_is_level_1(change, field):
    with pytest.raises(IntegrationError) as err:
        warnings_for(answer(**change))
    assert err.value.code == "LLM_INVALID_VALUE" and err.value.field == field


# ---------------------------------------------------------------- level 2: fact removed, posting kept


def test_invented_quote_is_removed():
    clean, warnings = warnings_for(answer(facts__team_or_reporting_line="Reporting to the CEO"))
    assert clean["facts"]["team_or_reporting_line"] is None
    assert warnings[0]["code"] == "LLM_QUOTE_NOT_IN_SOURCE" and warnings[0]["field"] == "facts.team_or_reporting_line"


@pytest.mark.parametrize(
    "salary_quote, reason",
    [
        ("5+ years of product management experience", "a pay word"),       # number, no pay word
        ("Electric car salary sacrifice scheme", "a number"),              # pay word, no number
    ],
)
def test_salary_must_have_number_and_pay_word(salary_quote, reason):
    clean, warnings = warnings_for(answer(facts__salary=salary_quote))
    assert clean["facts"]["salary"] is None
    assert warnings[0]["code"] == "LLM_FACT_MISMATCH" and reason in warnings[0]["reason"]


def test_real_salary_is_kept():
    text = TEXT + " Salary: €70,000–85,000 per year."
    clean, warnings = check_answer(answer(facts__salary="Salary: €70,000-85,000 per year"), text)
    assert clean["facts"]["salary"] == "Salary: €70,000-85,000 per year"  # dash variant still counts as verbatim
    assert warnings == []


def test_remote_policy_with_unverified_quote_becomes_not_stated():
    clean, warnings = warnings_for(answer(facts__remote_policy={"value": "remote", "quote": "100% remote"}))
    assert clean["facts"]["remote_policy"] == {"value": "not_stated", "quote": None}
    assert warnings[0]["code"] == "LLM_QUOTE_NOT_IN_SOURCE"


def test_remote_policy_without_quote_becomes_not_stated():
    clean, warnings = warnings_for(answer(facts__remote_policy={"value": "remote", "quote": None}))
    assert clean["facts"]["remote_policy"]["value"] == "not_stated"
    assert warnings[0]["code"] == "LLM_FACT_MISMATCH"


def test_list_items_are_checked_one_by_one_and_trimmed():
    phrases = ["cutting-edge platform", "fast-paced environment", "thrive in ambiguity"]
    clean, warnings = warnings_for(answer(boilerplate_phrases=phrases))
    assert clean["boilerplate_phrases"] == ["cutting-edge platform", "thrive in ambiguity"]
    assert [w["field"] for w in warnings] == ["boilerplate_phrases[1]"]


def test_too_many_items_are_cut_with_a_warning():
    tools = ["Bryq Assessment", "Vitality", "Octopus", "YellowNest", "Learnerbly", "Wellhub"]
    clean, warnings = warnings_for(answer(facts__measurable_responsibilities=tools))
    assert len(clean["facts"]["measurable_responsibilities"]) == 5
    assert warnings[0]["code"] == "LLM_FACT_MISMATCH"


def test_summary_with_an_unknown_number_is_emptied():
    clean, warnings = warnings_for(answer(summary="Senior product manager in London earning 120,000 a year in a hybrid team."))
    assert clean["summary"] == ""
    assert "numbers not in the posting" in warnings[0]["reason"]


def test_summary_of_wrong_length_is_emptied():
    clean, warnings = warnings_for(answer(summary="Product manager."))
    assert clean["summary"] == "" and warnings[0]["field"] == "summary"


def test_removed_facts_lower_the_score():
    clean, _ = warnings_for(answer(facts__hiring_process="Five interview rounds with the board"))
    assert count_facts(clean["facts"]) == 3
