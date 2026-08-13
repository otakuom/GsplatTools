"""Native-Nuke Position and Normal AOV helper for SplatRender."""
import nuke


PACKAGE_VERSION = "0.6.2"


def _ensure_layer(name):
    # Re-declaring also repairs a stale layer created with incorrect component
    # names by an earlier alpha build.
    nuke.Layer(name, [
        "%s.x" % name,
        "%s.y" % name,
        "%s.z" % name,
    ])


def _append_rgb(source, background, layer, name):
    """Use the artist-validated Shuffle -> Copy channel workflow."""
    shuffled = nuke.nodes.Shuffle(name="Shuffle_%s" % layer)
    shuffled.setInput(0, source)
    shuffled["in"].setValue("rgba")
    shuffled["out"].setValue(layer)
    shuffled["label"].setValue("rgba -> %s" % layer)

    copied = nuke.nodes.Copy(name=name)
    # Copy's Python socket order is B first, A second. B is the untouched
    # beauty/depth stream; A supplies only the generated custom layer.
    copied.setInput(0, background) # B: preserved beauty/depth stream
    copied.setInput(1, shuffled)   # A: generated AOV
    copied["channels"].setValue(layer)
    copied["label"].setValue("%s -> %s" % (layer, layer))
    return copied


def _depth_to_position(image, camera, name, invert):
    node = nuke.createNode("DepthToPosition", inpanel=False)
    node.setName(name)
    # In Nuke's Python node API, DepthToPosition input 0 is the image/depth
    # socket and input 1 is the camera socket. This is the socket order used by
    # the previously validated Position build.
    node.setInput(0, image)
    node.setInput(1, camera)
    if node.knob("depth"):
        node["depth"].setValue("depth.Z")
    if node.knob("invert"):
        node["invert"].setValue(invert)
    if node.knob("far"):
        node["far"].setValue(10000.0)
    if node.knob("output"):
        node["output"].setValue("rgba")
    node["label"].setValue("World position from depth")
    return node


def _build_graph(group):
    _ensure_layer("Position")
    _ensure_layer("normal")
    group.begin()
    try:
        image = nuke.nodes.Input(name="SplatRender")
        image["number"].setValue(0)
        image["label"].setValue("Input 0 — SplatRender RGBA + depth.Z")

        camera = nuke.nodes.Input(name="Camera")
        camera["number"].setValue(1)
        camera["label"].setValue("Input 1 — matching render Camera")

        # Always create a valid image output first. Optional AOV failures must
        # never leave the artist with a Group that cannot feed a Viewer.
        output = nuke.nodes.Output(name="Output")
        output.setInput(0, image)

        position_one_over_z = _depth_to_position(
            image, camera, "Position_from_1_over_Z", False
        )
        position_absolute = _depth_to_position(
            image, camera, "Position_from_Absolute_Z", True
        )

        position_switch = nuke.nodes.Switch(name="Position_Depth_Mode")
        position_switch.setInput(0, position_one_over_z)
        position_switch.setInput(1, position_absolute)
        position_switch["which"].setExpression("parent.depth_mode")
        position_switch["label"].setValue("0: 1/Z | 1: absolute depth.Z")

        copy_position = _append_rgb(
            position_switch, image, "Position", "Copy_Position"
        )
        # Position must stay usable even if the optional normal branch cannot
        # build on a particular Nuke host.
        output.setInput(0, copy_position)

        normal_cross = nuke.nodes.Expression(name="Normal_Cross_from_Position")
        normal_cross.setInput(0, position_switch)
        normal_cross["expr0"].setValue(
            "(g(x+1,y)-g(x-1,y))*(b(x,y+1)-b(x,y-1))"
            "-(b(x+1,y)-b(x-1,y))*(g(x,y+1)-g(x,y-1))"
        )
        normal_cross["expr1"].setValue(
            "(b(x+1,y)-b(x-1,y))*(r(x,y+1)-r(x,y-1))"
            "-(r(x+1,y)-r(x-1,y))*(b(x,y+1)-b(x,y-1))"
        )
        normal_cross["expr2"].setValue(
            "(r(x+1,y)-r(x-1,y))*(g(x,y+1)-g(x,y-1))"
            "-(g(x+1,y)-g(x-1,y))*(r(x,y+1)-r(x,y-1))"
        )
        normal_cross["expr3"].setValue("1")
        normal_cross["label"].setValue("Cross(dP/dx, dP/dy)")

        normal = nuke.nodes.Expression(name="Normal_Encode")
        normal.setInput(0, normal_cross)
        magnitude = "sqrt(max(r*r+g*g+b*b,0.0000000000000001))"
        direction = "(parent.flip_normal?-0.5:0.5)"
        normal["expr0"].setValue("0.5+%s*r/%s" % (direction, magnitude))
        normal["expr1"].setValue("0.5+%s*g/%s" % (direction, magnitude))
        normal["expr2"].setValue("0.5+%s*b/%s" % (direction, magnitude))
        normal["expr3"].setValue("1")
        normal["label"].setValue("Normalize and encode Normal 0-1")

        copy_normal = _append_rgb(
            normal, copy_position, "normal", "Copy_Normal"
        )

        output.setInput(0, copy_normal)
    finally:
        group.end()


def create_gsplat_aov():
    """Create the artist-facing AOV group with standard Nuke controls."""
    group = nuke.nodes.Group(name="GSplatAOV")
    group["label"].setValue("GSplatAOV %s\nP + N from native depth" % PACKAGE_VERSION)
    group.addKnob(nuke.Tab_Knob("gsplat_aov_tab", "GSplat AOV"))

    depth_mode = nuke.Enumeration_Knob(
        "depth_mode", "SplatRender depth", ["1/Z (default)", "Absolute depth.Z"]
    )
    depth_mode.setTooltip("Match SplatRender's 1/Z checkbox. The default SplatRender setting is 1/Z.")
    group.addKnob(depth_mode)

    flip_normal = nuke.Boolean_Knob("flip_normal", "Flip normal")
    flip_normal.setTooltip("Use if the derived normal faces away from the expected direction.")
    group.addKnob(flip_normal)

    group.addKnob(nuke.Text_Knob(
        "gsplat_aov_summary", "",
        "<b>Output:</b> original rgba + depth.Z, Position, normal"
    ))
    group.addKnob(nuke.Text_Knob(
        "gsplat_aov_position", "Position",
        "Position stores world position reconstructed by Nuke's native DepthToPosition."
    ))
    group.addKnob(nuke.Text_Knob(
        "gsplat_aov_normal", "Normal",
        "normal is a depth-surface normal encoded from 0–1. It is not a true per-Gaussian normal."
    ))
    group.addKnob(nuke.Text_Knob(
        "gsplat_aov_inputs", "Inputs",
        "0: SplatRender with depth.Z enabled.  1: the same Camera used for SplatRender."
    ))

    _build_graph(group)
    return group
