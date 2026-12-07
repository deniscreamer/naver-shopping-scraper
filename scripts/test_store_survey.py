import json
from unittest.mock import Mock

import pytest
import requests

from naver_api_client import ApiError, NaverApiClient
from store_survey import SurveySession, run


class Clock:
    t = 0

    def time(self):
        return self.t

    def sleep(self, n):
        assert 0 < n <= 30
        self.t += n


def plan(*links):
    return {"sheet": "https://docs.google.com/spreadsheets/d/test/edit", "entries": [
        {"n": i, "name": f"store {i}", "entry_url": u} for i, u in enumerate(links, 1)]}


def page(url):
    return {"url": url, "store": {"link": url}, "categories": [], "products": [{"id": "123"}],
            "read_at": "2026-12-05T00:00:00Z", "html": "<html>store evidence</html>"}


def api():
    value = Mock()
    value.health.return_value = {"extension": "connected"}
    value.store_page.side_effect = page
    return value


def test_sequential_homepages_keep_full_artifacts_and_cooldown_on_resume(tmp_path):
    clock, client = Clock(), api()
    p = plan("https://brand.naver.com/first/category/abc?cp=1", "https://smartstore.naver.com/second")
    called_at = []

    def read(url):
        called_at.append(clock.t)
        return page(url)

    client.store_page.side_effect = read
    state = run(p, tmp_path, client, clock=clock.time, sleep=clock.sleep, check_idle=lambda: None)
    assert called_at == [0, 150]
    assert [c.args[0] for c in client.store_page.call_args_list] == [
        "https://brand.naver.com/first", "https://smartstore.naver.com/second"]
    assert state["next_allowed_at"] == 300 and state["status"] == "naver_done"
    first = tmp_path / "stores" / "01-first"
    assert json.loads((first / "page.json").read_text()) == page("https://brand.naver.com/first")
    assert (first / "store.html").read_text() == "<html>store evidence</html>"
    assert json.loads((first / "products.json").read_text()) == [{"id": "123"}]
    assert len((tmp_path / "events.jsonl").read_text().splitlines()) == 2
    run(p, tmp_path, client, clock=clock.time, sleep=clock.sleep, check_idle=lambda: None)
    assert client.store_page.call_count == 2


def test_existing_artifacts_and_external_sites_make_no_api_visit(tmp_path):
    client, clock = api(), Clock()
    existing = tmp_path / "prior.json"
    existing.write_text(json.dumps(page("https://smartstore.naver.com/known")))
    p = plan("https://smartstore.naver.com/known", "https://external.test/catalog")
    p["entries"][0]["existing"] = str(existing)
    state = run(p, tmp_path / "run", client, clock=clock.time, sleep=clock.sleep, check_idle=lambda: None)
    assert [r["status"] for r in state["results"]] == ["existing", "external_pending"]
    client.store_page.assert_not_called()


def test_wall_persists_stop_and_does_not_visit_next_store(tmp_path):
    client, clock = api(), Clock()
    client.store_page.side_effect = ApiError(503, "wall: access restricted")
    state = run(plan("https://smartstore.naver.com/first", "https://smartstore.naver.com/second"),
                tmp_path, client, clock=clock.time, sleep=clock.sleep, check_idle=lambda: None)
    assert state["status"] == "stopped" and len(state["results"]) == 1
    assert state["next_allowed_at"] == 150
    assert json.loads((tmp_path / "state.json").read_text())["status"] == "stopped"
    assert client.store_page.call_count == 1


def test_unreachable_homepage_does_not_trigger_category_or_product_crawl(tmp_path):
    client, clock = api(), Clock()
    client.store_page.side_effect = ApiError(404, "requested page has no matching link")
    state = run(plan("https://smartstore.naver.com/first/category/abc?cp=1"), tmp_path, client,
                clock=clock.time, sleep=clock.sleep, check_idle=lambda: None)
    assert state["results"][0]["status"] == "page_unavailable"
    client.store_page.assert_called_once_with("https://smartstore.naver.com/first")


def test_survey_502_is_not_retried_by_api_client(monkeypatch):
    response = requests.Response()
    response.status_code = 502
    response._content = b'{"error":"blocked"}'
    request = Mock(return_value=response)
    monkeypatch.setattr(requests.Session, "request", request)
    client = NaverApiClient(session=SurveySession(), sleep=Mock(side_effect=AssertionError("retry")))
    with pytest.raises(ApiError, match="blocked"):
        client.store_page("https://smartstore.naver.com/first")
    assert request.call_count == 1
