"""GSplatTools menu registration for Nuke 17."""
import nuke


def create_sog_import():
    """Inspect a SOG before creating/configuring the native node."""
    try:
        import gsplat_inspector
        return gsplat_inspector.show_import_inspector()
    except Exception as exc:
        nuke.message(
            "GSplatTools could not open the SOG Import Inspector.\n\n"
            "Confirm PySide6 and SOGImport.dll are available, then restart Nuke.\n\n"
            f"Details: {exc}"
        )
        return None


_nodes = nuke.menu("Nodes")
_menu = _nodes.findItem("GSplatTools") or _nodes.addMenu("GSplatTools")
_menu.addCommand("SOG Import", create_sog_import, icon="Read.png")
_menu.addCommand(
    "Compositing/GSplatAOV",
    lambda: __import__("gsplat_aov").create_gsplat_aov(),
)
_menu.addCommand(
    "Masking/GSplatMask",
    lambda: __import__("gsplat_mask").create_gsplat_mask(),
)
