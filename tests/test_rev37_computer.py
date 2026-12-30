"""Drive real dispatch and state checks with fake OS and isolated file trees."""
import json
from pathlib import Path
from datetime import datetime
from unittest.mock import Mock

import pytest

from actions import computer_control as cc, computer_settings as cs, desktop as d, dev_agent as dev


@pytest.fixture
def computer(monkeypatch):
    gui=Mock()
    clip=Mock()
    clip.paste.return_value="fixture text"
    monkeypatch.setattr(cc,"pyautogui",gui)
    monkeypatch.setattr(cc,"pyperclip",clip)
    monkeypatch.setattr(cc,"_PYAUTOGUI",True)
    monkeypatch.setattr(cc,"_PYPERCLIP",True)
    monkeypatch.setattr(cc,"_get_os",lambda:"windows")
    monkeypatch.setattr(cc.time,"sleep",lambda _:None)
    return gui,clip


@pytest.mark.parametrize("params,method,args,kwargs",[
    ({"action":"click","x":5,"y":6},"click",(5,6),{"button":"left","clicks":1}),
    ({"action":"double_click","x":5,"y":6},"click",(5,6),{"button":"left","clicks":2}),
    ({"action":"right_click"},"click",(),{"button":"right","clicks":1}),
    ({"action":"move","x":10,"y":20},"moveTo",(10,20),{"duration":.3}),
    ({"action":"drag","x1":1,"y1":2,"x2":3,"y2":4},"dragTo",(3,4),{"duration":.5,"button":"left"}),
    ({"action":"hotkey","keys":"ctrl + s"},"hotkey",("ctrl","s"),{}),
    ({"action":"hotkey","keys":["ctrl","z"]},"hotkey",("ctrl","z"),{}),
    ({"action":"press","key":"escape"},"press",("escape",),{}),
    ({"action":"type","text":"test"},"typewrite",("test",),{"interval":.03}),
    ({"action":"clear_field"},"press",("delete",),{}),
])
def test_computer_dispatch(computer,params,method,args,kwargs):
    result=cc.computer_control(params)
    assert "failed" not in result
    getattr(computer[0],method).assert_called_with(*args,**kwargs)


@pytest.mark.parametrize("os_name,direction,amount,method,units",[
    ("win32","down",100,"scroll",-7200),("linux","up",0,"scroll",1),
    ("linux","left",5,"hscroll",-5),("win32","right",2,"hscroll",240)])
def test_scroll_units(computer,monkeypatch,os_name,direction,amount,method,units):
    monkeypatch.setattr(cc.sys,"platform",os_name)
    cc.computer_control({"action":"scroll","direction":direction,"amount":amount})
    getattr(computer[0],method).assert_called_once_with(units)


def test_clipboard_and_field(computer,monkeypatch):
    gui,clip=computer
    long="An isolated fixture longer than twenty characters"
    assert "clipboard" in cc.computer_control({"action":"smart_type","text":long})
    clip.copy.assert_called_with(long)
    gui.hotkey.assert_called_with("ctrl","v")
    assert cc.computer_control({"action":"copy"})=="fixture text"
    monkeypatch.setattr(cc,"_get_os",lambda:"mac")
    cc.computer_control({"action":"paste","text":"hi"})
    gui.hotkey.assert_called_with("command","v")
    monkeypatch.setattr(cc,"_PYPERCLIP",False)
    assert "unavailable" in cc.computer_control({"action":"copy"})
    assert "not available" in cc.computer_control({"action":"paste","text":"hi"})
    cc.computer_control({"action":"smart_type","text":"hi","clear_first":False})
    gui.typewrite.assert_called_with("hi",interval=.04)


def test_screenshot_paths(computer,tmp_path,monkeypatch):
    home=tmp_path/"home"
    home.mkdir()
    monkeypatch.setattr(cc.Path,"home",lambda:home)
    monkeypatch.setattr(cc,"_SAFE_SCREENSHOT_ROOTS",(home,))
    good=home/"nested"/"shot.png"
    cc.computer_control({"action":"screenshot","path":str(good)})
    computer[0].screenshot.return_value.save.assert_called_with(str(good))
    assert cc._safe_screenshot_path(str(tmp_path/"outside.png"))==home/"Desktop"/"jarvis_screenshot.png"


