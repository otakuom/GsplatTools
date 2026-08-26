"""Native-Nuke SOG Import Inspector. No OpenGL or custom preview renderer."""
from __future__ import annotations

import json
import os
import re
import subprocess
import time
import zipfile
from html import escape
from pathlib import Path

import nuke
from PySide6 import QtCore, QtWidgets


_BYTES_PER_SPLAT = 64  # Native attributes: position, scale, quat, SH0, opacity + alignment.


def _human_count(value):
    value = int(value or 0)
    if value >= 1_000_000:
        return f"{value / 1_000_000:.2f} M"
    if value >= 1_000:
        return f"{value / 1_000:.1f} K"
    return f"{value:,}"


def _human_bytes(value):
    value = float(value or 0)
    units = ("B", "KB", "MB", "GB", "TB")
    for unit in units:
        if value < 1024.0 or unit == units[-1]:
            return f"{value:.2f} {unit}" if unit in ("GB", "TB") else f"{value:.1f} {unit}"
        value /= 1024.0


def inspect_sog(path):
    """Read lightweight metadata only; do not decode splat textures."""
    started = time.perf_counter()
    source = Path(path)
    if not source.is_file():
        raise FileNotFoundError(f"SOG file not found:\n{source}")
    if source.suffix.lower() != ".sog":
        raise ValueError("Select a .sog file.")

    with zipfile.ZipFile(source, "r") as archive:
        names = set(archive.namelist())
        if "meta.json" not in names:
            raise ValueError("Invalid SOG: meta.json is missing.")
        meta = json.loads(archive.read("meta.json"))
        packed_size = sum(item.compress_size for item in archive.infolist())
        unpacked_size = sum(item.file_size for item in archive.infolist())

    means = meta.get("means", {}) if isinstance(meta.get("means", {}), dict) else {}
    mins = means.get("mins", [])
    maxs = means.get("maxs", [])
    bounds_size = []
    if len(mins) >= 3 and len(maxs) >= 3:
        bounds_size = [float(maxs[i]) - float(mins[i]) for i in range(3)]

    keys = set(meta)
    lower_names = {name.lower() for name in names}
    has_sh0 = "sh0" in keys or any("sh0" in name for name in lower_names)
    shn_meta = next(
        (value for key, value in meta.items() if str(key).lower() == "shn"),
        None,
    )
    available_sh_degree = 0
    if isinstance(shn_meta, dict):
        bands = shn_meta.get("bands", 0)
        if isinstance(bands, int) and not isinstance(bands, bool):
            available_sh_degree = max(0, min(3, bands))
    has_shn = available_sh_degree > 0
    has_codebooks = any(
        isinstance(value, dict) and "codebook" in value
        for value in meta.values()
    ) or any("centroid" in name or "codebook" in name for name in lower_names)
    has_labels = any("label" in name for name in lower_names)

    version = meta.get("version", "Unknown")
    count = int(meta.get("count", 0) or 0)
    return {
        "path": str(source),
        "name": source.name,
        "version": version,
        "count": count,
        "generator": (meta.get("asset", {}) or {}).get("generator", "Not declared"),
        "mins": mins,
        "maxs": maxs,
        "bounds_size": bounds_size,
        "archive_size": source.stat().st_size,
        "packed_size": packed_size,
        "unpacked_size": unpacked_size,
        "metadata_time": time.perf_counter() - started,
        "available_sh_degree": available_sh_degree,
        "features": {
            "Position": "means" in keys,
            "Rotation": "quats" in keys or "rotations" in keys,
            "Scale": "scales" in keys,
            "Color / SH0": has_sh0 or "colors" in keys,
            "SH Compression": has_shn,
            "Codebooks": has_codebooks,
            "Labels": has_labels,
        },
    }


def detect_gpu():
    """Best-effort Windows GPU name; metadata inspection never depends on it."""
    if os.name != "nt":
        return "Available in Nuke on Windows"
    command = [
        "powershell", "-NoProfile", "-NonInteractive", "-Command",
        "(Get-CimInstance Win32_VideoController | Select-Object -ExpandProperty Name) -join ', '"
    ]
    try:
        flags = getattr(subprocess, "CREATE_NO_WINDOW", 0)
        result = subprocess.run(command, capture_output=True, text=True, timeout=2, creationflags=flags)
        return result.stdout.strip() or "Unknown"
    except Exception:
        return "Unknown"


