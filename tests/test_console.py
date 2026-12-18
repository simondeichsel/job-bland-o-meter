"""Terminal output: readable, plain text when not a terminal, every rejection shows code, job and field."""

import json
from pathlib import Path

from src import console as ui
from src.integration import _short, main
from tests.fakes import FakeProvider

EXAMPLES = Path(__file__).parent.parent / "examples"
GOOD = (EXAMPLES / "llm_response.json").read_text()
ANSI = "\033["


def test_no_colour_when_output_is_not_a_terminal(capsys):
    assert ui.green("ok") == "ok" and ANSI not in ui.title("Result")


def test_no_colour_with_no_color_set(monkeypatch):
    monkeypatch.setattr("sys.stdout.isatty", lambda: True, raising=False)
    monkeypatch.setenv("NO_COLOR", "1")
    assert ui.red("x") == "x"


def test_colour_on_a_terminal(monkeypatch):
    monkeypatch.setattr("src.console._colour_on", lambda: True)
    assert ui.green("ok").startswith(ANSI) and ui.label("clear").endswith("\033[0m")


def test_label_is_padded_before_colouring(monkeypatch):
    monkeypatch.setattr("src.console._colour_on", lambda: True)
    assert "clear       " in ui.label("clear")  # padding sits inside the colour, so columns stay aligned


def test_error_lines_show_code_job_field_and_message():
    head, body = ui.error_lines("INPUT_TOO_SHORT", "too short", "job-1", "description")
    assert "INPUT_TOO_SHORT" in head and "job job-1" in head and "field 'description'" in head
    assert body.strip() == "too short"


def test_short_cuts_at_a_word_and_marks_it():
    assert _short("Senior Product Manager", 40) == "Senior Product Manager"
    cut = _short("Lead Technical Product Manager, Rail Distribution", 30)
    assert cut.endswith("…") and len(cut) <= 30 and not cut[:-1].endswith(" ")


def test_invalid_input_run_prints_each_rejection_and_a_clear_result(tmp_path, monkeypatch, capsys):
    monkeypatch.chdir(tmp_path)
    monkeypatch.setattr("src.integration.make_provider", lambda name=None: FakeProvider(GOOD))
    assert main(["--from-file", str(EXAMPLES / "input_invalid.json"), "--location-rule", "any", "--destination", "mock"]) == 0
    out = capsys.readouterr().out
    for code in ("INPUT_MISSING_FIELD", "INPUT_INVALID_TYPE", "INPUT_TOO_SHORT"):
        assert code in out
    assert "0 rows written: all 3 postings failed the input check" in out and "before any AI call" in out


def test_run_that_cannot_start_prints_failed_with_code(tmp_path, monkeypatch, capsys):
    monkeypatch.chdir(tmp_path)
    for k in ("OPENAI_API_KEY", "OPENROUTER_API_KEY", "COHERE_API_KEY"):
        monkeypatch.delenv(k, raising=False)
    (tmp_path / "in.json").write_text(json.dumps([]))
    assert main(["--provider", "auto", "--from-file", "in.json"]) == 1
    out = capsys.readouterr().out
    assert "FAILED: the run could not start" in out and "LLM_API_ERROR" in out and "no LLM key found" in out


def test_demo_prints_labels_and_the_recorded_model(tmp_path, monkeypatch, capsys):
    root = Path(__file__).parent.parent
    monkeypatch.chdir(tmp_path)
    (tmp_path / "examples").symlink_to(root / "examples")
    assert main(["--demo"]) == 0
    out = capsys.readouterr().out
    assert "Done: 7 rows written" in out and "recorded answers from command-a-03-2025" in out
    assert "clear 4 · some details 1 · vague 2" in out and "Facts removed 13" in out


def test_missing_package_prints_the_fix_instead_of_a_traceback(tmp_path, monkeypatch, capsys):
    monkeypatch.chdir(tmp_path)
    monkeypatch.setattr("src.integration.make_provider", lambda name=None: FakeProvider(GOOD))

    def no_gspread(destination=None):
        raise ModuleNotFoundError("No module named 'gspread'", name="gspread")

    monkeypatch.setattr("src.integration.make_client", no_gspread)
    assert main(["--destination", "sheets", "--from-file", str(EXAMPLES / "input_valid.json")]) == 1
    out = capsys.readouterr().out
    assert "Python package 'gspread' is not installed" in out and "source .venv/bin/activate" in out
