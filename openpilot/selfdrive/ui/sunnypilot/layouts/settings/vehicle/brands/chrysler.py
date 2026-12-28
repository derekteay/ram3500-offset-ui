"""
Copyright (c) 2021-, Haibin Wen, sunnypilot, and a number of other contributors.

This file is part of sunnypilot and is licensed under the MIT License.
See the LICENSE.md file in the root directory for more details.
"""
from openpilot.selfdrive.ui.sunnypilot.layouts.settings.vehicle.brands.base import BrandSettings
from openpilot.selfdrive.ui.ui_state import ui_state
from openpilot.sunnypilot.selfdrive.locationd import ram_offset
from openpilot.system.ui.lib.application import gui_app
from openpilot.system.ui.lib.multilang import tr
from openpilot.system.ui.sunnypilot.widgets.list_view import multiple_button_item_sp
from openpilot.system.ui.widgets import DialogResult
from openpilot.system.ui.widgets.confirm_dialog import ConfirmDialog


class ChryslerSettings(BrandSettings):
  def __init__(self):
    super().__init__()
    self._saved = ram_offset.read_profile()
    self._error = False
    self.offset_item = multiple_button_item_sp(
      title=tr("RAM HD learned steering offset"),
      description="",
      buttons=[f"{limit}° / {recovery}°" for limit, recovery in ram_offset.PROFILES],
      selected_index=ram_offset.PROFILES.index(self._saved),
      button_width=280, callback=self._select_offset,
    )
    self.items = [self.offset_item]

  @staticmethod
  def _editable() -> bool:
    return (ram_offset.supported(ui_state.CP) and ui_state.is_offroad() and not ui_state.ignition
            and not ui_state.engaged and ui_state.params.get_bool("IsOffroad"))

  def _offer_reboot(self):
    limit, recovery = self._saved
    text = tr("Saved {limit}° / {recovery}°. Reboot the device now? "
              "If you wait, the new limits apply automatically on your next drive.").format(limit=limit, recovery=recovery)

    def reboot(result: DialogResult):
      # Ignition or engagement can change while the dialog is open.
      if result == DialogResult.CONFIRM and self._editable():
        ui_state.params.put_bool("DoReboot", True)

    gui_app.push_widget(ConfirmDialog(text, tr("Reboot now"), cancel_text=tr("Next drive"), rich=True, callback=reboot))

  def _select_offset(self, index: int):
    # The native button highlights immediately. Keep showing the saved choice until confirmed.
    self.offset_item.action_item.set_selected_button(ram_offset.PROFILES.index(self._saved))
    if not self._editable() or not 0 <= index < len(ram_offset.PROFILES):
      return
    pair = ram_offset.PROFILES[index]
    if pair == self._saved:
      return

    def save(result: DialogResult):
      if result != DialogResult.CONFIRM or not self._editable():
        return
      try:
        ram_offset.save_profile(pair)
        self._saved = pair
        self._error = False
      except OSError:
        self._error = True
      self.update_settings()
      if not self._error and self._editable():
        self._offer_reboot()

    if pair == ram_offset.DEFAULT:
      save(DialogResult.CONFIRM)
    else:
      limit, recovery = pair
      text = tr("Reject learned offsets at {limit}° and recover below {recovery}°? "
                "Higher limits can delay a warning and keep steering assistance active with an incorrect estimate. "
                "Applies next drive.").format(limit=limit, recovery=recovery)
      gui_app.push_widget(ConfirmDialog(text, tr("Save"), rich=True, callback=save))

  def update_settings(self):
    self.offset_item.set_visible(ram_offset.supported(ui_state.CP))
    editable = self._editable()
    self.offset_item.action_item.set_enabled(editable)
    self.offset_item.action_item.set_selected_button(ram_offset.PROFILES.index(self._saved))
    if self._error:
      description = tr("Could not save. The previous setting is unchanged.")
    elif not editable:
      description = tr("Park and turn off the ignition to change this setting.")
    else:
      description = tr("Limit / recovery for the estimated steering offset. Stock is 10° / 8°. Applies next drive.")
    self.offset_item.set_description(description)
    self.offset_item.show_description(True)