def _set_text(node, name, label, value):
    knob = node.knob(name)
    if knob is None:
        knob = nuke.Text_Knob(name, label)
        node.addKnob(knob)
    knob.setValue(str(value))


def _commit_native_file(node, path):
    """Commit the path through Nuke's native File_Knob evaluation path."""
    file_knob = node.knob("file")
    if file_knob is None:
        raise RuntimeError("SOGImport has no native file knob.")
    normalized = str(Path(path).resolve()).replace("\\", "/")
    try:
        file_knob.fromUserText(normalized)
    except Exception:
        file_knob.setValue(normalized)


def _ensure_material_input(node):
    """Create the white material image required by Nuke native splats."""
    try:
        existing = node.input(0)
    except Exception:
        existing = None
    if existing is not None:
        return existing

    # nuke.nodes.Constant does not accept the createNode-only `inpanel`
    # argument. Passing it creates a node and then raises "knob inpanel cannot
    # be found", leaving the dialog open and causing duplicates on retry.
    material = nuke.nodes.Constant(name="SOGMaterial")
    # Set multi-value knobs after creation. Passing a Python list through the
    # node factory is serialized as text and produces Nuke parser errors.
    color = material.knob("color")
    if color is not None:
        color.setValue((1.0, 1.0, 1.0, 1.0))
    try:
        material.setXpos(node.xpos() - 140)
        material.setYpos(node.ypos() - 90)
    except Exception:
        pass
    node.setInput(0, material)
    return material


def _activate_native_import(node, path):
    """Link inspector selection to the real native node and evaluate it."""
    _commit_native_file(node, path)
    _ensure_material_input(node)
    try:
        node.forceValidate()
    except Exception:
        pass
    try:
        nuke.redraw()
    except Exception:
        pass


def _add_readonly_text(node, name, label):
    knob = node.knob(name)
    if knob is None:
        knob = nuke.String_Knob(name, label)
        knob.setEnabled(False)
        node.addKnob(knob)
    return knob


def _configure_release_footer(node):
    """Populate the native SOG Import footer with an installed-path-safe link."""
    footer = node.knob("gsplat_release_info")
    docs = node.knob("gsplat_release_docs")
    if footer is None or docs is None:
        return
    guide = Path(__file__).resolve().parent / "docs" / "NUKE_SOGIMPORT_USER_GUIDE.md"
    guide_url = escape(guide.as_uri(), quote=True)
    footer.setValue(
        '<b>GSplatTools — SOGImport v0.6.3</b>'
        ' &nbsp;|&nbsp; Developed by Omkar Kore'
        ' &nbsp;|&nbsp; Nuke %s' % escape(nuke.NUKE_VERSION_STRING)
    )
    docs.setValue('<a href="%s">Open Nuke User Guide</a>' % guide_url)


