"""No live egress: reproduce Rev42 region, privacy, cache and cancellation defects."""
import sqlite3
from unittest.mock import Mock

import pytest

from core import nearby_alerts as na


@pytest.fixture
def fixture(monkeypatch, tmp_path):
    cfg = {"city": "Sambalpur", "country": "India", "sources": ["news"]}
    monkeypatch.setattr(na, "AWARENESS_DB", tmp_path / "awareness.db")
    monkeypatch.setattr(na, "get_alerts_config", lambda: dict(cfg))
    monkeypatch.setattr(na, "is_emergency_stopped", lambda: False)
    monkeypatch.setattr(na, "is_permitted", lambda _: True)
    fetch = Mock(return_value={"entries": [{"title": "Sambalpur fixture", "link": "https://example.test/1", "source": "Fixture"}]})
    monkeypatch.setattr("core.discovery_engine.fetch_rss_feed", fetch)
    monkeypatch.setattr("core.discovery_engine.search_web_ddg", Mock(side_effect=AssertionError("unexpected egress")))
    return cfg, fetch


@pytest.mark.parametrize("stop,permit", [(True, True), (False, False)])
def test_direct_and_monitor_paths_deny_without_egress(fixture, monkeypatch, stop, permit):
    _, fetch = fixture
    monkeypatch.setattr(na, "is_emergency_stopped", lambda: stop)
    monkeypatch.setattr(na, "is_permitted", lambda _: permit)
    urlopen = Mock(side_effect=AssertionError("unexpected egress"))
    monkeypatch.setattr(na.urllib.request, "urlopen", urlopen)
    assert not na.fetch_nearby_news_and_alerts(city="Sambalpur")["ok"]
    assert not na.fetch_city_weather("Sambalpur")["ok"]
    assert not na.geocode_city("Sambalpur")["ok"]
    assert na.detect_current_city_if_permitted() is None
    assert not na.AwarenessMonitor().sync_now(force=True)["ok"]
    fetch.assert_not_called(); urlopen.assert_not_called()


def test_city_specific_cache_and_local_classification(fixture):
    cfg, _ = fixture
    assert na.fetch_nearby_news_and_alerts()["ok"]
    assert na.list_awareness_items()[0]["tier"] == "local"
    cfg["city"] = "Cuttack"
    assert na.list_awareness_items() == []
    assert na.list_awareness_items(city="Sambalpur")[0]["title"] == "Sambalpur fixture"


def test_permission_revoked_during_fetch_discards_result(fixture, monkeypatch):
    _, fetch = fixture
    granted = [True]
    monkeypatch.setattr(na, "is_permitted", lambda _: granted[0])
    def response(*a, **k):
        granted[0] = False
        return {"entries": [{"title": "discard me", "link": "https://example.test/2"}]}
    fetch.side_effect = response
    assert not na.fetch_nearby_news_and_alerts()["ok"]
    assert na.list_awareness_items() == []


def test_stop_and_restart_between_source_and_commit(fixture):
    _, fetch = fixture
    monitor = na.AwarenessMonitor()
    def response(*a, **k):
        monitor.stop()
        return {"entries": [{"title": "discard stale", "link": "https://example.test/2"}]}
    fetch.side_effect = response
    assert not monitor.sync_now(force=True)["ok"]
    assert na.list_awareness_items() == []


def test_distinct_urls_and_escalation_and_publication(fixture):
    items = [{"title": "A" * 80, "url": "https://example.test/1", "urgency": 1},
             {"title": "A" * 80, "url": "https://example.test/2", "urgency": 1},
             {"title": "old", "url": "https://example.test/old", "published_at": "Wed, 1 Jan 2020 12:00:00 GMT"}]
    assert na._store_awareness_items(items) == []
    assert len(na.list_awareness_items()) == 2
    assert na.mark_all_awareness_read()["marked_read"] == 3
    items[0]["urgency"] = 2
    assert len(na._store_awareness_items([items[0]])) == 1
    assert len(na.list_awareness_items(unread_only=True)) == 1
    assert na._store_awareness_items([items[0]]) == []
    with sqlite3.connect(na.AWARENESS_DB) as con:
        assert con.execute("SELECT published_at FROM awareness_items WHERE title='old'").fetchone()[0] is not None


def test_legacy_unscoped_rows_preserved_but_not_relabelled(fixture):
    with sqlite3.connect(na.AWARENESS_DB) as con:
        con.execute("CREATE TABLE awareness_items (hash_id TEXT PRIMARY KEY,tier TEXT,category TEXT,title TEXT,url TEXT,source TEXT,urgency INTEGER,read_flag INTEGER,notified_flag INTEGER,fetched_at INTEGER)")
        con.execute("INSERT INTO awareness_items VALUES ('old','local','news','Old city','url','source',1,0,0,9999999999)")
    assert na.list_awareness_items() == []
    with sqlite3.connect(na.AWARENESS_DB) as con:
        assert con.execute("SELECT title,region_key FROM awareness_items").fetchall() == [("Old city", None)]


def test_source_health_recovers_after_failures(fixture):
    """Success must reset the recorded failure state; no SQL binding mismatch."""
    url = "https://example.test/rss"
    na._record_source_health(url, False, "timeout")
    na._record_source_health(url, False, "rate limited")
    with sqlite3.connect(na.AWARENESS_DB) as con:
        assert con.execute("SELECT status,fail_count,last_error FROM source_health WHERE url=?",
                           (url,)).fetchone() == ("degraded", 2, "rate limited")
    na._record_source_health(url, True)
    with sqlite3.connect(na.AWARENESS_DB) as con:
        status, count, error, last_ok = con.execute(
            "SELECT status,fail_count,last_error,last_ok FROM source_health WHERE url=?", (url,)
        ).fetchone()
        assert (status, count, error) == ("ok", 0, "")
        assert last_ok > 0
