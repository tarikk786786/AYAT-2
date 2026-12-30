"""Game adapter regressions use synthetic manifests and no real launchers."""
from types import SimpleNamespace as NS
from unittest.mock import Mock

import pytest
from actions import game_updater as g
from core import confirm, security_hub


def manifest(path,appid,name,state=4):
    (path/f"appmanifest_{appid}.acf").write_text(
        f'"appid" "{appid}"\n"name" "{name}"\n"StateFlags" "{state}"\n"SizeOnDisk" "123"')


@pytest.fixture
def steam(tmp_path,monkeypatch):
    root=tmp_path/"steam"
    apps=root/"steamapps"
    apps.mkdir(parents=True)
    manifest(apps,100,"Fixture One",4)
    manifest(apps,200,"Fixture Two",6)
    manifest(apps,300,"Fixture Three",1026)
    monkeypatch.setattr(g,"_find_steam_path",lambda:root)
    monkeypatch.setattr(g,"_ensure_steam_running",lambda _:True)
    monkeypatch.setattr(g,"is_windows",lambda:False)
    monkeypatch.setattr(g,"is_mac",lambda:False)
    monkeypatch.setattr(g,"is_linux",lambda:True)
    monkeypatch.setattr(g.time,"sleep",lambda _:None)
    monkeypatch.setattr(g,"_launch_steam_url",Mock())
    return root


def test_real_manifest_parsing_and_library_dedup(steam,tmp_path):
    extra=tmp_path/"external"/"steamapps";extra.mkdir(parents=True)
    manifest(extra,400,"Fixture Four",4)
    (extra/"appmanifest_bad.acf").write_text("not manifest")
    (steam/"steamapps"/"libraryfolders.vdf").write_text(f'"path" "{extra.parent}"\n"path" "{extra.parent}"')
    games=g._get_steam_games(steam)
    assert {x["id"] for x in games}=={"100","200","300","400"}
    assert all(x["size"]==123 for x in games)


def test_update_never_installs_absent_game(steam):
    result=g.game_updater({"action":"update","platform":"steam","game_name":"Missing"})
    assert "not found" in result
    g._launch_steam_url.assert_not_called()


def test_appid_only_install_and_invalid_appid(steam):
    result=g.game_updater({"action":"install","platform":"steam","app_id":"900"})
    assert "Install started" in result
    g._launch_steam_url.assert_called_once_with(g._steam_exe(steam),"steam://install/900")
    result=g.game_updater({"action":"install","platform":"steam","app_id":"not/an/id"})
    assert "Invalid" in result
    assert g._launch_steam_url.call_count==1


def test_update_fixture_states_and_status(steam):
    output=g.game_updater({"action":"update","platform":"steam"})
    assert "Fixture Two" in output and "Fixture Three" in output and "up to date" in output
    g._launch_steam_url.assert_called_once_with(g._steam_exe(steam),"steam://update/200")
    assert "Fixture Three" in g.game_updater({"action":"download_status","platform":"steam"})
    assert "Fixture One" in g.game_updater({"action":"list","platform":"steam"})
    assert "No games" not in output


@pytest.mark.parametrize("name,fragment",[("Fixture One","up to date"),("Fixture Two","pending update"),("Fixture Three","currently downloading")])
def test_already_installed_states(steam,name,fragment):
    assert fragment in g._install_steam_game(steam,game_name=name)


def test_game_search_uses_installed_and_known(steam):
    assert g._search_steam_appid("Fixture One")==("100","Fixture One")
    assert g._search_steam_appid("cs2")[0]=="730"
    assert g._search_steam_appid("")==(None,None)


def test_game_shutdown_request_is_human_gated(steam,monkeypatch):
    request=Mock(return_value="[CONFIRMATION_PENDING]")
    monkeypatch.setattr(confirm,"request",request)
    result=g.game_updater({"action":"update","platform":"steam","shutdown_when_done":True})
    assert result=="[CONFIRMATION_PENDING]"
    g._launch_steam_url.assert_not_called()
    assert callable(request.call_args.kwargs["run"])


def test_failed_update_never_arms_shutdown(steam,monkeypatch):
    thread=Mock()
    monkeypatch.setattr(g.threading,"Thread",thread)
    g._game_updater({"action":"update","platform":"steam","game_name":"missing","shutdown_when_done":True},shutdown_approved=True)
    thread.assert_not_called()


@pytest.mark.parametrize("final_state,should_shutdown",[(4,True),(6,False),(516,False),(None,False)])
def test_shutdown_requires_verified_completion(steam,monkeypatch,final_state,should_shutdown):
    now=[0.]
    monkeypatch.setattr(g.time,"time",lambda:now[0])
    monkeypatch.setattr(g.time,"sleep",lambda secs:now.__setitem__(0,now[0]+secs))
    monkeypatch.setattr(security_hub,"tool_execution_blocked",lambda:False)
    active=[{"id":"1","name":"Fixture","state":1026}]
    final=[] if final_state is None else [{"id":"1","name":"Fixture","state":final_state}]
    call_count=[0]
    def games(_):
        call_count[0]+=1
        return active if call_count[0]==1 else final
    monkeypatch.setattr(g,"_get_steam_games",games)
    shutdown=Mock()
    monkeypatch.setattr(g,"_system_shutdown",shutdown)
    g._watch_and_shutdown(steam,check_interval=1,timeout_hours=.003,app_id="1")
    assert shutdown.called is should_shutdown


def test_invalid_schedule_never_runs_os_command(steam,monkeypatch):
    run=Mock()
    monkeypatch.setattr(g.subprocess,"run",run)
    assert "Invalid schedule" in g.game_updater({"action":"schedule","hour":24})
    assert "Invalid update schedule" in g.game_updater({"action":"schedule","hour":"bad"})
    run.assert_not_called()


def test_appid_update_is_exact(steam):
    output=g.game_updater({"action":"update","platform":"steam","app_id":"200"})
    assert "Fixture Two" in output
    g._launch_steam_url.assert_called_once_with(g._steam_exe(steam),"steam://update/200")


def test_epic_auto_shutdown_not_offered(steam,monkeypatch):
    request=Mock()
    monkeypatch.setattr(confirm,"request",request)
    assert "Steam-only" in g.game_updater({"action":"update","platform":"both","shutdown_when_done":True})
    request.assert_not_called()


def test_windows_schedule_never_requests_system_privilege(steam,monkeypatch):
    run=Mock(return_value=NS(returncode=0,stderr=""))
    monkeypatch.setattr(g.subprocess,"run",run)
    assert "scheduled" in g._schedule_windows(3,15)
    cmd=run.call_args.args[0]
    assert "SYSTEM" not in cmd and "HIGHEST" not in cmd and "/Delete" not in cmd
    assert "03:15" in cmd
    run.assert_called_once()


def test_epic_install_not_disguised_as_update(steam,monkeypatch):
    monkeypatch.setattr(g,"_update_epic_games",Mock(side_effect=AssertionError("unexpected launch")))
    assert "cannot be verified" in g.game_updater({"action":"install","platform":"epic","game_name":"fixture"})
