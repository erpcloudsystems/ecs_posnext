def sms_text(event, context, fallback, language=None):
	try:
		from ecs_vim_communication.sms_templates import render_sms
	except ImportError:
		return fallback
	return render_sms(event, context, fallback=fallback, language=language)
