# Evidence

Real runs of the integration and the tests for each required failure case.
Full per-posting evidence of every run is written to `runs/{run_id}/` (not committed); a copy of one run is here.

## Successful run (Arbeitnow → gpt-5.5 → checks → Google Sheets)

| File | What it shows |
|---|---|
| [day3_success_run_to_sheets.txt](day3_success_run_to_sheets.txt) | 2,667 live postings → 20 product management jobs in Germany or remote → 20 rows written to the `jobs` tab. 3 unverifiable facts were removed, no posting was hidden. |
| [day3_success_summary.json](day3_success_summary.json) | The run's `summary.json`: counts, labels, rejected records. |
| [day3_success_one_posting.json](day3_success_one_posting.json) | Everything about one row: source record, exact LLM input, raw LLM answer, removed fact (a 2-character "AI" quote), the row sent, and the Google Sheets response (`updatedRange`). The row's `evidence_ref` column points to this kind of file. |
| [day2_connection_check.txt](day2_connection_check.txt) | Day 2: both systems connected and tested without the LLM. |

## Required failure cases (brief: "handle at least these cases")

| Failure case | Code | Real run | Test |
|---|---|---|---|
| Missing required input field | `INPUT_MISSING_FIELD` | [day4_failure_invalid_input.txt](day4_failure_invalid_input.txt) | `test_invalid_examples_give_the_documented_code` |
| Invalid input type | `INPUT_INVALID_TYPE` | [day4_failure_invalid_input.txt](day4_failure_invalid_input.txt) | `test_field_rules` |
| LLM response that is not valid JSON | `LLM_INVALID_JSON` | – (real models in JSON mode don't do this; simulated) | [day4_tests_failure_cases.txt](day4_tests_failure_cases.txt): `test_invalid_json_is_level_1`, `test_unusable_llm_answer_is_not_written_but_listed` |
| LLM response with a missing field | `LLM_MISSING_FIELD` | – (simulated) | `test_missing_top_level_field_is_level_1`, `test_second_unusable_answer_raises_with_both_attempts` |
| Destination API failure | `DEST_AUTH_ERROR`, `DEST_API_ERROR` | [day4_failure_destination_auth.txt](day4_failure_destination_auth.txt) (wrong sheet ID), [day2_failure_missing_tab.txt](day2_failure_missing_tab.txt) | `test_destination_failure_is_reported_and_nothing_is_written`, `test_destination_auth_failure_stops_the_run` |
| Duplicate source record | `DUPLICATE_SOURCE_RECORD` | [day4_second_run_no_duplicates.txt](day4_second_run_no_duplicates.txt): the 20 jobs of the first run are recognised, 32 repeats between API pages are removed | `test_second_run_adds_no_duplicate` |

Extra:

| Case | Real run |
|---|---|
| Free path: 5 live postings with a **free Cohere trial key**, written to the CSV mock | [day5_free_cohere_run.txt](day5_free_cohere_run.txt): 5 written, 5 unverifiable facts removed |
| LLM provider refuses the request (bad API key) | [day4_failure_llm_api.txt](day4_failure_llm_api.txt): `LLM_API_ERROR`, posting not written, run continues |
| One wrong fact in an otherwise good answer | `test_one_bad_fact_keeps_the_posting`: a "€2M Series A funding" salary is removed, the posting is still written |
