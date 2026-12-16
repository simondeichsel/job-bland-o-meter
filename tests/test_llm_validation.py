"""LLM contract checks: level 1 (whole answer unusable) and level 2 (one fact removed, posting kept)."""

import copy
import json
from pathlib import Path

import pytest

from src.errors import IntegrationError
from src.input_validation import validate_record
from src.llm_validation import check_answer
from src.scoring import count_facts, count_tags
from src.sentences import split_units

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
    assert count_facts(clean["facts"]) == 3
    assert count_tags(clean["sentence_tags"]) == (12, 42)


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


@pytest.mark.parametrize("missing", ["summary", "facts", "sentence_tags", "telling_sentences"])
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
        ({"sentence_tags": ["S", "G"]}, "sentence_tags"),
        ({"telling_sentences": 4}, "telling_sentences"),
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


def test_funding_amount_is_not_a_salary():
    text = TEXT + " You get a salary while building your startup or up to €500,000 in funding."
    clean, warnings = check_answer(answer(facts__salary="a salary while building your startup or up to €500,000 in funding"), text)
    assert clean["facts"]["salary"] is None and "'funding'" in warnings[0]["reason"]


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
    clean, warnings = warnings_for(answer(facts__tools_and_tech=["Bryq Assessment", "Kubernetes", " Bryq Assessment"]))
    assert clean["facts"]["tools_and_tech"] == ["Bryq Assessment"]
    assert [w["field"] for w in warnings] == ["facts.tools_and_tech[1]"]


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


def test_removed_facts_lower_the_count():
    clean, _ = warnings_for(answer(facts__experience_required="10+ years as a CPO"))
    assert count_facts(clean["facts"]) == 2


# ---------------------------------------------------------------- sentence tags

TAGS = GOOD["sentence_tags"]
S_NUMS = [int(k) for k, v in TAGS.items() if v == "S"]
G_NUM = next(int(k) for k, v in TAGS.items() if v == "G")
COUNTS = (len(S_NUMS), sum(v == "G" for v in TAGS.values()))


def test_example_tags_every_sentence():
    assert len(TAGS) == len(split_units(TEXT)) and set(TAGS.values()) <= {"S", "G", "A"}


def test_too_few_tags_is_level_1():
    first_third = {k: v for k, v in TAGS.items() if int(k) <= len(TAGS) // 3}
    with pytest.raises(IntegrationError) as err:
        warnings_for(answer(sentence_tags=first_third))
    assert err.value.code == "LLM_INVALID_VALUE" and err.value.field == "sentence_tags"


def test_missing_or_unknown_tag_counts_as_generic():
    a, b = S_NUMS[-2:]
    tags = {**TAGS, str(a): "X"}
    del tags[str(b)]
    clean, warnings = warnings_for(answer(sentence_tags=tags, telling_sentences=[S_NUMS[0]]))
    assert count_tags(clean["sentence_tags"]) == (COUNTS[0] - 2, COUNTS[1] + 2)
    assert warnings[0]["field"] == "sentence_tags" and warnings[0]["value"] == [a, b]


def test_tag_for_a_sentence_that_does_not_exist_is_ignored():
    clean, warnings = warnings_for(answer(sentence_tags={**TAGS, "999": "S"}))
    assert count_tags(clean["sentence_tags"]) == COUNTS
    assert warnings[0]["value"] == ["999"]


def test_telling_sentence_must_be_tagged_s():
    clean, warnings = warnings_for(answer(telling_sentences=[S_NUMS[0], G_NUM, str(S_NUMS[1])]))  # "7" means 7
    assert clean["telling_sentences"] == [S_NUMS[0], S_NUMS[1]]
    assert [w["value"] for w in warnings] == [G_NUM]


def test_more_than_three_telling_sentences_are_cut():
    clean, warnings = warnings_for(answer(telling_sentences=S_NUMS[:4]))
    assert clean["telling_sentences"] == S_NUMS[:3]
    assert "more than 3" in warnings[0]["reason"]
