import json
import runpy
from pathlib import Path
from unittest.mock import Mock

import pytest


ROOT = Path(__file__).resolve().parents[1]


@pytest.fixture
def harness():
    return runpy.run_path(str(ROOT / ".github/scripts/beta_automation.py"))


def caption_source(*parts):
    literals = "\n".join(f"    {part!r}" for part in parts)
    return f"import streamlit as st\n\nst.caption(\n{literals}\n)\n".encode()


def test_harness_changes_only_the_approved_caption(harness):
    original = caption_source(harness["COPY"]["empty_orders"])
    revised = harness["revised_dashboard"](
        {"target": "empty_orders", "replacement": "Paper orders appear here after submission."},
        original,
    )
    assert revised == b'import streamlit as st\n\nst.caption(\n    "Paper orders appear here after submission."\n)\n'


@pytest.mark.parametrize("change", [
    {"target": "src/lockean_lite/autonomous_session.py", "replacement": "Open paper orders"},
    {"target": "empty_orders", "replacement": '";\nimport os; os.system("bad")'},
    {"target": "empty_orders", "replacement": "Use https://example.test/next"},
])
def test_harness_rejects_out_of_scope_or_non_text_model_output(harness, change):
    with pytest.raises(ValueError):
        harness["revised_dashboard"](change, caption_source(harness["COPY"]["empty_orders"]))


def test_publish_failing_test_logs_without_git_writes(harness, monkeypatch, tmp_path):
    publish = harness["publish"]
    locals_ = publish.__globals__
    comment = Mock()
    git = Mock()
    monkeypatch.setitem(locals_, "issue", Mock())
    monkeypatch.setitem(locals_, "comment", comment)
    monkeypatch.setattr(locals_["subprocess"], "run", git)
    log = tmp_path / "pytest.txt"
    log.write_text(
        "FAILED tests/test_beta_dashboard.py::TestDashboard::test_caption[with spaces] - AssertionError\n"
        "FAILED tests/test_beta_dashboard.py::TestDashboard::test_caption[another case] - AssertionError\n"
        "ERROR tests/test_render.py - ImportError\n"
        + "x" * 7000 + "\nFailed: @example <unsafe>",
        encoding="utf-8",
    )
    publish(4, "unused", "failure", str(log))
    message = comment.call_args.args[1]
    assert message.startswith("Beta draft failed pytest. No PR was opened.")
    assert "**Failed tests or collection errors:** test&#95;caption, test&#95;render.py" in message
    assert "&#64;example &lt;unsafe&gt;" in message
    git.assert_not_called()


def test_publisher_uses_a_new_draft_branch_and_only_dashboard_source(harness, monkeypatch, tmp_path):
    publish = harness["publish"]
    locals_ = publish.__globals__
    item = {"title": "[Beta Feedback] Orders copy", "body": "Synthetic feedback", "labels": []}
    monkeypatch.setitem(locals_, "issue", Mock(return_value=item))
    monkeypatch.setitem(locals_, "apply", Mock())
    gh = Mock()
    monkeypatch.setitem(locals_, "gh", gh)
    git = Mock()
    monkeypatch.setattr(locals_["subprocess"], "run", git)
    monkeypatch.setattr(locals_["subprocess"], "check_output", Mock(side_effect=["abc\n", "abc\trefs/heads/main\n"]))
    monkeypatch.setenv("GITHUB_RUN_ID", "100")
    monkeypatch.setenv("GITHUB_RUN_ATTEMPT", "1")
    monkeypatch.setenv("GITHUB_EVENT_NAME", "workflow_dispatch")
    proposal = tmp_path / "proposal.json"
    proposal.write_text(json.dumps({
        "change": {"target": "empty_orders"}, "identity": harness["issue_identity"](item),
    }), encoding="utf-8")
    log = tmp_path / "pytest.txt"
    log.write_text("==== 17 passed in 0.2s ====", encoding="utf-8")
    publish(4, str(proposal), "success", str(log))
    commit, push = [call.args[0] for call in git.call_args_list]
    assert commit[-2:] == ["--", str(Path("dashboard/app.py"))]
    assert push == ["git", "push", "origin", "HEAD:refs/heads/beta-ai/issue-4-run-100-1"]
    assert "--draft" in gh.call_args.args
    assert "Refs #4" in gh.call_args.args[-1]
    assert "17 passed" in gh.call_args.args[-1]

def test_public_triage_budget_uses_immutable_prior_issue_numbers(harness, monkeypatch):
    from datetime import datetime, timezone

    allowed = harness["within_triage_budget"]
    items = [
        {"number": i, "created_at": "2024-01-03T15:00:00Z", "title": "[Beta Feedback] Synthetic"}
        for i in range(1, 23)
    ]
    monkeypatch.setitem(allowed.__globals__, "pages", Mock(return_value=items))
    now = datetime(2024, 1, 3, 16, tzinfo=timezone.utc)
    assert allowed(items[19], now)
    items[0]["title"] = "Renamed after triage"
    assert not allowed(items[20], now)
    assert harness["fallback_triage"]({"title": "Dashboard crash", "body": ""})["category"] == "bug"


