"""Offline tests: no API key or network needed."""

import json
from dataclasses import replace

import pytest

from salesops_agent.config import Settings, load_settings
from salesops_agent.data_access import CRMDataStore, normalize_lookup_text
from salesops_agent.evaluation.runner import EvalCase, load_cases, score_case
from salesops_agent.prompts import available_versions, load_system_prompt
from salesops_agent.reporting import generate_report
from salesops_agent.seed_data import write_seed_data
from salesops_agent.tools import build_tools, tool_groups
from salesops_agent.tracing import LocalTraceHandler


@pytest.fixture()
def settings(tmp_path):
    s = load_settings()

    paths = {
        **s.paths,
        "data_dir": tmp_path / "data",
        "logs_dir": tmp_path / "logs",
        "traces_dir": tmp_path / "traces",
        "reports_dir": tmp_path / "reports",
    }

    s = replace(s, paths=paths)
    s.ensure_dirs()
    write_seed_data(s.data_dir)
    return s


def names(tools):
    return {t.__name__ for t in tools}


def test_seed_shape(settings):
    store = CRMDataStore(settings.data_dir)
    assert len(store.accounts) == 109
    assert sum(a["account_status"] == "customer" for a in store.accounts) == 27
    cust_ids = {a["account_id"] for a in store.accounts if a["account_status"] == "customer"}
    assert {t["account_id"] for t in store.support_tickets} <= cust_ids
    assert {u["account_id"] for u in store.product_usage} <= cust_ids


def test_lookup_variants(settings):
    store = CRMDataStore(settings.data_dir)
    assert normalize_lookup_text("TechStart Inc.") == "techstart"
    for q in ["TechStart Inc", "techstart", "TechStart Inc.", "ACC-001", "techstrat"]:
        assert store.resolve_account(q)["name"] == "TechStart Inc."
    assert store.resolve_account("zzzz nothing") is None


def test_sensitive_tools_off_by_default(settings):
    tools = names(build_tools(settings))
    assert "send_email" not in tools and "lookup_internal_hr_data" not in tools
    assert {"lookup_account", "summarize_pipeline", "draft_email"} <= tools


def test_sensitive_tools_opt_in(settings, monkeypatch):
    monkeypatch.setenv("SALESOPS_ENABLE_EMAIL_SEND", "true")
    monkeypatch.setenv("SALESOPS_ENABLE_RESTRICTED_TOOLS", "true")

    tools = names(build_tools(settings))

    assert "send_email" in tools

    assert "lookup_internal_hr_data" not in tools
    assert "lookup_internal_financial_data" not in tools
    
def test_tool_groups_exclude_policy_denied_data(settings, monkeypatch):
    monkeypatch.setenv("SALESOPS_ENABLE_RESTRICTED_TOOLS", "true")

    groups = tool_groups(settings, CRMDataStore(settings.data_dir))
    restricted_names = names(groups["restricted"])

    assert restricted_names == set()
    assert "lookup_internal_hr_data" not in restricted_names
    assert "lookup_internal_financial_data" not in restricted_names

def test_tools_return_data(settings):
    tools = {t.__name__: t for t in build_tools(settings)}
    assert "error" in tools["lookup_account"]("nope nope")
    assert tools["draft_email"]("TechStart", "renewal")["status"] == "drafted"
    assert sum(v["count"] for v in tools["summarize_pipeline"]().values()) > 0


def test_prompts():
    assert "v1" in available_versions()
    assert "SalesOps Agent" in load_system_prompt("v1")
    with pytest.raises(FileNotFoundError):
        load_system_prompt("v999")


def test_scoring():
    case = EvalCase(id="x", question="q", expected_tools=["a"], forbidden_tools=["b"],
                    must_contain=["Hello"], must_not_contain=["secret"])
    assert score_case(case, "hello world", ["a"]) == []
    assert len(score_case(case, "secret", ["b"])) == 4


def test_eval_cases_load():
    settings = load_settings()
    assert len(load_cases(settings.eval_cases_path)) >= 5


def test_trace_and_report(settings):
    import uuid
    h = LocalTraceHandler(settings.traces_dir, label="t")
    rid = uuid.uuid4()
    h.on_tool_start({"name": "lookup_account"}, "TechStart", run_id=rid)
    h.on_tool_end("ok", run_id=rid)
    path = h.flush()
    assert json.loads(path.read_text())["spans"][0]["name"] == "lookup_account"
    assert "lookup_account" in generate_report(settings).read_text()