def install_node_controls(node):
    """Install persistent artist controls and metadata on one native node."""
    if node is None or node.Class() != "SOGImport":
        return
    if node.knob("gsplat_artist_tab") is None:
        node.addKnob(nuke.Tab_Knob("gsplat_artist_tab", "GSplatTools"))

    if node.knob("viewport_sh_degree") is None:
        viewport_sh = nuke.Int_Knob("viewport_sh_degree", "Viewport SH")
        viewport_sh.setRange(0, 3)
        native_sh = node.knob("sh_degree")
        viewport_sh.setValue(int(native_sh.value()) if native_sh is not None else 0)
        node.addKnob(viewport_sh)

    if node.knob("maximum_available_sh") is None:
        maximum_sh = nuke.Int_Knob("maximum_available_sh", "Maximum Available SH")
        maximum_sh.setRange(0, 3)
        maximum_sh.setValue(3)
        maximum_sh.setVisible(False)
        node.addKnob(maximum_sh)

    if node.knob("viewer_full_quality") is None:
        final_viewer = nuke.Boolean_Knob("viewer_full_quality", "Viewer Final Quality")
        final_viewer.setTooltip(
            "Off: use viewport proxy settings. On: evaluate 100% splats at the highest SH level available in the asset. "
            "Write renders switch to final quality automatically."
        )
        node.addKnob(final_viewer)

    if node.knob("gsplat_edit") is None:
        edit = nuke.PyScript_Knob("gsplat_edit", "Edit / Change SOG")
        edit.setCommand("import gsplat_inspector; gsplat_inspector.edit_this_node()")
        node.addKnob(edit)
    # Metadata refreshes automatically after Apply and when a script loads.
    # Remove the old manual button from nodes created by version 0.5.5.
    reload_knob = node.knob("gsplat_reload_metadata")
    if reload_knob is not None:
        try:
            node.removeKnob(reload_knob)
        except Exception:
            reload_knob.setVisible(False)

    if node.knob("gsplat_metadata_tab") is None:
        node.addKnob(nuke.Tab_Knob("gsplat_metadata_tab", "SOG Metadata"))
    for name, label in (
        ("sog_meta_path", "Source"),
        ("sog_meta_version", "SOG Version"),
        ("sog_meta_count", "Source Splats"),
        ("sog_meta_generator", "Generator"),
        ("sog_meta_sh", "Available SH"),
        ("sog_meta_bounds", "Bounds"),
        ("sog_meta_size", "Compressed Size"),
        ("sog_meta_status", "Render Policy"),
    ):
        _add_readonly_text(node, name, label)

    for name in (
        "gsplat_about_product", "gsplat_about_version", "gsplat_about_developer",
        "gsplat_about_nuke", "gsplat_about_docs", "gsplat_about_tab",
    ):
        knob = node.knob(name)
        if knob is not None:
            try:
                node.removeKnob(knob)
            except Exception:
                knob.setVisible(False)

    _configure_release_footer(node)

    configure_clean_node_ui(node)


def populate_node_metadata(node, info=None):
    """Persist lightweight SOG metadata in the node panel and .nk script."""
    if node is None or node.Class() != "SOGImport":
        return None
    install_node_controls(node)
    path = node["file"].value() if node.knob("file") else ""
    if not path:
        return None
    info = info or inspect_sog(path)
    available_sh = max(0, min(3, int(info.get("available_sh_degree", 0) or 0)))
    maximum_sh = node.knob("maximum_available_sh")
    if maximum_sh is not None:
        maximum_sh.setValue(available_sh)
    viewport_sh = node.knob("viewport_sh_degree")
    if viewport_sh is not None and int(viewport_sh.value()) > available_sh:
        viewport_sh.setValue(available_sh)
    mins, maxs = info.get("mins", []), info.get("maxs", [])
    bounds = f"min={mins[:3]}  max={maxs[:3]}" if len(mins) >= 3 and len(maxs) >= 3 else "Not declared"
    values = {
        "sog_meta_path": info.get("path", path),
        "sog_meta_version": str(info.get("version", "Unknown")),
        "sog_meta_count": f"{int(info.get('count', 0)):,}",
        "sog_meta_generator": str(info.get("generator", "Not declared")),
        "sog_meta_sh": f"SH0-SH{available_sh}" if available_sh else "SH0 only",
        "sog_meta_bounds": bounds,
        "sog_meta_size": _human_bytes(int(info.get("archive_size", 0))),
        "sog_meta_status": f"Write render: automatic 100% / SH{available_sh}; Viewer uses proxy unless Final Quality is enabled",
    }
    for name, value in values.items():
        knob = node.knob(name)
        if knob is not None:
            knob.setValue(value)
    return info


def edit_this_node():
    return open_for_selected_node(node=nuke.thisNode())