def test_bot_escapes_markdown_images_and_mentions(harness):
    assert harness["safe_text"]("![a](https://example.test) @person").startswith("&#33;&#91;a&#93;")
    assert "&#64;person" in harness["safe_text"]("@person")

def test_openai_key_crlf_is_trimmed_from_authorization_header(harness, monkeypatch):
    from io import BytesIO

    monkeypatch.setenv("OPENAI_API_KEY", " test-key\r\n")
    complete = harness["complete"]
    response = BytesIO(json.dumps({
        "status": "completed",
        "output": [{"type": "message", "content": [{"type": "output_text", "text": "{}"}]}],
    }).encode())
    opener = Mock(return_value=response)
    monkeypatch.setitem(complete.__globals__, "urlopen", opener)

    assert complete("Classify feedback", {}, {}) == {}
    assert opener.call_args.args[0].get_header("Authorization") == "Bearer test-key"


def test_gh_trims_both_github_token_aliases(harness, monkeypatch):
    gh = harness["gh"]
    monkeypatch.setenv("GH_TOKEN", "sample-gh-token\r\n")
    monkeypatch.setenv("GITHUB_TOKEN", " sample-github-token\t")
    run = Mock(return_value=Mock(stdout="{}"))
    monkeypatch.setattr(gh.__globals__["subprocess"], "run", run)

    gh("api", "example")
    env = run.call_args.kwargs["env"]
    assert env["GH_TOKEN"] == "sample-gh-token"
    assert env["GITHUB_TOKEN"] == "sample-github-token"

def test_triage_uses_real_streamlit_paths_and_filters_guesses(harness, monkeypatch):
    monkeypatch.chdir(ROOT)
    triage = harness["triage"]
    scope = triage.__globals__
    monkeypatch.setitem(scope, "issue", Mock(return_value={"title": "[Beta Feedback] Chart", "body": ""}))
    monkeypatch.setitem(scope, "within_triage_budget", Mock(return_value=True))
    model = Mock(return_value={
        "category": "bug", "summary": "Equity chart breaks.", "priority": "medium",
        "files": ["dashboard/app.py", "frontend/components/Chart.tsx", "dashboard/app.py"],
    })
    monkeypatch.setitem(scope, "complete", model)
    monkeypatch.setitem(scope, "pages", Mock(return_value=[{"name": "bug"}]))
    monkeypatch.setitem(scope, "api", Mock())
    comment = Mock()
    monkeypatch.setitem(scope, "comment", comment)

    triage(36)

    prompt, _, schema = model.call_args.args
    expected = [
        "dashboard/app.py", "src/lockean_lite/beta_session.py",
        "src/lockean_lite/backtest_runner.py", "src/lockean_lite/data_loader.py",
    ]
    assert all(path in prompt and (ROOT / path).is_file() for path in expected)
    assert schema["files"]["items"]["enum"] == expected
    assert "**Likely files:** `dashboard/app.py`\n" in comment.call_args.args[1]
    assert "Chart.tsx" not in comment.call_args.args[1]

def test_builder_can_expand_the_live_cycle_caption_for_sh(harness):
    first, rest = harness["COPY"]["paper_cycle_caption"].split("Signal Proposal", 1)
    original = caption_source(first, "Signal Proposal" + rest)
    replacement = (
        'Runs one complete autonomous loop: live SPY market data → signal proposal → '
        'Lockean Authority & risk check → an Alpaca Paper order if approved. '
        'On a bearish signal, the app may buy "SH" (ProShares Short S&P 500), '
        'an inverse ETF that targets the opposite daily market move.'
    )
    revised = harness["revised_dashboard"](
        {"target": "paper_cycle_caption", "replacement": "  " + replacement + "\n"}, original,
    )
    assert replacement.encode().replace(b'"', b'\\"') in revised
    assert revised.count(b"import streamlit as st") == original.count(b"import streamlit as st")


def test_rejected_proposal_is_reported_without_git_writes(harness, monkeypatch, tmp_path):
    monkeypatch.chdir(ROOT)
    propose = harness["propose"]
    scope = propose.__globals__
    monkeypatch.setitem(scope, "issue", Mock(return_value={
        "title": "[Beta Feedback] Broad change", "body": "Rewrite the strategy", "labels": [],
    }))
    monkeypatch.setitem(scope, "complete", Mock(return_value={
        "target": "strategy_engine", "replacement": "Change trade logic.",
    }))
    comment = Mock()
    monkeypatch.setitem(scope, "comment", comment)
    git = Mock()
    monkeypatch.setattr(scope["subprocess"], "run", git)
    artifact = tmp_path / "proposal.json"

    propose(36, str(artifact))
    assert json.loads(artifact.read_text())["change"]["target"] == "manual_review"
    comment.assert_not_called()
    harness["publish"](36, str(artifact), "skipped", "unused")
    assert comment.call_args.args == (
        36, "Automated PR builder only supports safe UI caption/copy edits in dashboard/app.py; "
        "broader changes require manual implementation",
    )
    git.assert_not_called()
