"""Behavioral file-action tests, isolated to disposable workspaces."""
from __future__ import annotations

import io
import json
import stat
import subprocess
import tarfile
import wave
import zipfile
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import Mock

import pytest


@pytest.fixture
def files(tmp_path, monkeypatch):
    from actions import file_controller as fc
    from core import undo
    root = tmp_path / "home"
    root.mkdir()
    monkeypatch.setattr(fc, "_SAFE_ROOTS", [root])
    monkeypatch.setattr(Path, "home", classmethod(lambda cls: root))
    undo.clear()
    yield fc, root, undo
    undo.clear()


def test_file_create_read_write_move_copy_undo(files):
    fc, root, undo = files
    assert "created" in fc.file_controller({"action": "create_folder", "path": str(root), "name": "notes"})
    notes = root / "notes"
    assert notes.is_dir()
    assert "created" in fc.create_file(str(notes), "a.txt", "original")
    first = notes / "a.txt"
    assert fc.read_file(str(first)) == "original"
    assert "Truncated" in fc.read_file(str(first), max_chars=4)
    assert "Appended" in fc.write_file(str(first), content=" plus", append=True)
    assert first.read_text() == "original plus"
    assert undo.can_undo()
    assert undo.peek().startswith("wrote")
    assert "Undone" in undo.undo_last()
    assert first.read_text() == "original"
    dest = root / "copies"
    dest.mkdir()
    assert "Copied" in fc.copy_file(str(first), destination=str(dest))
    assert (dest / first.name).read_text() == "original"
    assert "Destination already exists" in fc.copy_file(str(first), destination=str(dest))
    assert "Undone" in undo.undo_last()
    assert not (dest / first.name).exists() and first.exists()
    assert "Moved" in fc.move_file(str(first), destination=str(dest))
    assert not first.exists() and (dest / "a.txt").exists()
    assert "Undone" in undo.undo_last()
    assert first.exists()
    assert "Renamed" in fc.rename_file(str(first), new_name="b.txt")
    assert (notes / "b.txt").exists()
    assert "Undone" in undo.undo_last() and first.exists()
    assert "Name: a.txt" in fc.get_file_info(str(first))
    assert "a.txt" in fc.list_files(str(notes))
    assert "a.txt" in fc.find_files(extension=".txt", path=str(root))
    assert "a.txt" in fc.get_largest_files(str(root))
    assert "Total" in fc.get_disk_usage(str(root))
    assert "Unknown action" in fc.file_controller({"action": "nonsense"})
    assert undo.history()


def test_files_conflicts_and_no_escaped_rename(files, tmp_path):
    fc, root, undo = files
    source = root / "source.txt"
    source.write_text("source")
    existing = root / "existing.txt"
    existing.write_text("untouched")
    outside = tmp_path / "outside.txt"
    outside.write_text("outside")
    for name in ("../outside.txt", str(outside), r"..\outside.txt", "file:stream", ".", ".."):
        assert "Invalid new name" in fc.rename_file(str(source), new_name=name)
    assert source.read_text() == "source" and outside.read_text() == "outside"
    assert "already exists" in fc.move_file(str(source), destination=str(existing))
    assert "already exists" in fc.copy_file(str(source), destination=str(existing))
    assert "already exists" in fc.rename_file(str(source), new_name=existing.name)
    assert existing.read_text() == "untouched"
    for op in (fc.read_file, fc.write_file, fc.create_file, fc.delete_file, fc.get_file_info, fc.get_disk_usage):
        assert "Access denied" in op(str(outside))
    assert "Path not found" in fc.list_files(str(root / "missing"))
    assert "Not a directory" in fc.list_files(str(source))
    assert "not found" in fc.read_file(str(root / "missing")).lower()
    assert "Not a file" in fc.read_file(str(root))
    assert "No destination" in fc.copy_file(str(source))
    assert "No destination" in fc.move_file(str(source))
    assert "No new name" in fc.rename_file(str(source))
    assert "No" in fc.find_files(name="absent", path=str(root))
    assert outside.read_text() == "outside"
    # The inverse move must not clobber a new file created in the meantime.
    target = root / "moved.txt"
    assert "Moved" in fc.move_file(str(source), destination=str(target))
    source.write_text("new owner data")
    result = undo.undo_last()
    assert "Cannot safely restore" in result
    assert source.read_text() == "new owner data" and target.read_text() == "source"