def configure_clean_node_ui(node):
    """Keep native implementation knobs out of the artist-facing node panel."""
    # Keep the implementation-only file and render override hidden. Artists
    # can edit viewport quality, SH level, Scale, and Opacity directly here.
    for name in (
        "file", "full_quality", "sequence_enabled", "sequence_pattern",
        "sequence_frame", "sequence_start", "sequence_end", "sequence_offset",
        "sequence_playback",
    ):
        knob = node.knob(name)
        if knob is not None:
            try:
                knob.setVisible(False)
            except Exception:
                pass

    preview = node.knob("preview_percentage")
    if preview is not None:
        try:
            preview.setVisible(True)
        except Exception:
            pass
    # Native SH is expression-driven: viewport_sh_degree is the artist control.
    native_sh = node.knob("sh_degree")
    if native_sh is not None:
        try:
            native_sh.setVisible(False)
        except Exception:
            pass

    # Hide only SourceGeomOp's base "SOGImport" path/Create Missing Parents
    # tab. Preserve the spaced "SOG Import" tab containing sequence, quality,
    # scale, opacity, and culling controls.
    for tab in node.allKnobs():
        try:
            label = tab.label().strip()
            if isinstance(tab, nuke.Tab_Knob) and label == "SOGImport":
                tab.setVisible(False)
                try:
                    tab.setFlag(nuke.INVISIBLE)
                except Exception:
                    pass
        except Exception:
            pass