def test_failures_and_element_lookup(computer,monkeypatch):
    monkeypatch.setattr(cc,"_screen_find",lambda _: (2,3))
    assert cc.computer_control({"action":"screen_find"})=="2,3"
    assert "Clicked" in cc.computer_control({"action":"screen_click","description":"save"})
    computer[0].click.assert_called_with(2,3,button="left",clicks=1)
    monkeypatch.setattr(cc,"_screen_find",lambda _:None)
    assert cc.computer_control({"action":"screen_find"})=="NOT_FOUND"
    assert "not found" in cc.computer_control({"action":"screen_click"})
    assert "Unknown action" in cc.computer_control({"action":"unknown"})
    assert "No action" in cc.computer_control({})
    monkeypatch.setattr(cc,"_PYAUTOGUI",False)
    assert "not installed" in cc.computer_control({"action":"click"})


@pytest.mark.parametrize("kind,pattern",[
    ("first_name",r"[A-Z][a-z]+"),("last_name",r"[A-Z][a-z]+"),("name",r"\w+ \w+"),
    ("email",r"\w+\.\w+@[^@]+"),("username",r"\w+\d+"),("password",r".{12}"),
    ("phone",r"\+1\d{10}"),("birthday",r"\d{2}/\d{2}/\d{4}"),
    ("address",r"\d+ .+"),("zip_code",r"\d{5}"),("city",r"[A-Z].+"),("other",r"random_other_\d+")])
def test_synthetic_form_values(kind,pattern):
    import re
    assert re.fullmatch(pattern,cc.computer_control({"action":"random_data","type":kind}))


def test_profile_data(computer,tmp_path,monkeypatch):
    path=tmp_path/"profile.json"
    path.write_text(json.dumps({"identity":{"name":{"value":"Fixture Person"}}}))
    monkeypatch.setattr(cc,"_MEMORY_PATH",path)
    assert cc.computer_control({"action":"user_data","field":"name"})=="Fixture Person"
    assert "@" in cc.computer_control({"action":"user_data","field":"email"})
    path.write_text("bad json")
    assert cc._user_profile()=={}


@pytest.fixture
def settings(monkeypatch):
    gui=Mock()
    monkeypatch.setattr(cs,"_PYAUTOGUI",True)
    monkeypatch.setattr(cs,"pyautogui",gui)
    monkeypatch.setattr(cs,"_OS","Linux")
    monkeypatch.setattr(cs,"push_undo",Mock())
    monkeypatch.setattr(cs.time,"sleep",lambda _:None)
    return gui


@pytest.mark.parametrize("value,result",[(None,None),(True,None),(40,40),(45.5,46),("40%",40),("%30",30),("72,5%",72),("nothing",None)])
def test_setting_number(value,result):
    assert cs._number(value)==result


@pytest.mark.parametrize("kind",["volume","brightness"])
@pytest.mark.parametrize("readback,status",[(60,"done"),(None,"unverified"),(10,"unverified")])
def test_setting_readback(settings,monkeypatch,kind,readback,status):
    read=Mock(side_effect=[20,readback]); write=Mock()
    monkeypatch.setattr(cs,kind+"_get",read)
    monkeypatch.setattr(cs,kind+"_set",write)
    result=cs.computer_settings({"action":kind+"_set","value":60})
    assert result.startswith("status="+status+" ")
    write.assert_called_once_with(60)
    cs.push_undo.assert_called_once()
    cs.push_undo.call_args.args[1]()
    write.assert_called_with(20)


@pytest.mark.parametrize("kind",["volume","brightness"])
def test_missing_level_does_not_change_settings(settings,monkeypatch,kind):
    write=Mock()
    monkeypatch.setattr(cs,kind+"_set",write)
    assert cs.computer_settings({"action":kind+"_set"}).startswith("status=ask")
    write.assert_not_called()


def test_windows_volume_read_write(settings,monkeypatch):
    monkeypatch.setattr(cs,"_OS","Windows")
    endpoint=Mock()
    endpoint.GetMasterVolumeLevelScalar.return_value=.42
    endpoint.GetMute.return_value=True
    monkeypatch.setattr(cs,"_win_endpoint_volume",lambda:endpoint)
    assert cs.volume_get()==42
    cs.volume_set(300)
    endpoint.SetMasterVolumeLevelScalar.assert_called_with(1.0,None)
    endpoint.SetMute.assert_called_with(0,None)
    cs.mute_set(True)
    endpoint.SetMute.assert_called_with(1,None)
    assert cs.mute_get() is True
    cs.volume_toggle_mute()
    endpoint.SetMute.assert_called_with(0,None)


