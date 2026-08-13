"""Native Nuke FieldShape/GeoDeletePoints splat masking setup."""
import nuke


def _set_knob(node, name, value):
    knob = node.knob(name)
    if knob is not None:
        knob.setValue(value)


def _selected_scene():
    selected = list(nuke.selectedNodes())
    if len(selected) != 1:
        nuke.message("Select one splat scene node first, then create GSplatMask.")
        return None
    return selected[0]


def create_gsplat_mask():
    """Create an interactive native splat-mask graph after one scene node.

    FieldShape remains top-level so Nuke's 3D Viewer can select it and expose
    its normal transform handles. A Group hides that interaction.
    """
    scene = _selected_scene()
    if scene is None:
        return None

    control = nuke.nodes.Axis(name="GSplatMask_Control")
    control["label"].setValue(
        "GSplatTools mask control\n"
        "Select this Axis in the 3D Viewer to move / rotate / scale the mask"
    )
    control.setXpos(scene.xpos() + 130)
    control.setYpos(scene.ypos() - 120)

    field = nuke.nodes.FieldShape(name="GSplatMask_Volume")
    field["label"].setValue("GSplatTools selection volume\nSphere / Box driven by GSplatMask_Control")
    _set_knob(field, "preview_on", True)
    _set_knob(field, "preview_bounds", True)
    # Nuke Enumeration_Knob expects the internal token, not the display label.
    _set_knob(field, "shape", "sphere")
    _set_knob(field, "radius", 1.0)
    # One dedicated Axis gives artists the familiar Nuke transform gizmo.
    # FieldShape follows it, leaving only the desired volume size to adjust.
    for index, axis_name in enumerate(("x", "y", "z")):
        if field.knob("translate"):
            field["translate"].setExpression("%s.translate.%s" % (control.name(), axis_name), index)
        if field.knob("rotate"):
            field["rotate"].setExpression("%s.rotate.%s" % (control.name(), axis_name), index)
    if field.knob("uniform_scale"):
        field["uniform_scale"].setExpression("%s.uniform_scale" % control.name())
    field.setXpos(scene.xpos() + 290)
    field.setYpos(scene.ypos() - 110)

    mask = nuke.nodes.GeoDeletePoints(name="GSplatMask")
    mask.setInput(0, scene)
    mask.setInput(1, field)
    mask["label"].setValue(
        "GSplatTools - non-destructive splat mask\n"
        "Default: remove inside | enable Invert Points Mask to isolate"
    )
    mask.setXpos(scene.xpos() + 290)
    mask.setYpos(scene.ypos() + 10)

    for node in nuke.selectedNodes():
        node.setSelected(False)
    control.setSelected(True)
    control.showControlPanel()
    print("[GSplatTools] GSplatMask created: %s -> %s. Select GSplatMask_Volume in the 3D Viewer to move it."
          % (scene.fullName(), mask.fullName()))
    return mask
