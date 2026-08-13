"""Source-level guards for Nuke policies that cannot run outside Nuke."""
from pathlib import Path


ROOT = Path(__file__).resolve().parents[1]
POLICY = (ROOT / "gsplat_quality_callbacks.py").read_text(encoding="utf-8")
MENU = (ROOT / "menu.py").read_text(encoding="utf-8")
NATIVE = (ROOT / "native" / "src" / "SOGImport.cpp").read_text(encoding="utf-8")


def test_final_render_forces_full_quality():
    assert "nuke.addBeforeRender(begin_final_render)" in POLICY
    assert 'nuke.addBeforeFrameRender(enforce_final_frame)' in POLICY
    assert "nuke.addAfterRender(end_final_render)" in POLICY
    assert "_set_native_state(node, True)" in POLICY
    assert "maximum_sh if final_quality" in POLICY
    assert "nuke.executing()" not in POLICY


def test_apply_does_not_write_expression_owned_sh():
    inspector = (ROOT / "gsplat_inspector.py").read_text(encoding="utf-8")
    apply_block = inspector.split("def _accept_import", 1)[1].split("def _main_window", 1)[0]
    assert 'node["sh_degree"].setValue' not in apply_block
    assert 'node["viewport_sh_degree"].setValue' in apply_block
    assert "gsplat_reload_metadata" not in inspector.split("def install_node_controls", 1)[1].split("def populate_node_metadata", 1)[0] or "removeKnob" in inspector


def test_viewport_sh_is_independent():
    assert "viewport_sh_degree" in POLICY


def test_camera_culling_defaults_off():
    assert "bool cameraCulling_ = false;" in NATIVE


def test_legacy_sequence_action_is_not_exposed():
    assert '_menu.addCommand(\n    "Enable Sequence Playback"' not in MENU


def test_edit_action_is_not_exposed_in_global_menu():
    assert '"Edit Selected SOG Import"' not in MENU


def test_correct_native_tab_is_preserved():
    inspector = (ROOT / "gsplat_inspector.py").read_text(encoding="utf-8")
    native = (ROOT / "native" / "src" / "SOGImport.cpp").read_text(encoding="utf-8")
    assert 'label == "SOGImport"' in inspector
    assert '"SOG Import"' in native


def test_material_color_uses_post_creation_assignment():
    inspector = (ROOT / "gsplat_inspector.py").read_text(encoding="utf-8")
    assert 'nuke.nodes.Constant(name="SOGMaterial")' in inspector
    assert 'color.setValue((1.0, 1.0, 1.0, 1.0))' in inspector


def test_apply_uses_direct_button_signal():
    inspector = (ROOT / "gsplat_inspector.py").read_text(encoding="utf-8")
    assert "self.import_button.clicked.connect(self._accept_import)" in inspector
    assert "buttons.accepted.connect(self._accept_import)" not in inspector


def test_release_menu_exposes_only_sog_import_workflow():
    assert '"SOG Import"' in MENU
    assert '"GSplat Edit' not in MENU
    assert '"Compositing/GSplatAOV"' in MENU
    assert '"Masking/GSplatMask"' in MENU


def test_exact_render_state_is_restored_from_snapshots():
    policy = (ROOT / "gsplat_quality_callbacks.py").read_text(encoding="utf-8")
    end_render = policy.split("def end_final_render", 1)[1].split("def _execute_viewer_refresh", 1)[0]
    assert "snapshot = _render_snapshots.get(node.fullName())" in end_render
    assert "full.setValue(snapshot[0])" in end_render
    assert "sh.setValue(snapshot[1])" in end_render


def test_release_footer_is_native_and_about_tab_is_not_created():
    native = (ROOT / "native" / "src" / "SOGImport.cpp").read_text(encoding="utf-8")
    inspector = (ROOT / "gsplat_inspector.py").read_text(encoding="utf-8")
    assert '"gsplat_release_info"' in native
    assert '"gsplat_release_docs"' in native
    assert "Divider(callback)" in native
    assert "Open Nuke User Guide" in inspector
    assert 'node.addKnob(nuke.Tab_Knob("gsplat_about_tab"' not in inspector


def test_aov_menu_is_a_real_two_input_position_and_normal_tool():
    aov = (ROOT / "gsplat_aov.py").read_text(encoding="utf-8")
    assert '"Compositing/GSplatAOV"' in MENU
    assert '"Position"' in aov and '"normal"' in aov
    assert 'nuke.nodes.Input(name="SplatRender")' in aov
    assert 'nuke.nodes.Input(name="Camera")' in aov
    assert "DepthToPosition" in aov and "nuke.nodes.Shuffle" in aov
    assert "nuke.nodes.Copy" in aov


def test_mask_tool_uses_native_field_and_non_destructive_point_deletion():
    mask = (ROOT / "gsplat_mask.py").read_text(encoding="utf-8")
    assert '"Masking/GSplatMask"' in MENU
    assert "FieldShape" in mask
    assert "GeoDeletePoints" in mask
    assert "top-level" in mask
