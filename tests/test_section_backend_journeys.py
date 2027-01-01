"""Previously thin section coverage: real local storage and mocked network boundaries."""
from concurrent.futures import ThreadPoolExecutor
import json
from pathlib import Path
from unittest.mock import Mock
import urllib.parse

import pytest

from core import knowledge_library as knowledge, media_concierge as media, social_intelligence as social


def reply(data):
    response = Mock()
    response.read.return_value = json.dumps(data).encode()
    response.__enter__ = Mock(return_value=response)
    response.__exit__ = Mock(return_value=False)
    return response


@pytest.fixture
def isolated(tmp_path, monkeypatch):
    for module in (knowledge, media, social):
        monkeypatch.setattr(module, "tool_execution_blocked", lambda: False)
        if hasattr(module, "is_permitted"):
            monkeypatch.setattr(module, "is_permitted", lambda _: True)
        if hasattr(module, "audit_event"):
            monkeypatch.setattr(module, "audit_event", lambda *_: None)
    monkeypatch.setattr(knowledge, "DB_PATH", tmp_path / "knowledge.db")
    monkeypatch.setattr(knowledge, "EXPORT_DIR", tmp_path / "exports")
    monkeypatch.setattr(social, "CALENDAR_FILE", tmp_path / "drafts.json")
    return tmp_path


def test_knowledge_import_search_duplicate_and_distinct_exports(isolated):
    a = isolated / "first.md"
    b = isolated / "second.md"
    a.write_text("# Chapter one\nalpha AND beta\n# Chapter two\nknowledge", encoding="utf-8")
    b.write_text("different document", encoding="utf-8")
    ra = knowledge.import_document(a, "Same title")
    rb = knowledge.import_document(b, "Same title")
    assert ra["ok"] and rb["ok"] and ra["chapters"] == 2
    assert knowledge.import_document(a)["duplicate"]
    assert len(knowledge.list_documents()) == 2
    assert knowledge.search_library("AND")[0]["doc_id"] == ra["doc_id"]
    assert not knowledge.search_library("???")
    ea, eb = (knowledge.export_to_obsidian(r["doc_id"]) for r in (ra, rb))
    assert ea["ok"] and eb["ok"] and ea["path"] != eb["path"]
    assert "alpha AND beta" in Path(ea["path"]).read_text()
    assert "different document" in Path(eb["path"]).read_text()


def test_knowledge_invalid_input_and_permission_revoke(isolated, monkeypatch):
    bad = isolated / "bad.unsupported"
    bad.write_text("fixture")
    assert not knowledge.import_document(bad)["ok"]
    assert not knowledge.import_document(isolated / "missing.txt")["ok"]
    assert not knowledge.export_to_obsidian(999)["ok"]
    file = isolated / "document.txt"
    file.write_text("fixture")
    monkeypatch.setattr(knowledge, "is_permitted", lambda _: False)
    assert not knowledge.import_document(file)["ok"]
    assert not knowledge.export_to_obsidian(1)["ok"]


def test_knowledge_discovery_reports_failure_partial_and_empty_success(isolated, monkeypatch):
    request = Mock(side_effect=TimeoutError("fixture"))
    monkeypatch.setattr(knowledge.urllib.request, "urlopen", request)
    assert not knowledge.discover_books("test")["ok"]
    request.side_effect = [reply({"docs": []}), TimeoutError()]
    result = knowledge.discover_books("test")
    assert result["ok"] and result["partial"] and result["count"] == 0
    request.side_effect = [reply({"docs":[{"title":"Book","key":"/works/fixture"}]}),
                           reply({"results":[{"title":"Public-domain fixture","id":1}]})]
    result = knowledge.discover_books("test")
    assert result["ok"] and not result["partial"] and result["count"] == 2
    assert "UNTRUSTED" in result["untrusted_note"]


def test_knowledge_stop_mid_fetch_no_second_source(isolated, monkeypatch):
    state = [False]
    monkeypatch.setattr(knowledge, "tool_execution_blocked", lambda: state[0])
    def response(*_args, **_kw):
        state[0] = True
        return reply({"docs": [{"title":"discard"}]})
    request = Mock(side_effect=response)
    monkeypatch.setattr(knowledge.urllib.request, "urlopen", request)
    assert knowledge.discover_books("test")["results"] == []
    assert request.call_count == 1


def test_social_concurrent_drafts_remain_drafts_and_unique(isolated):
    with ThreadPoolExecutor(max_workers=8) as executor:
        results = list(executor.map(lambda n: social.add_draft("social","topic",f"body {n}"), range(35)))
    assert all(r["ok"] for r in results)
    rows = social.list_drafts()
    assert len(rows) == 35 and len({r["id"] for r in rows}) == 35
    assert {r["status"] for r in rows} == {"draft_pending_approval"}


def test_social_corruption_and_permission_do_not_overwrite(isolated, monkeypatch):
    social.CALENDAR_FILE.write_bytes(b"broken")
    assert not social.add_draft("social", "topic", "body")["ok"]
    assert social.CALENDAR_FILE.read_bytes() == b"broken"
    monkeypatch.setattr(social, "is_permitted", lambda _: False)
    assert not social.add_draft("social", "topic", "body")["ok"]
    assert social.CALENDAR_FILE.read_bytes() == b"broken"


def test_social_public_fetch_never_returns_revoked_result(isolated, monkeypatch):
    request = Mock(return_value=reply([{"account":{"acct":"fixture"},"content":"fixture"}]))
    monkeypatch.setattr(social.urllib.request, "urlopen", request)
    assert not social.fetch_mastodon_tag("!!!")["ok"]
    request.assert_not_called()
    r = social.fetch_mastodon_tag("news")
    assert r["ok"] and "UNTRUSTED" in r["wrapped"]
    monkeypatch.setattr(social, "tool_execution_blocked", lambda: True)
    assert not social.fetch_mastodon_tag("news")["ok"]
    assert request.call_count == 1


def test_movies_unconfigured_manual_handoff_and_encoded_credential(isolated, monkeypatch):
    request = Mock()
    monkeypatch.setattr(media.urllib.request, "urlopen", request)
    monkeypatch.setattr(media, "load_api_keys", dict)
    assert not media.search_movies("")["ok"]
    r = media.search_movies("a & b")
    assert r["provider"] == "manual_handoff" and not r["results"]
    request.assert_not_called()
    monkeypatch.setattr(media, "load_api_keys", lambda: {"tmdb_api_key": "fixture&token"})
    request.return_value = reply({"results":[{"title":"Fixture"}]})
    r = media.search_movies("a & b")
    assert r["ok"] and r["results"][0]["title"] == "Fixture"
    assert urllib.parse.parse_qs(urllib.parse.urlsplit(request.call_args.args[0].full_url).query)["api_key"] == ["fixture&token"]
    request.side_effect = ValueError("fixture&token")
    r = media.search_movies("movie")
    assert not r["ok"] and "fixture&token" not in str(r)
    monkeypatch.setattr(media, "tool_execution_blocked", lambda: True)
    request.reset_mock()
    assert not media.search_movies("movie")["ok"]
    request.assert_not_called()
