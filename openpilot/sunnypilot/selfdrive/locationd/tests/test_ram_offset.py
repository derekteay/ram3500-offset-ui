import importlib.util
import sys
import tempfile
import unittest
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import Mock, patch

from openpilot.sunnypilot.selfdrive.locationd import ram_offset


def ram():
  return SimpleNamespace(brand="chrysler", carFingerprint="RAM_HD_5TH_GEN", carFw=[
    SimpleNamespace(address=0x742, fwVersion=b"68620919AC"),
    SimpleNamespace(address=0x7e0, fwVersion=b"69421492AA"),
  ])


class TestRamOffset(unittest.TestCase):
  def setUp(self):
    tmp = self.enterContext(tempfile.TemporaryDirectory())
    self.path = Path(tmp) / "settings" / "offset-limit-deg"
    self.enterContext(patch.object(ram_offset, "PROFILE_PATH", self.path))

  def test_storage(self):
    self.assertEqual(ram_offset.drive_profile(ram()), (10, 8))
    for pair in [(14, 12), (12, 10), (10, 8)]:
      ram_offset.save_profile(pair)
      self.assertEqual(ram_offset.drive_profile(ram()), pair)
    self.assertFalse(self.path.exists())
    with self.assertRaises(ValueError):
      ram_offset.save_profile((14, 8))

  def test_invalid_settings(self):
    self.path.parent.mkdir()
    for data in (b"", b"11\n", b"14\n!", b"14", b"16\n", b"\xff"):
      self.path.write_bytes(data)
      self.assertEqual(ram_offset.read_profile(), (10, 8))
    self.path.unlink()
    self.path.mkdir()
    self.assertEqual(ram_offset.read_profile(), (10, 8))

  def test_vehicle_isolation(self):
    ram_offset.save_profile((14, 12))
    self.assertEqual(ram_offset.drive_profile(None), (10, 8))
    for field, value in [("brand", "ford"), ("carFingerprint", "RAM_1500_5TH_GEN"),
                         ("carFw", []), ("carFw", ram().carFw[:1]), ("carFw", ram().carFw[1:])]:
      cp = ram()
      setattr(cp, field, value)
      self.assertEqual(ram_offset.drive_profile(cp), (10, 8))

  def panel(self):
    # Load the production callbacks with a headless display and no device services.
    self.state = SimpleNamespace(CP=ram(), ignition=False, engaged=False, is_offroad=Mock(return_value=True), params=Mock())
    self.state.params.get_bool.return_value = True
    self.gui = Mock()
    self.dialog = Mock(side_effect=lambda *a, **kw: kw["callback"])
    modules = {
      "openpilot.selfdrive.ui.sunnypilot.layouts.settings.vehicle.brands.base": SimpleNamespace(BrandSettings=object),
      "openpilot.selfdrive.ui.ui_state": SimpleNamespace(ui_state=self.state),
      "openpilot.system.ui.lib.application": SimpleNamespace(gui_app=self.gui),
      "openpilot.system.ui.lib.multilang": SimpleNamespace(tr=str),
      "openpilot.system.ui.sunnypilot.widgets.list_view": SimpleNamespace(multiple_button_item_sp=Mock()),
      "openpilot.system.ui.widgets": SimpleNamespace(DialogResult=SimpleNamespace(CONFIRM=1, CANCEL=0)),
      "openpilot.system.ui.widgets.confirm_dialog": SimpleNamespace(ConfirmDialog=self.dialog),
    }
    file = Path(ram_offset.__file__).parents[3] / "selfdrive/ui/sunnypilot/layouts/settings/vehicle/brands/chrysler.py"
    spec = importlib.util.spec_from_file_location("ram_panel", file)
    assert spec is not None and spec.loader is not None
    module = importlib.util.module_from_spec(spec)
    with patch.dict(sys.modules, modules):
      spec.loader.exec_module(module)
    return module.ChryslerSettings()

  def test_confirmation_cancel_reopen_and_reset(self):
    panel = self.panel()
    panel._select_offset(2)
    self.gui.push_widget.call_args.args[0](0)
    self.assertFalse(self.path.exists())
    panel._select_offset(2)
    self.gui.push_widget.call_args.args[0](1)
    self.assertEqual(ram_offset.read_profile(), (14, 12))
    panel = self.panel()
    panel.update_settings()
    panel.offset_item.action_item.set_selected_button.assert_called_with(2)
    panel._select_offset(0)
    self.assertFalse(self.path.exists())

  def test_interlock_and_vehicle_change_during_confirmation(self):
    for reason in ("ignition", "vehicle", "onroad", "manager"):
      panel = self.panel()
      panel._select_offset(1)
      confirm = self.gui.push_widget.call_args.args[0]
      if reason == "ignition":
        self.state.ignition = True
      elif reason == "vehicle":
        self.state.CP = None
      elif reason == "onroad":
        self.state.is_offroad.return_value = False
      else:
        self.state.params.get_bool.return_value = False
      confirm(1)
      panel.update_settings()
      panel.offset_item.action_item.set_enabled.assert_called_with(False)
      self.gui.reset_mock()
      panel._select_offset(2)
      self.gui.push_widget.assert_not_called()
      self.assertFalse(self.path.exists())

  def test_write_failure(self):
    ram_offset.save_profile((12, 10))
    panel = self.panel()
    panel._select_offset(2)
    with patch.object(ram_offset, "save_profile", side_effect=OSError):
      self.gui.push_widget.call_args.args[0](1)
    self.assertEqual(ram_offset.read_profile(), (12, 10))
    panel.offset_item.action_item.set_selected_button.assert_called_with(1)
    self.gui.push_widget.assert_called_once()

  def test_reboot_requires_explicit_confirmation(self):
    panel = self.panel()
    panel._select_offset(1)
    self.gui.push_widget.call_args.args[0](1)
    self.assertEqual(ram_offset.read_profile(), (12, 10))
    self.assertEqual(self.gui.push_widget.call_count, 2)
    self.assertIn("12° / 10°", self.dialog.call_args.args[0])
    self.assertEqual(self.dialog.call_args.args[1], "Reboot now")
    self.assertEqual(self.dialog.call_args.kwargs["cancel_text"], "Next drive")
    self.state.params.put_bool.assert_not_called()
    self.gui.push_widget.call_args.args[0](1)
    self.state.params.put_bool.assert_called_once_with("DoReboot", True)

  def test_next_drive_keeps_choice_and_stock_reset_also_prompts(self):
    panel = self.panel()
    panel._select_offset(2)
    self.gui.push_widget.call_args.args[0](1)
    self.gui.push_widget.call_args.args[0](0)
    self.assertEqual(ram_offset.read_profile(), (14, 12))
    self.gui.reset_mock()
    panel._select_offset(2)
    self.gui.push_widget.assert_not_called()
    panel._select_offset(0)
    self.gui.push_widget.assert_called_once()
    self.assertIn("10° / 8°", self.dialog.call_args.args[0])
    self.assertEqual(ram_offset.read_profile(), (10, 8))
    self.gui.push_widget.call_args.args[0](0)
    self.state.params.put_bool.assert_not_called()

  def test_reboot_rechecks_interlocks(self):
    for reason in ("ignition", "engaged", "vehicle", "onroad", "manager"):
      ram_offset.save_profile((10, 8))
      panel = self.panel()
      panel._select_offset(2)
      self.gui.push_widget.call_args.args[0](1)
      if reason in ("ignition", "engaged"):
        setattr(self.state, reason, True)
      elif reason == "vehicle":
        self.state.CP = None
      elif reason == "onroad":
        self.state.is_offroad.return_value = False
      else:
        self.state.params.get_bool.return_value = False
      self.gui.push_widget.call_args.args[0](1)
      self.state.params.put_bool.assert_not_called()