def test_linux_volume_and_brightness(settings,monkeypatch):
    run=Mock()
    monkeypatch.setattr(cs.subprocess,"run",run)
    monkeypatch.setattr(cs.shutil,"which",lambda _:True)
    run.return_value.stdout="Volume: 65536 /  42% / 0 dB"
    assert cs.volume_get()==42
    cs.volume_set(-3)
    assert run.call_args.args[0][-1]=="0%"
    run.return_value.stdout="Mute: yes"
    assert cs.mute_get() is True
    cs.mute_set(False)
    assert run.call_args.args[0][-1]=="0"
    run.side_effect=[Mock(stdout="20"),Mock(stdout="80")]
    assert cs.brightness_get()==25
    run.side_effect=None
    cs.brightness_set(120)
    assert run.call_args.args[0]==["brightnessctl","set","100%"]


def link(path,target):
    try:
        path.symlink_to(target, target_is_directory=target.is_dir())
    except OSError as exc:
        pytest.skip(f"symlinks unavailable: {exc}")


@pytest.fixture
def desk(tmp_path,monkeypatch):
    root=tmp_path/"Desktop"
    root.mkdir()
    monkeypatch.setattr(d,"_get_desktop",lambda:root)
    monkeypatch.setattr(d,"_OS","Linux")
    return root


def test_desktop_organizer_and_archive(desk):
    (desk/"report.pdf").write_text("fixture")
    (desk/"song.mp3").write_bytes(b"123")
    (desk/".secret").write_text("private fixture")
    assert "2 files moved" in d.desktop_control({"action":"organize"})
    assert not (desk/"report.pdf").exists()
    assert len(list(desk.glob("*/*.pdf")))==1
    assert len(list(desk.glob("*/*.mp3")))==1
    (desk/"report.pdf").write_text("same name")
    assert "1 file(s) skipped" in d.desktop_control({"action":"organize"})
    assert "1 files archived" in d.desktop_control({"action":"clean"})
    assert (desk/".secret").exists()
    assert "Desktop stats" in d.desktop_control({"action":"stats"})
    assert "Desktop (" in d.desktop_control({"action":"list"})


def test_organizer_does_not_follow_directory_link(desk,tmp_path):
    outside=tmp_path/"outside";outside.mkdir()
    category=next(k for k,v in d.FILE_TYPE_MAP.items() if ".pdf" in v)
    link(desk/category,outside)
    (desk/"report.pdf").write_text("fixture")
    assert "skipped" in d.organize_desktop()
    assert (desk/"report.pdf").exists()
    assert list(outside.iterdir())==[]


def test_archive_does_not_follow_directory_link(desk,tmp_path):
    outside=tmp_path/"outside";outside.mkdir()
    link(desk/f"Desktop Archive {datetime.now():%Y-%m-%d}",outside)
    (desk/"report.pdf").write_text("fixture")
    assert d.clean_desktop().startswith("status=failed")
    assert (desk/"report.pdf").exists()
    assert list(outside.iterdir())==[]


def test_dev_scan_and_path_validation(tmp_path):
    project=tmp_path/"project";project.mkdir()
    outside=tmp_path/"secret.txt";outside.write_text("synthetic private contents")
    (project/"main.py").write_text("def main():\n    pass")
    (project/".env").write_text("TOKEN=FAKE_PRIVATE")
    (project/".gitignore").write_text("ignored.txt\n")
    (project/"ignored.txt").write_text("ignored secret")
    link(project/"alias.txt",outside)
    tree,texts,_=dev._scan(project)
    assert texts["main.py"].startswith("def main")
    assert "alias.txt" not in texts and ".env" not in texts and "ignored.txt" not in texts
    assert any("PROTECTED" in x for x in tree)
    for path in ("../secret.txt","/absolute.txt","C:/absolute.txt","alias.txt",".git/x","~/x"):
        assert dev._safe_rel(project,path) is None
    assert dev._safe_rel(project,"src/file.py")=="src/file.py"


@pytest.mark.parametrize("old,new,expected",[
    ("old","","incomplete"),("x"*2500,"short","incomplete"),
    ('{"a":1,"b":2}','{"a":1}',"drops existing settings"),
    ('{"a":1}','{"a":1,"b":2}',"")])
def test_reject_incomplete_model_edits(old,new,expected):
    result=dev._rejected("settings.json",old,new)
    assert expected in result if expected else result==""


@pytest.mark.parametrize("filename,body,fragment",[
    ("a.py","def f(:","SyntaxError"),("a.json","{bad","invalid JSON"),("a.py","x=1",""),("a.json",'{"x":1}',"")])
def test_dev_static_syntax(filename,body,fragment):
    result=dev._syntax_error(filename,body)
    assert fragment in result if fragment else result==""
