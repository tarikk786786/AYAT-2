"""Exercise the Windows UI Automation secret boundary without a real desktop."""
import json
import sys
import unittest
from types import ModuleType, SimpleNamespace
from unittest.mock import Mock, patch

from core import screenview as s


class ScreenViewPrivacyTests(unittest.TestCase):
    def setUp(self):
        self.rect = SimpleNamespace(left=10, top=20, right=110, bottom=50)

    def info(self, raw, role="Edit"):
        return SimpleNamespace(rectangle=self.rect, visible=True,
                               name="Input", control_type=role,
                               enabled=True, element=raw,
                               rich_text="fixture-private-value")

    def test_missing_or_unknown_password_property_fails_closed(self):
        for raw in (SimpleNamespace(), SimpleNamespace(CurrentIsPassword=None),
                    SimpleNamespace(CurrentIsPassword="unknown")):
            with self.subTest(raw=raw):
                with patch.object(s, "_uia_value", return_value="fixture-private-value") as read:
                    el = s._element_from_uia(self.info(raw), 1, 1, 1.0)
                    self.assertTrue(el.protected)
                    self.assertEqual(el.value, "")
                    read.assert_not_called()

    def test_known_password_never_reads_contents(self):
        raw = SimpleNamespace(CurrentIsPassword=True)
        with patch.object(s, "_uia_value") as read:
            el = s._element_from_uia(self.info(raw), 1, 1, 1.0)
        self.assertTrue(el.protected)
        self.assertEqual(el.value, "")
        read.assert_not_called()

    def test_known_public_field_retains_value(self):
        for value in (False, 0):
            with self.subTest(value=value):
                raw = SimpleNamespace(CurrentIsPassword=value)
                with patch.object(s, "_uia_value", return_value="public") as read:
                    el = s._element_from_uia(self.info(raw), 1, 1, 1.5)
                self.assertFalse(el.protected)
                self.assertEqual(el.value, "public")
                self.assertEqual(el.rect, (15, 30, 150, 45))
                read.assert_called_once()

    def test_property_exception_is_protected(self):
        class Broken:
            @property
            def CurrentIsPassword(self):
                raise OSError("provider unavailable")
        with patch.object(s, "_uia_value") as read:
            el = s._element_from_uia(self.info(Broken()), 1, 1, 1.0)
        self.assertTrue(el.protected)
        read.assert_not_called()

    def test_model_and_search_do_not_expose_protected_value(self):
        secret = s.Element(1, s.ROLE_EDIT, "Input", "private-fixture", 0, 0, 10, 10,
                           protected=True)
        view = s.View(elements=[secret])
        self.assertNotIn("private-fixture", view.to_model_json())
        self.assertFalse(view.contains_text("private-fixture"))
        self.assertEqual(view.find("private-fixture"), [])
        self.assertEqual(secret.label, "Input")
        self.assertTrue(json.loads(view.to_model_json())["elements"][0]["protected"])

    def focused_fixture(self, raw):
        modules = {name: ModuleType(name) for name in (
            "pywinauto", "pywinauto.uia_defines", "comtypes", "comtypes.gen",
            "comtypes.gen.UIAutomationClient")}
        modules["pywinauto"].uia_defines = modules["pywinauto.uia_defines"]
        modules["pywinauto.uia_defines"].IUIA = lambda: SimpleNamespace(
            iuia=SimpleNamespace(GetFocusedElement=lambda: raw))
        modules["comtypes"].gen = modules["comtypes.gen"]
        api = modules["comtypes.gen.UIAutomationClient"]
        modules["comtypes.gen"].UIAutomationClient = api
        api.UIA_ValuePatternId = 10002
        api.IUIAutomationValuePattern = object()
        return patch.dict(sys.modules, modules)

    def test_focused_secret_access_never_queries_value_pattern(self):
        for marker in (True, None, "unknown"):
            with self.subTest(marker=marker):
                raw = SimpleNamespace(CurrentProcessId=99999,
                                      CurrentIsPassword=marker,
                                      GetCurrentPattern=Mock())
                with self.focused_fixture(raw), patch.object(s, "_OS", "windows"), \
                        patch.object(s, "_HAS_PYWINAUTO", True), \
                        patch.object(s, "is_own_pid", return_value=False):
                    self.assertIsNone(s.focused_field_value())
                    raw.GetCurrentPattern.assert_not_called()

    def test_focused_public_access_verifies_value(self):
        pattern = SimpleNamespace(QueryInterface=lambda _: SimpleNamespace(CurrentValue="public"))
        raw = SimpleNamespace(CurrentProcessId=99999, CurrentIsPassword=False,
                              GetCurrentPattern=Mock(return_value=pattern))
        with self.focused_fixture(raw), patch.object(s, "_OS", "windows"), \
                patch.object(s, "_HAS_PYWINAUTO", True), \
                patch.object(s, "is_own_pid", return_value=False):
            self.assertEqual(s.focused_field_value(), "public")
            raw.GetCurrentPattern.assert_called_once()

    def test_focused_own_process_never_reads_value(self):
        raw = SimpleNamespace(CurrentProcessId=99999, CurrentIsPassword=False,
                              GetCurrentPattern=Mock())
        with self.focused_fixture(raw), patch.object(s, "_OS", "windows"), \
                patch.object(s, "_HAS_PYWINAUTO", True), \
                patch.object(s, "is_own_pid", return_value=True):
            self.assertIsNone(s.focused_field_value())
            raw.GetCurrentPattern.assert_not_called()
