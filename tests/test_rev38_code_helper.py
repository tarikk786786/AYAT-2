"""Code helper exercises genuine toy subprocesses with bounded execution."""
import sys
from pathlib import Path
from types import SimpleNamespace as NS
from unittest.mock import Mock

import pytest
from actions import code_helper as c


@pytest.fixture
def code(tmp_path,monkeypatch):
    monkeypatch.setattr(c,"DESKTOP",tmp_path)
    model=Mock()
    monkeypatch.setattr(c,"_get_gemini",lambda:model)
    return model


def test_actual_child_exit_and_timeout(tmp_path):
    p=tmp_path/"fixture.py"
    p.write_text("import sys; sys.exit(7)")
    result=c._run_file(p,[],5)
    assert result.startswith("Execution failed (exit code 7)")
    assert c._has_error(result)
    p.write_text("print('0 errors; failed checks: 0')")
    result=c._run_file(p,[],5)
    assert "0 errors" in result and not c._has_error(result)
    p.write_text("import time; time.sleep(10)")
    result=c._run_file(p,[],.1)
    assert "Timed out" in result and c._has_error(result)
    assert c._has_error(c._run_file(tmp_path/"not-supported.xxx",[],1))


def test_build_retries_then_succeeds(code,tmp_path):
    code.generate_content.side_effect=[NS(text="import sys; sys.exit(1)"), NS(text="print('fixed')")]
    result=c.code_helper({"action":"build","description":"test fixture","output_path":"sample.py"})
    assert "working after 2 attempts" in result and "fixed" in result
    assert (tmp_path/"sample.py").read_text()=="print('fixed')"


def test_build_exhaustion_does_not_save_untested_repair(code,tmp_path):
    code.generate_content.side_effect=[NS(text=f"import sys; sys.exit({i})") for i in [1,2,3,4]]
    result=c.code_helper({"action":"build","description":"test fixture","output_path":"sample.py"})
    assert "unable to build" in result
    assert (tmp_path/"sample.py").read_text()=="import sys; sys.exit(3)"
    assert code.generate_content.call_count==3


def test_save_failure_is_not_success(code,tmp_path):
    code.generate_content.return_value=NS(text="print('fixture')")
    folder=tmp_path/"directory.py"
    folder.mkdir()
    result=c.code_helper({"action":"write","description":"fixture","output_path":str(folder)})
    assert "Could not generate code" in result and "Could not save" in result


@pytest.mark.parametrize("action",["write","edit","optimize"])
def test_empty_model_reply_does_not_destroy_file(code,tmp_path,action):
    p=tmp_path/"file.py";p.write_text("print('old')")
    code.generate_content.return_value=NS(text="  ")
    result=c.code_helper({"action":action,"description":"fixture","file_path":str(p),"output_path":str(p)})
    assert "no code" in result
    assert p.read_text()=="print('old')"


def test_write_edit_explain_and_optimize(code,tmp_path):
    p=tmp_path/"sample.py"
    code.generate_content.return_value=NS(text="\x60\x60\x60python\nprint('one')\n\x60\x60\x60")
    assert "Code written" in c.code_helper({"action":"write","description":"fixture","output_path":str(p)})
    assert p.read_text()=="print('one')"
    code.generate_content.return_value=NS(text="print('two')")
    assert "File edited" in c.code_helper({"action":"edit","description":"fixture change","file_path":str(p)})
    assert p.read_text()=="print('two')"
    code.generate_content.return_value=NS(text="Prints a short string.")
    assert c.code_helper({"action":"explain","file_path":str(p)})=="Prints a short string."
    code.generate_content.return_value=NS(text="print('three')")
    assert "Code optimized" in c.code_helper({"action":"optimize","file_path":str(p)})
    assert p.read_text()=="print('three')"


def test_auto_intent_structural_fallback(code,tmp_path):
    p=tmp_path/"fixture.py";p.write_text("print('one')")
    code.generate_content.side_effect=RuntimeError("no model")
    assert c._detect_intent("fixture",str(p),"") in c._VALID_INTENTS
    assert c._detect_intent("fixture","","")=="write"


def test_screen_debug_cleans_temp_capture_on_provider_failure(code,tmp_path,monkeypatch):
    p=tmp_path/"fixture.png";p.write_bytes(b"synthetic image")
    monkeypatch.setattr(c,"_take_screenshot",lambda:p)
    monkeypatch.setattr(c.gemini,"call",lambda *a,**k:None)
    assert "couldn't reach" in c.code_helper({"action":"screen_debug"})
    assert not p.exists()


def test_relative_nested_script_runs_from_its_own_directory(tmp_path,monkeypatch):
    folder=tmp_path/"nested"
    folder.mkdir()
    (folder/"sample.py").write_text("import os; print(os.path.basename(os.getcwd()))")
    monkeypatch.chdir(tmp_path)
    assert c._run_file(Path("nested/sample.py"),[],5)=="Output:\nnested"


def test_debug_snippet_does_not_destroy_existing_source(code,tmp_path,monkeypatch):
    image=tmp_path/"fixture.png";image.write_bytes(b"synthetic image")
    source=tmp_path/"fixture.py";source.write_text("print('original')")
    monkeypatch.setattr(c,"_take_screenshot",lambda:image)
    monkeypatch.setattr(c.gemini,"call",lambda *a,**k:NS(text="Try this:\n\x60\x60\x60python\nprint('snippet')\n\x60\x60\x60"))
    result=c.code_helper({"action":"screen_debug","file_path":str(source)})
    assert "Source file was not modified" in result and source.read_text()=="print('original')"
    assert not image.exists()
