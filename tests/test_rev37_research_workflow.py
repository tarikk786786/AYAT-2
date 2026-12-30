"""Research stages use real persisted state and synthetic provider/web responses."""
import json
from pathlib import Path
from unittest.mock import Mock

import pytest

from core.tasks import research as R
from core.tasks.agents import FALLBACK
from core.tasks.brain import NoModel
from core.tasks.engine import TaskEngine


def text_reply(text):
    return {"text": text, "calls": []}


def call(name, args, ident="call"):
    return {"id": ident, "name": name, "args": args}


class OfflineTools:
    names = ["search_web", "fetch_page"]

    def __init__(self):
        self.on_page = None
        self.executions = []

    def declarations(self):
        return [{"name": n, "description": "fixture", "parameters": {}} for n in self.names]

    def execute(self, name, args):
        self.executions.append((name, args))
        if name == "fetch_page":
            url = args["url"]
            if "unread" not in url:
                self.on_page(url, {"url": url, "title": "Fixture source", "text":
                                   "The fictional sample contains three apples. Independent measurements agree."})
        return "synthetic tool result"


@pytest.fixture
def setup(tmp_path):
    def factory(ask, flags=None, rounds=30):
        engine = TaskEngine(tmp_path / "tasks", tmp_path / "reports", [], autostart=False,
                            ask_fn=ask, clock=lambda: 1000,
                            context_fn=lambda: {"assistant_name":"AYAT","user_name":"QA","language":"English"})
        task = engine.start("Research sample apples", minutes=10, rounds=rounds)
        tools = OfflineTools()
        runner = R.ResearchRunner(engine, task["id"], flags or {"halt":False,"cancel":False,"finish":False},
                                  ask, tools, FALLBACK)
        return runner, engine, task["id"], tools
    return factory


@pytest.mark.parametrize("quote,page,expected", [
    ("apples", "APPLES!", "exact"),
    ("art", "cart", "missing"),
    ("İstanbul", "ISTANBUL", "exact"),
    ("", "page", "missing"),
    ("a b c d e f g h i j k l", "a b c d e f g h i j k extra", "partial"),
    ("made up words", "different content", "missing"),
])
def test_quote_support_is_word_bounded(quote, page, expected):
    assert R.quote_support(quote, page) == expected


def test_research_real_plan_investigation_review_and_revision(setup):
    page1 = "https://fixture.test/one"
    page2 = "https://fixture.test/two"
    good = {"claim":"Three apples", "source_url":page1, "quote":"sample contains three apples"}
    second = {**good,"source_url":page2,"stance":"contradicts","date":"2024"}
    responses = [
        text_reply(json.dumps({"goal":"Sample","report_language":"English","subquestions":[{"q":"How many?", "queries":["sample"]}]})),
        {"text":"Investigating", "calls":[call("search_web",{"query":"sample"},"1"),
                                             call("search_web",{"query":"sample"},"2"),
                                             call("record_finding",good,"3")]},
        {"calls":[call("subquestion_done",{"summary":"premature","confidence":"low"})]},
        {"calls":[call("record_finding",second,"4"),call("subquestion_done",{"summary":"Evidence gathered","confidence":"high"},"5")]},
        text_reply('{"gaps":[{"q":"Confirm context","queries":["context"]}]}'),
        text_reply("No more evidence found"),
        text_reply('{"gaps":[]}'),
        text_reply('{"gaps":[]}'),
        text_reply("Three apples [1, 2]. There were 900 apples [99]."),
        text_reply('{"unsupported":[{"statement":"900 apples","why":"not supported"}]}'),
        text_reply("Three apples [1, 2]. The fictional evidence is limited.")
    ]
    ask = Mock(side_effect=responses)
    runner, engine, tid, tools = setup(ask)
    engine.steer(tid, "Only use the fixture.")
    runner.run()
    task = engine.get(tid)
    assert task["status"] == "done"
    result = task["result"]
    assert "900 apples" not in result
    assert "Three apples [1, 2]" in result
    assert "2 findings from 2 sources (2 read in full)" in result
    assert "2 of 2 quotes verified" in result
    assert page1 in result and page2 in result
    assert "Only use the fixture" in str(ask.call_args_list)
    assert tools.executions.count(("search_web",{"query":"sample"})) == 1
    assert task["research"]["plan"]["subqs"][0]["nudged"]
    assert task["research"]["plan"]["subqs"][1]["gap"]
    assert Path(task["report"]).is_file()
    assert runner.store.load_turns(tid,"sq1")
    engine.shutdown()


@pytest.mark.parametrize("transient,status", [(True,"waiting_quota"),(False,"failed")])
def test_model_failure_persists_research_state(setup, transient, status):
    ask = Mock(side_effect=NoModel("fixture unavailable",transient))
    runner, engine, tid, _ = setup(ask)
    runner.run()
    assert engine.get(tid)["status"] == status
    engine.shutdown()


def test_finish_before_plan_produces_honest_report(setup):
    ask = Mock(return_value=text_reply("No research was conducted."))
    runner, engine, tid, _ = setup(ask, {"halt":False,"cancel":False,"finish":True})
    runner.run()
    result = engine.get(tid)
    assert result["status"] == "done"
    assert "No sources were recorded" in result["result"]
    assert "0 findings" in result["result"]
    assert ask.call_count == 1
    engine.shutdown()


def test_cancel_and_bad_evidence_recording(setup):
    ask = Mock()
    runner, engine, tid, _ = setup(ask, {"halt":False,"cancel":True,"finish":False})
    runner.run()
    assert engine.get(tid)["status"] == "cancelled"
    ask.assert_not_called()
    assert "needs the claim" in runner._record(1, {"claim":"test","source_url":"file:///private"})
    assert "unverified" in runner._record(1, {"claim":"x","source_url":"https://unread.test","quote":"fake"})
    assert "not on the page" in runner._record(1, {"claim":"x","source_url":"https://fixture.test","quote":"invented"})
    assert "Without a quote" in runner._record(1, {"claim":"x","source_url":"https://fixture.test"})
    assert [x["support"] for x in runner._findings()] == ["unread","missing","no-quote"]
    engine.shutdown()


def test_round_budget_exhaustion_skips_new_research(setup):
    ask = Mock(side_effect=[text_reply('{"subquestions":[{"q":"question"}]}'),text_reply("Not investigated.")])
    runner, engine, tid, tools = setup(ask, rounds=1)
    runner.run()
    assert engine.get(tid)["status"] == "done"
    assert not tools.executions
    assert "not investigated" in engine.get(tid)["research"]["plan"]["subqs"][0]["summary"]
    assert ask.call_count == 2
    engine.shutdown()