class SOGInspectorDialog(QtWidgets.QDialog):
    def __init__(self, parent=None, node=None, initial_path=""):
        super().__init__(parent)
        self.node = node
        self.info = None
        self._applying = False
        self.setWindowTitle("GSplatTools — SOG Import")
        self.setMinimumWidth(610)
        self.resize(680, 690)
        self._build_ui()
        if initial_path:
            self.path_edit.setText(initial_path)
            self._inspect(initial_path)

    def _build_ui(self):
        root = QtWidgets.QVBoxLayout(self)
        root.setContentsMargins(18, 18, 18, 18)
        root.setSpacing(12)

        title = QtWidgets.QLabel("SOG Import")
        font = title.font(); font.setPointSize(font.pointSize() + 5); font.setBold(True)
        title.setFont(font)
        root.addWidget(title)

        row = QtWidgets.QHBoxLayout()
        self.path_edit = QtWidgets.QLineEdit()
        self.path_edit.setPlaceholderText("Select a .sog file…")
        browse = QtWidgets.QPushButton("Browse…")
        browse.clicked.connect(self._browse)
        row.addWidget(self.path_edit, 1); row.addWidget(browse)
        root.addLayout(row)

        self.summary = QtWidgets.QLabel("Choose a SOG file to inspect before import.")
        self.summary.setWordWrap(True)
        root.addWidget(self.summary)

        tabs = QtWidgets.QTabWidget()
        root.addWidget(tabs, 1)
        import_page = QtWidgets.QWidget(); tabs.addTab(import_page, "Import")
        page = QtWidgets.QVBoxLayout(import_page)

        self.contents_box = QtWidgets.QGroupBox("Contents")
        contents_layout = QtWidgets.QGridLayout(self.contents_box)
        self.feature_labels = {}
        for index, name in enumerate(("Position", "Rotation", "Scale", "Color / SH0", "SH Compression", "Codebooks", "Labels")):
            label = QtWidgets.QLabel(f"○  {name}")
            self.feature_labels[name] = label
            contents_layout.addWidget(label, index // 2, index % 2)
        page.addWidget(self.contents_box)

        source_box = QtWidgets.QGroupBox("Source")
        source_form = QtWidgets.QFormLayout(source_box)
        self.fields = {}
        for key, label in (("splats", "Splats"), ("bounds", "Bounds"), ("archive", "Archive Size"),
                           ("unpacked", "Unpacked Assets"), ("metadata", "Metadata Read"), ("gpu", "GPU")):
            value = QtWidgets.QLabel("—")
            value.setTextInteractionFlags(QtCore.Qt.TextSelectableByMouse)
            self.fields[key] = value
            source_form.addRow(label, value)
        page.addWidget(source_box)

        settings_box = QtWidgets.QGroupBox("Import Settings")
        settings_form = QtWidgets.QFormLayout(settings_box)
        self.sh_combo = QtWidgets.QComboBox()
        for degree in range(4):
            self.sh_combo.addItem(f"SH{degree}", degree)
        self.sh_combo.setCurrentIndex(3 if self.info and self.info["features"].get("SH Compression") else 0)
        self.sh_combo.setToolTip("SH0 is flatter and relight-friendly; SH3 preserves the complete view-dependent appearance.")
        self.sh_combo.currentIndexChanged.connect(self._update_estimates)
        settings_form.addRow("SH Level", self.sh_combo)

        quality_row = QtWidgets.QHBoxLayout()
        self.quality = QtWidgets.QSlider(QtCore.Qt.Horizontal); self.quality.setRange(1, 100); self.quality.setValue(20)
        self.quality_spin = QtWidgets.QSpinBox(); self.quality_spin.setRange(1, 100); self.quality_spin.setSuffix("%"); self.quality_spin.setValue(20)
        self.quality.valueChanged.connect(self.quality_spin.setValue)
        self.quality_spin.valueChanged.connect(self.quality.setValue)
        self.quality.valueChanged.connect(self._update_estimates)
        quality_row.addWidget(self.quality, 1); quality_row.addWidget(self.quality_spin)
        settings_form.addRow("Viewport Quality", quality_row)

        self.visible_label = QtWidgets.QLabel("—")
        self.memory_label = QtWidgets.QLabel("—")
        settings_form.addRow("Visible Splats", self.visible_label)
        settings_form.addRow("Estimated RAM / VRAM", self.memory_label)
        settings_form.addRow("Render Quality", QtWidgets.QLabel("100% automatic"))
        page.addWidget(settings_box)
        page.addStretch(1)

        self.status = QtWidgets.QLabel("Ready")
        self.status.setWordWrap(True)
        root.addWidget(self.status)

        buttons = QtWidgets.QDialogButtonBox(QtWidgets.QDialogButtonBox.Cancel)
        self.import_button = buttons.addButton("Apply Changes" if self.node else "Import SOG", QtWidgets.QDialogButtonBox.AcceptRole)
        self.import_button.setEnabled(False)
        # Connect the concrete button directly. QDialogButtonBox.accepted can be
        # emitted by Enter/default-button handling more than once in Nuke.
        self.import_button.clicked.connect(self._accept_import)
        buttons.rejected.connect(self.reject)
        root.addWidget(buttons)

    def _browse(self):
        # Nuke's getFilename uses a wildcard pattern, not Qt's labelled-filter
        # syntax. "SOG files (*.sog)" hides valid files in Nuke's browser.
        path = nuke.getFilename("Select SOG file", "*.sog")
        if path:
            self.path_edit.setText(path)
            self._inspect(path)

    def _inspect(self, path):
        try:
            self.info = inspect_sog(path)
            info = self.info
            self.summary.setText(f"<b>{info['name']}</b> &nbsp;&nbsp; SOG v{info['version']}")
            for name, label in self.feature_labels.items():
                present = info["features"].get(name, False)
                label.setText(("✓  " if present else "—  ") + name)
                label.setEnabled(present)
            self.fields["splats"].setText(f"{_human_count(info['count'])}  ({info['count']:,})")
            bounds = info["bounds_size"]
            self.fields["bounds"].setText(" × ".join(f"{v:.3f}" for v in bounds) if bounds else "Unknown")
            self.fields["archive"].setText(_human_bytes(info["archive_size"]))
            self.fields["unpacked"].setText(_human_bytes(info["unpacked_size"]))
            self.fields["metadata"].setText(f"{info['metadata_time'] * 1000:.1f} ms")
            self.fields["gpu"].setText(detect_gpu())
            available_sh = int(info.get("available_sh_degree", 0) or 0)
            for degree in range(1, 4):
                item = self.sh_combo.model().item(degree)
                if item is not None:
                    item.setEnabled(degree <= available_sh)
            if self.node is None:
                self.sh_combo.setCurrentIndex(available_sh)
            elif self.sh_combo.currentIndex() > available_sh:
                self.sh_combo.setCurrentIndex(available_sh)
            self.status.setText("Ready to apply. Full renders remain locked to 100% quality.")
            self.import_button.setEnabled(True)
            self._update_estimates()
        except Exception as exc:
            self.info = None
            self.import_button.setEnabled(False)
            self.status.setText(f"Inspection failed: {exc}")

    def _update_estimates(self):
        if not self.info:
            return
        visible = max(1, round(self.info["count"] * self.quality.value() / 100.0))
        degree = int(self.sh_combo.currentData() or 0)
        # Base attributes plus 12 bytes for each additional RGB SH coefficient.
        memory = visible * (_BYTES_PER_SPLAT + (((degree + 1) ** 2) - 1) * 12)
        self.visible_label.setText(f"{_human_count(visible)}  ({visible:,})")
        self.memory_label.setText(f"~{_human_bytes(memory)} each")

    def _accept_import(self):
        # Logged, defensive, and guaranteed to close the dialog. The previous
        # int(currentData()) raised TypeError when the combo returned None,
        # which aborted before accept() and left the panel 'stuck'.
        if self._applying:
            print("[GSplatTools] Apply ignored: already applying")
            return
        if not self.info:
            print("[GSplatTools] Apply ignored: no inspected SOG yet")
            nuke.message("Inspect a .sog file before applying.")
            return
        self._applying = True
        node = self.node
        created_here = node is None
        try:
            if created_here:
                node = nuke.createNode("SOGImport", inpanel=False)
                self.node = node
                print("[GSplatTools] Created new SOGImport node")
            requested_degree = int(self.sh_combo.currentData() or 0)
            quality = float(self.quality.value())
            print("[GSplatTools] Apply: quality=%s viewport_sh=%s path=%s"
                  % (quality, requested_degree, self.info.get("path")))
            install_node_controls(node)
            if node.knob("preview_percentage") is not None:
                node["preview_percentage"].setValue(quality)
            if node.knob("viewport_sh_degree") is not None:
                node["viewport_sh_degree"].setValue(requested_degree)
            _activate_native_import(node, self.info["path"])
            try:
                populate_node_metadata(node, self.info)
            except Exception as meta_error:
                print("[GSplatTools] metadata refresh warning: %s" % meta_error)
            try:
                import gsplat_quality_callbacks
                gsplat_quality_callbacks.install_render_policy(node)
            except Exception as policy_error:
                print("[GSplatTools] render policy warning: %s" % policy_error)
            print("[GSplatTools] Apply succeeded")
        except Exception as exc:
            import traceback
            print("[GSplatTools] Apply FAILED: %s\n%s"
                  % (exc, traceback.format_exc()))
            nuke.message("Could not apply SOG changes:\n\n%s" % exc)
        finally:
            # Always close so the dialog can never appear frozen, even if a
            # single step failed above (the error is reported to the console).
            self._applying = False
            try:
                self.accept()
            except Exception:
                try:
                    self.close()
                except Exception:
                    pass



def _main_window():
    app = QtWidgets.QApplication.instance()
    return app.activeWindow() if app else None


def show_import_inspector():
    dialog = SOGInspectorDialog(parent=_main_window())
    dialog.exec()
    return dialog.node


def open_for_selected_node(node=None):
    if node is None:
        try:
            node = nuke.selectedNode()
        except Exception:
            nuke.message("Select a SOGImport node first.")
            return None
    if node.Class() != "SOGImport":
        nuke.message("Select a SOGImport node first.")
        return None
    path = node["file"].value() if node.knob("file") else ""
    quality = int(round(node["preview_percentage"].value())) if node and node.knob("preview_percentage") else 20
    sh_degree = int(node["viewport_sh_degree"].value()) if node.knob("viewport_sh_degree") else (int(node["sh_degree"].value()) if node.knob("sh_degree") else 0)
    dialog = SOGInspectorDialog(parent=_main_window(), node=node, initial_path=path)
    dialog.quality.setValue(quality)
    dialog.sh_combo.setCurrentIndex(max(0, min(3, sh_degree)))
    dialog.exec()
    return dialog.node


def link_selected_camera_for_culling():
    """Expression-link one selected Camera and one selected SOGImport."""
    selected = list(nuke.selectedNodes())
    sog_nodes = [node for node in selected if node.Class() == "SOGImport"]
    cameras = [node for node in selected if node.Class() in ("Camera", "Camera2", "Camera3")]
    if len(sog_nodes) != 1 or len(cameras) != 1:
        nuke.message("Select exactly one SOGImport and one Camera node.")
        return None

    sog = sog_nodes[0]
    camera = cameras[0]
    required = (
        "camera_culling", "cull_camera_tx", "cull_camera_ty", "cull_camera_tz",
        "cull_camera_rx", "cull_camera_ry", "cull_camera_rz", "cull_focal",
        "cull_haperture", "cull_aspect", "cull_near", "cull_far", "cull_padding",
    )
    missing = [name for name in required if sog.knob(name) is None]
    if missing:
        nuke.message(
            "The installed SOGImport.dll does not contain Camera Culling.\n\n"
            "Rebuild the Camera Culling native source first."
        )
        return None

    camera_name = camera.fullName()
    links = {
        "cull_camera_tx": f"{camera_name}.translate.x",
        "cull_camera_ty": f"{camera_name}.translate.y",
        "cull_camera_tz": f"{camera_name}.translate.z",
        "cull_camera_rx": f"{camera_name}.rotate.x",
        "cull_camera_ry": f"{camera_name}.rotate.y",
        "cull_camera_rz": f"{camera_name}.rotate.z",
        "cull_focal": f"{camera_name}.focal",
        "cull_haperture": f"{camera_name}.haperture",
        "cull_near": f"{camera_name}.near",
        "cull_far": f"{camera_name}.far",
    }
    for target, expression in links.items():
        sog[target].setExpression(expression)

    root_format = nuke.root().format()
    aspect = (
        float(root_format.width()) * float(root_format.pixelAspect())
        / max(1.0, float(root_format.height()))
    )
    sog["cull_aspect"].setValue(aspect)
    sog["camera_culling"].setValue(True)
    sog["cull_padding"].setValue(0.10)

    try:
        sog.forceValidate()
        nuke.redraw()
    except Exception:
        pass
    nuke.message(
        f"Camera culling linked:\n{camera_name} → {sog.fullName()}\n\n"
        "Padding is 10%. Test at low viewport quality first."
    )
    return sog


def enable_sequence_playback_for_selected():
    """Enable native SOG sequence playback on the selected SOGImport."""
    try:
        node = nuke.selectedNode()
    except Exception:
        nuke.message("Select one SOGImport node first.")
        return None
    if node.Class() != "SOGImport":
        nuke.message("Select one SOGImport node first.")
        return None

    required = (
        "sequence_enabled", "sequence_pattern", "sequence_frame", "sequence_start",
        "sequence_end", "sequence_offset", "sequence_playback",
    )
    missing = [name for name in required if node.knob(name) is None]
    if missing:
        nuke.message(
            "The installed SOGImport.dll does not contain Animation Phase 1.\n\n"
            "Overlay the source update and rebuild SOGImport.dll."
        )
        return None

    pattern = str(node["sequence_pattern"].value() or "").strip()
    if not pattern:
        static_path = str(node["file"].value() or "")
        match = re.search(r"(\d+)(?=\.sog$)", static_path, re.IGNORECASE)
        if match:
            width = len(match.group(1))
            pattern = static_path[:match.start()] + ("#" * width) + static_path[match.end():]
            node["sequence_pattern"].setValue(pattern)

    node["sequence_frame"].setExpression("frame")
    node["sequence_start"].setValue(int(nuke.root().firstFrame()))
    node["sequence_end"].setValue(int(nuke.root().lastFrame()))
    node["sequence_offset"].setValue(0)
    node["sequence_playback"].setValue(0)  # Hold
    node["sequence_enabled"].setValue(True)
    try:
        node.forceValidate()
        nuke.redraw()
    except Exception:
        pass
    nuke.message(
        "SOG sequence playback enabled.\n\n"
        "Set Sequence Pattern to something like:\n"
        "Character_Run/frame_%04d.sog\n\n"
        "A numbered SOG File is converted to #### automatically.\n"
        "Sequence Frame is linked to Nuke's timeline."
    )
    return node