def test_hidden_and_symlink_boundary(files, tmp_path):
    fc, root, _ = files
    hidden = root / ".secret"
    hidden.write_text("hidden")
    assert ".secret" not in fc.list_files(str(root))
    assert ".secret" in fc.list_files(str(root), show_hidden=True)
    outside = tmp_path / "outside-target.txt"
    outside.write_text("outside sentinel")
    link = root / "escape.txt"
    try:
        link.symlink_to(outside)
    except (OSError, NotImplementedError):
        pytest.skip("Symlink creation unavailable on this host")
    assert "Access denied" in fc.read_file(str(link))
    assert "escape.txt" not in fc.find_files(path=str(root))
    assert "escape.txt" not in fc.get_largest_files(path=str(root))
    assert "escape.txt" not in fc.list_files(str(root))
    assert outside.read_text() == "outside sentinel"


def test_desktop_organize_and_safe_undo(files, monkeypatch):
    fc, root, undo = files
    desktop = root / "Desktop"
    desktop.mkdir()
    monkeypatch.setattr(fc, "_get_desktop", lambda: desktop)
    (desktop / "a.jpg").write_text("image fixture")
    (desktop / "notes.txt").write_text("notes")
    (desktop / "thing.bin").write_text("binary")
    (desktop / ".hidden").write_text("private")
    docs = desktop / "Documents"
    docs.mkdir()
    (docs / "conflict.txt").write_text("already here")
    (desktop / "conflict.txt").write_text("leave me")
    result = fc.file_controller({"action": "organize_desktop"})
    assert "3 files moved" in result and "1 file(s) skipped" in result
    assert (desktop / "Images" / "a.jpg").exists()
    assert (docs / "notes.txt").exists()
    assert (desktop / ".hidden").exists() and (desktop / "conflict.txt").exists()
    assert "3 file(s) put back" in undo.undo_last()
    assert (desktop / "a.jpg").exists() and (desktop / "notes.txt").exists()
    assert (docs / "conflict.txt").read_text() == "already here"


def test_file_trash_never_falls_back_to_permanent_delete(files, monkeypatch):
    fc, root, _ = files
    item = root / "protect.txt"
    item.write_text("keep")
    monkeypatch.setattr(fc, "_SEND2TRASH", False)
    assert "Permanent deletion is disabled" in fc.delete_file(str(item))
    assert item.exists()
    assert "Protected directory" in fc.delete_file(str(root))
    assert "Not found" in fc.delete_file(str(root / "absent"))


def test_large_write_and_nonempty_folder_undo(files, monkeypatch):
    fc, root, undo = files
    p = root / "big.txt"
    p.write_text("previous")
    monkeypatch.setattr(fc, "_UNDO_CONTENT_LIMIT", 2)
    assert "cannot be undone" in fc.write_file(str(p), content="new")
    assert p.read_text() == "new"
    assert not undo.can_undo()
    assert "created" in fc.create_folder(str(root), "newdir")
    (root / "newdir" / "owner.txt").write_text("owner")
    assert "not empty" in undo.undo_last()
    assert (root / "newdir" / "owner.txt").exists()
    assert "nothing to undo" in undo.undo_last()


@pytest.fixture
def mock_model(monkeypatch):
    from actions import file_processor as fp
    model = Mock()
    model.generate_content.return_value = SimpleNamespace(text="fixture analysis")
    monkeypatch.setattr(fp, "_gemini_client", lambda *a, **kw: model)
    return fp, model


@pytest.mark.parametrize("name,expected", [
    ("x.jpg", "image"), ("x.mp4", "video"), ("x.wav", "audio"),
    ("x.py", "code"), ("x.tar.gz", "archive"), ("x.pdf", "pdf"), ("x.docx", "docx"),
    ("x.md", "text"), ("x.tsv", "csv"), ("x.xlsx", "excel"), ("x.json", "json"),
    ("x.xml", "xml"), ("x.pptx", "pptx"), ("x.bin", "unknown"),
])
def test_file_type_detection(name, expected):
    from actions.file_processor import _detect_type
    assert _detect_type(Path(name)) == expected


