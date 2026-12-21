from ecs_posnext.patches import rebuild_posnext_sidebar, rebuild_posnext_workspace


def execute():
    """Rebuild the POSNext workspace and the POS Next sidebar from SECTIONS again."""
    rebuild_posnext_workspace.execute()
    rebuild_posnext_sidebar.execute()
