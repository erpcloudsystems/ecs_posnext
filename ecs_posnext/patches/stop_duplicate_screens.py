from ecs_posnext.api.stopped_screens import STOPPABLE, stop_screens


def execute():
	"""Stop the screens that do what another one does. A record that is there already is kept as it is."""
	stop_screens(STOPPABLE)