def test_text_json_and_unknown_dispatch(tmp_path, mock_model):
    fp, model = mock_model
    p = tmp_path / "note.txt"
    p.write_text("one two\nthree", encoding="utf-8")
    result = fp.file_processor({"file_path": str(p), "action": "word_count"})
    assert "3 words" in result
    assert "fixture analysis" in fp.file_processor({"file_path": str(p), "action": "summarize"})
    assert "one two" in str(model.generate_content.call_args)
    assert "Text extracted" in fp.file_processor({"file_path": str(p), "action": "extract_text"})
    assert (tmp_path / "note_extracted.txt").read_text() == "one two\nthree"
    p.write_text("")
    assert "empty" in fp.file_processor({"file_path": str(p), "action": "word_count"})
    j = tmp_path / "data.json"
    j.write_text('[{"n":1},{"n":2}]')
    assert "Valid JSON" in fp.file_processor({"file_path": str(j), "action": "validate"})
    assert "Formatted JSON" in fp.file_processor({"file_path": str(j), "action": "format"})
    assert json.loads((tmp_path / "data_formatted.json").read_text()) == [{"n": 1}, {"n": 2}]
    assert "fixture analysis" in fp.file_processor({"file_path": str(j), "action": "analyze"})
    j.write_text("{broken")
    assert "Invalid JSON" in fp.file_processor({"file_path": str(j), "action": "validate"})
    un = tmp_path / "unknown.zz"
    un.write_text("untrusted fixture")
    value = fp.file_processor({"file_path": str(un), "action": "explain"})
    assert "fixture analysis" in value and "UNTRUSTED" in value.upper()
    assert "No file path" in fp.file_processor({})
    assert "File not found" in fp.file_processor({"file_path": str(tmp_path / "absent")})
    assert "not a file" in fp.file_processor({"file_path": str(tmp_path)})
    with pytest.raises(ValueError):
        fp._output_path(p, "../unsafe")


def test_actual_csv_excel_and_json_conversion(tmp_path, mock_model):
    pd = pytest.importorskip("pandas")
    pytest.importorskip("openpyxl")
    fp, _ = mock_model
    csv = tmp_path / "data.csv"
    pd.DataFrame({"label": ["a", "a.b", "z"], "score": [3, 1, 2]}).to_csv(csv, index=False)
    api = lambda action, **kw: fp.file_processor({"file_path": str(csv), "action": action, **kw})
    assert "Rows: 3, Columns: 2" in api("info")
    assert "Statistics:" in api("stats")
    assert "fixture analysis" in api("analyze")
    assert "1 rows match" in api("filter", column="label", condition="contains", value=".")
    assert pd.read_csv(tmp_path / "data_filtered.csv").label.tolist() == ["a.b"]
    assert "2 rows match" in api("filter", column="score", condition="gt", value=1)
    assert "Column" in api("filter", column="missing")
    assert "Sorted" in api("sort", column="score", ascending=True)
    assert pd.read_csv(tmp_path / "data_sorted.csv").score.tolist() == [1, 2, 3]
    assert "Converted to XLSX" in api("to_excel")
    xlsx = tmp_path / "data_converted.xlsx"
    assert xlsx.is_file()
    result = fp.file_processor({"file_path": str(xlsx), "action": "sort", "column": "score"})
    assert "Sorted" in result
    assert pd.read_excel(tmp_path / "data_converted_sorted.xlsx").score.tolist() == [1, 2, 3]
    assert "Converted to JSON" in api("to_json")
    assert len(json.loads((tmp_path / "data_converted.json").read_text())) == 3
    assert "Unsupported data format" in api("convert", format="bogus")
    j = tmp_path / "records.json"
    j.write_text('[{"name":"one","value":1}]')
    assert "Converted to CSV" in fp.file_processor({"file_path": str(j), "action": "to_csv"})
    assert pd.read_csv(tmp_path / "records_converted.csv").name.tolist() == ["one"]
    tsv = tmp_path / "table.tsv"
    tsv.write_text("a\tb\n1\t2")
    assert "Columns: 2" in fp.file_processor({"file_path": str(tsv), "action": "info"})


def test_image_transforms_real_fixture(tmp_path, mock_model):
    Image = pytest.importorskip("PIL.Image")
    fp, _ = mock_model
    source = tmp_path / "fixture.png"
    Image.new("RGB", (40, 20), (20, 100, 160)).save(source)
    api = lambda action, **kw: fp.file_processor({"file_path": str(source), "action": action, **kw})
    assert "40x20" in api("info")
    assert "Please specify" in api("resize")
    assert "Resized" in api("resize", width=20)
    with Image.open(tmp_path / "fixture_resized_20x10.png") as img:
        assert img.size == (20, 10)
    assert "Converted" in api("convert", format="jpg")
    with Image.open(tmp_path / "fixture_converted.jpg") as img:
        assert img.format == "JPEG"
    assert "Compressed" in api("compress", quality=60)
    assert (tmp_path / "fixture_compressed_q60.jpg").stat().st_size > 0
    assert "fixture analysis" in api("ocr")
    assert "Resize failed" in api("resize", scale=-1)


