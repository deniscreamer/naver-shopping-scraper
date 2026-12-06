"""config.HOST: the API listens on 127.0.0.1 unless API_HOST says otherwise (2026-11-15: the routes have no auth and
drive a Chrome; every client is on this machine), and run.main binds that address."""
import config
import pytest


def test_the_listen_host_is_this_machine_by_default():
    assert config.listen_host({}) == "127.0.0.1"
    assert config.listen_host({"API_HOST": ""}) == "127.0.0.1"
    assert config.listen_host({"API_HOST": "  "}) == "127.0.0.1"


def test_host_restores_the_old_bind_on_every_interface():
    assert config.listen_host({"API_HOST": "0.0.0.0"}) == "0.0.0.0"
    assert config.listen_host({"API_HOST": " 192.168.0.10 "}) == "192.168.0.10"


def test_run_binds_config_host_and_port(monkeypatch):
    import listing_jobs
    import run
    bound = {}

    class FakeServer:
        def __init__(self, address, app, **kw):
            bound["address"] = address

        def start(self):
            raise KeyboardInterrupt

        def stop(self):
            bound["stopped"] = True

    monkeypatch.setattr(run.wsgi, "Server", FakeServer)
    monkeypatch.setattr(listing_jobs, "start_bridge", lambda: None)
    monkeypatch.setattr(listing_jobs, "stop_bridge", lambda: None)
    monkeypatch.setattr(config, "HOST", "127.0.0.1")
    monkeypatch.setattr(config, "PORT", 8123)
    run.main()
    assert bound == {"address": ("127.0.0.1", 8123), "stopped": True}


def test_store_sheet_defaults_preserve_existing_list():
    assert config.store_sheet_url({}).endswith("1V2XD-SPDEQg9y7cacwL2nFRPF7wFDtn5V0yaOOsSM58/htmlview?gid=0")
    assert config.store_sheet_url({"NAVER_STORE_SHEET_URL": " "}) == config.store_sheet_url({})


@pytest.mark.parametrize("tail,gid", [("/edit?gid=7", "7"), ("/edit?gid=1#gid=42", "42"),
    ("/htmlview?gid=9", "9"), ("", "0"), ("/edit?usp=sharing", "0")])
def test_store_sheet_normalizes_edit_links_and_selected_tab(tail, gid):
    url = config.store_sheet_url({"NAVER_STORE_SHEET_URL": "https://docs.google.com/spreadsheets/d/another-sheet" + tail})
    assert url == "https://docs.google.com/spreadsheets/d/another-sheet/htmlview?gid=" + gid


@pytest.mark.parametrize("value", ["https://example.com/spreadsheets/d/id/edit", "http://docs.google.com/spreadsheets/d/id/edit",
    "https://docs.google.com@evil.example/spreadsheets/d/id/edit", "https://docs.google.com/document/d/id/edit",
    "https://docs.google.com/spreadsheets/d/id/edit?gid=-1", "https://docs.google.com/spreadsheets/d/id/edit#gid=oops",
    "https://[broken"])
def test_store_sheet_rejects_bad_source_or_tab(value):
    with pytest.raises(ValueError):
        config.store_sheet_url({"NAVER_STORE_SHEET_URL": value})


def test_category_sheet_defaults_to_the_taxonomy_tab_and_takes_its_own_setting():
    assert config.category_sheet_url({}).endswith("1V2XD-SPDEQg9y7cacwL2nFRPF7wFDtn5V0yaOOsSM58/htmlview?gid=618180734")
    assert config.category_sheet_url({"NAVER_CATEGORY_SHEET_URL": " "}) == config.category_sheet_url({})
    assert config.category_sheet_url({"NAVER_CATEGORY_SHEET_URL": "https://docs.google.com/spreadsheets/d/x/edit#gid=5",
                                      "NAVER_STORE_SHEET_URL": "https://docs.google.com/spreadsheets/d/y/edit"}) \
        == "https://docs.google.com/spreadsheets/d/x/htmlview?gid=5"
    with pytest.raises(ValueError, match="NAVER_CATEGORY_SHEET_URL"):
        config.category_sheet_url({"NAVER_CATEGORY_SHEET_URL": "https://example.com/spreadsheets/d/id/edit"})
