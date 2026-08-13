"""Viewport proxy controls and deterministic final-render policy for GSplatTools."""
import nuke

_refresh_timer = None
_pending_refresh_node = None
_render_snapshots = {}
_render_depth = 0


def _all_sog_nodes():
    try:
        return nuke.allNodes("SOGImport", recurseGroups=True)
    except TypeError:
        return nuke.allNodes("SOGImport")


def _remove_old_expressions(node):
    """Remove the unreliable render-context expressions from version 0.5.5."""
    for name in ("full_quality", "sh_degree"):
        knob = node.knob(name)
        if knob is not None and knob.hasExpression():
            try:
                knob.clearAnimated()
            except Exception:
                pass


def _invalidate(node):
    selectable = node.knob("selectable")
    if selectable is not None:
        try:
            original = bool(selectable.value())
            selectable.setValue(not original)
            selectable.setValue(original)
        except Exception:
            pass
    try:
        node.forceValidate()
    except Exception:
        pass


def _maximum_available_sh(node):
    knob = node.knob("maximum_available_sh") if node is not None else None
    try:
        return max(0, min(3, int(knob.value()))) if knob is not None else 3
    except Exception:
        return 3


def _set_native_state(node, final_quality):
    """Apply proxy state or 100% at the asset maximum SH."""
    if node is None or node.Class() != "SOGImport":
        return
    _remove_old_expressions(node)
    full = node.knob("full_quality")
    sh = node.knob("sh_degree")
    viewport_sh = node.knob("viewport_sh_degree")
    maximum_sh = _maximum_available_sh(node)
    changed = False
    if full is not None:
        target_full = bool(final_quality)
        if bool(full.value()) != target_full:
            full.setValue(target_full)
            changed = True
    if sh is not None:
        requested_sh = maximum_sh if final_quality else int(viewport_sh.value() if viewport_sh else 0)
        target_sh = min(maximum_sh, max(0, requested_sh))
        if int(sh.value()) != target_sh:
            sh.setValue(target_sh)
            changed = True
    if changed:
        _invalidate(node)
    return changed


def install_render_policy(node):
    """Upgrade one node and restore its normal Viewer/proxy state."""
    if node is None or node.Class() != "SOGImport":
        return
    try:
        import gsplat_inspector
        gsplat_inspector.install_node_controls(node)
        try:
            gsplat_inspector.populate_node_metadata(node)
        except Exception:
            pass
    except Exception as exc:
        print("[GSplatTools] Could not install node controls: %s" % exc)

    for name, visible in (("file", False), ("full_quality", False),
                          ("preview_percentage", True), ("sh_degree", False)):
        knob = node.knob(name)
        if knob is not None:
            try:
                knob.setVisible(visible)
            except Exception:
                pass
    final_viewer = node.knob("viewer_full_quality")
    _set_native_state(node, bool(final_viewer.value()) if final_viewer else False)


def configure_created_node():
    try:
        install_render_policy(nuke.thisNode())
    except Exception as exc:
        print("[GSplatTools] Node setup warning: %s" % exc)


def configure_script_nodes():
    for node in _all_sog_nodes():
        install_render_policy(node)


def begin_final_render():
    """Force every SOG source to deterministic final quality before a Write render."""
    global _render_depth, _render_snapshots
    _render_depth += 1
    if _render_depth > 1:
        return
    _render_snapshots = {}
    for node in _all_sog_nodes():
        full = node.knob("full_quality")
        sh = node.knob("sh_degree")
        _render_snapshots[node.fullName()] = (
            bool(full.value()) if full else False,
            int(sh.value()) if sh else 0,
        )
        _set_native_state(node, True)
    levels = ", ".join("SH%d" % d for d in sorted({_maximum_available_sh(n) for n in _all_sog_nodes()}))
    print("[GSplatTools] Final render policy active: 100%% splats / %s" % (levels or "asset maximum"))


def enforce_final_frame():
    """Reassert final state after Nuke prepares each frame/render context."""
    for node in _all_sog_nodes():
        _set_native_state(node, True)


def end_final_render():
    """Restore interactive Viewer settings after rendering completes or aborts."""
    global _render_depth, _render_snapshots
    if _render_depth <= 0:
        return
    _render_depth -= 1
    if _render_depth:
        return
    for node in _all_sog_nodes():
        snapshot = _render_snapshots.get(node.fullName())
        if snapshot is not None:
            full = node.knob("full_quality")
            sh = node.knob("sh_degree")
            if full is not None:
                full.setValue(snapshot[0])
            if sh is not None:
                sh.setValue(snapshot[1])
            _invalidate(node)
            continue
        viewer_final = node.knob("viewer_full_quality")
        _set_native_state(node, bool(viewer_final.value()) if viewer_final else False)
    _render_snapshots = {}
    print("[GSplatTools] Restored viewport proxy settings")


def _execute_viewer_refresh():
    global _pending_refresh_node
    node, _pending_refresh_node = _pending_refresh_node, None
    if node is None:
        return
    viewer_final = node.knob("viewer_full_quality")
    _set_native_state(node, bool(viewer_final.value()) if viewer_final else False)
    try:
        viewer = nuke.activeViewer()
        if viewer is not None:
            viewer.node().forceValidate()
    except Exception:
        pass
    try:
        nuke.redraw()
    except Exception:
        pass


def schedule_viewer_refresh():
    global _refresh_timer, _pending_refresh_node
    try:
        node, knob = nuke.thisNode(), nuke.thisKnob()
    except Exception:
        return
    watched = knob.name() in (
        "preview_percentage", "viewport_sh_degree", "viewer_full_quality", "camera_culling"
    ) or knob.name().startswith("cull_")
    if node.Class() != "SOGImport" or not watched:
        return
    _pending_refresh_node = node
    if _refresh_timer is None:
        try:
            from PySide6.QtCore import QTimer
            _refresh_timer = QTimer()
            _refresh_timer.setSingleShot(True)
            _refresh_timer.timeout.connect(_execute_viewer_refresh)
        except Exception:
            _execute_viewer_refresh()
            return
    _refresh_timer.start(250)


def register_callbacks():
    if getattr(nuke, "_gsplattools_quality_callbacks_registered_v2", False):
        return
    nuke.addOnCreate(configure_created_node, nodeClass="SOGImport")
    nuke.addOnScriptLoad(configure_script_nodes)
    nuke.addBeforeRender(begin_final_render)
    if hasattr(nuke, "addBeforeFrameRender"):
        nuke.addBeforeFrameRender(enforce_final_frame)
    nuke.addAfterRender(end_final_render)
    # Some Nuke versions expose an abort callback; restore state when available.
    if hasattr(nuke, "addRenderAbort"):
        nuke.addRenderAbort(end_final_render)
    configure_script_nodes()
    try:
        if bool(nuke.env["gui"]):
            nuke.addKnobChanged(schedule_viewer_refresh, nodeClass="SOGImport")
    except (KeyError, TypeError):
        pass
    nuke._gsplattools_quality_callbacks_registered_v2 = True


register_callbacks()