def test_documents_and_presentations(tmp_path, mock_model):
    docx = pytest.importorskip("docx")
    pptx = pytest.importorskip("pptx")
    fp, _ = mock_model
    p = tmp_path / "fixture.docx"
    doc = docx.Document()
    doc.add_paragraph("test document content")
    doc.save(p)
    assert "3 words" in fp.file_processor({"file_path": str(p), "action": "word_count"})
    assert "fixture analysis" in fp.file_processor({"file_path": str(p), "action": "summarize"})
    presentation = pptx.Presentation()
    slide = presentation.slides.add_slide(presentation.slide_layouts[0])
    slide.shapes.title.text = "Fixture title"
    ppt_file = tmp_path / "fixture.pptx"
    presentation.save(ppt_file)
    assert "Text extracted" in fp.file_processor({"file_path": str(ppt_file), "action": "extract_text"})
    assert "Fixture title" in (tmp_path / "fixture_text.txt").read_text()
    assert "fixture analysis" in fp.file_processor({"file_path": str(ppt_file), "action": "analyze"})


def test_archive_regular_zip_and_tar_roundtrip(tmp_path, mock_model):
    fp, _ = mock_model
    z = tmp_path / "safe.zip"
    with zipfile.ZipFile(z, "w") as f:
        f.writestr("directory/note.txt", "payload")
    assert "1 files" in fp.file_processor({"file_path": str(z), "action": "list"})
    assert "Extracted" in fp.file_processor({"file_path": str(z), "action": "extract"})
    assert (tmp_path / "safe/directory/note.txt").read_text() == "payload"
    assert "Destination already exists" in fp.file_processor({"file_path": str(z), "action": "extract"})
    t = tmp_path / "valid.tar"
    content = b"tar contents"
    with tarfile.open(t, "w") as f:
        member = tarfile.TarInfo("nested/a.txt")
        member.size = len(content)
        f.addfile(member, io.BytesIO(content))
    assert "Extracted" in fp.file_processor({"file_path": str(t), "action": "extract"})
    assert (tmp_path / "valid/nested/a.txt").read_bytes() == content


@pytest.mark.parametrize("bad_name", ["../escaped.txt", "/absolute.txt", "a/../../escaped.txt",
                                         r"a\..\..\escaped.txt", "C:/escaped.txt", "NUL.txt"])
def test_archive_rejects_unsafe_paths_without_partial_output(tmp_path, mock_model, bad_name):
    fp, _ = mock_model
    p = tmp_path / "attack.zip"
    with zipfile.ZipFile(p, "w") as f:
        f.writestr("first.txt", "valid")
        f.writestr(bad_name, "escape")
    result = fp.file_processor({"file_path": str(p), "action": "extract"})
    assert "Extract failed" in result
    assert not (tmp_path / "attack").exists()
    assert not (tmp_path / "escaped.txt").exists()


def test_archive_rejects_links_and_excessive_size(tmp_path, mock_model, monkeypatch):
    fp, _ = mock_model
    p = tmp_path / "symlink.zip"
    z = zipfile.ZipInfo("link")
    z.create_system = 3
    z.external_attr = (stat.S_IFLNK | 0o777) << 16
    with zipfile.ZipFile(p, "w") as f:
        f.writestr(z, "../../secret")
    assert "special archive entries" in fp.file_processor({"file_path": str(p), "action": "extract"})
    t = tmp_path / "link.tar"
    with tarfile.open(t, "w") as f:
        info = tarfile.TarInfo("link")
        info.type = tarfile.SYMTYPE
        info.linkname = "../../secret"
        f.addfile(info)
    assert "special archive entries" in fp.file_processor({"file_path": str(t), "action": "extract"})
    p = tmp_path / "big.zip"
    with zipfile.ZipFile(p, "w") as f:
        f.writestr("large", "0123456789")
    monkeypatch.setattr(fp, "_ARCHIVE_LIMIT_BYTES", 5)
    assert "exceeds extraction limits" in fp.file_processor({"file_path": str(p), "action": "extract"})
    assert not (tmp_path / "big").exists()


def test_audio_transcript_and_code_run_failure(tmp_path, mock_model, monkeypatch):
    fp, model = mock_model
    audio = tmp_path / "sample.wav"
    with wave.open(str(audio), "wb") as f:
        f.setnchannels(1)
        f.setsampwidth(2)
        f.setframerate(16000)
        f.writeframes(b"\x00\x00" * 160)
    assert "Transcription saved" in fp.file_processor({"file_path": str(audio), "action": "transcribe"})
    assert (tmp_path / "sample_transcript.txt").read_text() == "fixture analysis"
    assert "audio/wav" in str(model.generate_content.call_args)
    py = tmp_path / "test.py"
    py.write_text("print('fixture')\n")
    assert "Code file" in fp.file_processor({"file_path": str(py), "action": "info"})
    mock = Mock(return_value=SimpleNamespace(returncode=2, stdout="", stderr="synthetic failure"))
    monkeypatch.setattr(fp.subprocess, "run", mock)
    assert "Execution failed (exit 2)" in fp.file_processor({"file_path": str(py), "action": "run"})
    mock.return_value = SimpleNamespace(returncode=0, stdout="fixture", stderr="")
    assert "Output:" in fp.file_processor({"file_path": str(py), "action": "run"})
    assert "fixture analysis" in fp.file_processor({"file_path": str(py), "action": "explain"})


def test_ffmpeg_failure_and_output_verification(tmp_path, mock_model, monkeypatch):
    fp, _ = mock_model
    p = tmp_path / "video.mp4"
    p.write_bytes(b"synthetic media fixture")
    def fail(argv, **kwargs):
        if "-version" in argv:
            return SimpleNamespace(returncode=0)
        assert kwargs["check"] is True
        raise subprocess.CalledProcessError(1, argv)
    monkeypatch.setattr(fp.subprocess, "run", fail)
    for action in ("extract_audio", "trim", "extract_frame", "compress", "convert", "transcribe"):
        result = fp.file_processor({"file_path": str(p), "action": action})
        assert "failed" in result.lower(), result
        assert "Saved:" not in result
    def no_output(argv, **kwargs):
        return SimpleNamespace(returncode=0)
    monkeypatch.setattr(fp.subprocess, "run", no_output)
    assert "no output" in fp.file_processor({"file_path": str(p), "action": "extract_audio"})
    def success(argv, **kwargs):
        if "-version" in argv:
            return SimpleNamespace(returncode=0)
        if argv[0] == "ffprobe":
            return SimpleNamespace(stdout=json.dumps({"format": {"duration": "5"},
                 "streams": [{"codec_type": "video", "width": 40, "height": 20, "r_frame_rate": "25/1"}]}))
        Path(argv[-2]).write_bytes(b"fixture output")
        return SimpleNamespace(returncode=0)
    monkeypatch.setattr(fp.subprocess, "run", success)
    assert "40x20" in fp.file_processor({"file_path": str(p), "action": "info"})
    for action in ("extract_audio", "trim", "extract_frame", "compress", "convert", "transcribe"):
        result = fp.file_processor({"file_path": str(p), "action": action})
        assert "failed" not in result.lower(), result
    assert (tmp_path / "video_transcript.txt").read_text() == "fixture analysis"


def test_xml_validation_format_dtd_and_output_collision(tmp_path, mock_model):
    fp, _ = mock_model
    xml = tmp_path / "config.xml"
    xml.write_text("<root><item>example</item></root>", encoding="utf-8")
    original = tmp_path / "config_formatted.xml"
    original.write_text("do not overwrite")
    assert "Valid XML" in fp.file_processor({"file_path":str(xml),"action":"validate"})
    result = fp.file_processor({"file_path":str(xml),"action":"format"})
    assert "config_formatted_2.xml" in result
    assert original.read_text() == "do not overwrite"
    assert "<item>example</item>" in (tmp_path / "config_formatted_2.xml").read_text()
    assert "fixture analysis" in fp.file_processor({"file_path":str(xml),"action":"analyze"})
    xml.write_text('<!DOCTYPE root [<!ENTITY example "secret">]><root>&example;</root>')
    assert "Invalid XML" in fp.file_processor({"file_path":str(xml),"action":"validate"})
