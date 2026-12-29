"""
Keep print formats printable as PDF without reaching outside the site.

Since Frappe 15.131 `get_pdf` pins wkhtmltopdf to a dead proxy for every host
but the site's own, so a print format that loads anything from another host
(Google Fonts, the api.qrserver.com QR image) fails the whole PDF with
"UnknownNetworkError" (OSError). The fonts now ship in this app and the QR is
drawn locally, so the same print formats work in the browser and as a PDF.
"""

import re
from urllib.parse import parse_qs, unquote, urlparse

FONTS_PATH = "/assets/ecs_posnext/fonts/print"

# Families and weights shipped in public/fonts/print/ (file: <family-slug>-<weight>.ttf)
LOCAL_FONTS = {
	"Cairo": (500, 600, 700, 800, 900),
	"IBM Plex Sans": (400, 500, 600, 700),
}

_PRECONNECT_RE = re.compile(
	r"<link\b[^>]*rel=[\"']?preconnect[^>]*fonts\.(?:googleapis|gstatic)\.com[^>]*>\s*", re.IGNORECASE
)
_LINK_RE = re.compile(
	r"<link\b[^>]*href=[\"']?(https?://fonts\.googleapis\.com/[^\"'\s>]+)[^>]*>", re.IGNORECASE
)
# The URL itself holds ';' (wght@600;700), so match up to the closing ')' / quote.
_IMPORT_RE = re.compile(
	r"@import\s+(?:url\(\s*)?[\"']?(https?://fonts\.googleapis\.com/[^\"')\s]+)[\"']?\s*\)?\s*;?",
	re.IGNORECASE,
)
# The rules `font_faces` wrote with the family in single quotes (28 Dec 2026).
_OWN_FONT_FACE_RE = re.compile(r"(@font-face\{font-family:)'([^'{}]+)'(?=[^{}]*" + re.escape(FONTS_PATH) + ")")
_QR_SRC_RE = re.compile(
	r"https?://api\.qrserver\.com/v1/create-qr-code/\?size=(\d+)x\d+&(?:amp;)?data=\{\{\s*(.+?)\s*\}\}",
	re.IGNORECASE,
)


def qr_data_uri(data, size=150):
	"""Jinja method: the QR code of `data` as a PNG data URI, drawn on the server."""
	from ecs_posnext.api.invoices import _local_qr_data_uri

	if not data:
		return ""
	return _local_qr_data_uri(str(data), target_px=min(max(int(size or 150), 40), 600)) or ""


def font_faces(google_url):
	"""@font-face rules for the local copies of the families / weights a Google Fonts URL asks for."""
	query = parse_qs(urlparse(unquote(google_url.replace("&amp;", "&"))).query)
	rules = []
	for spec in query.get("family", []):
		name, _, axes = spec.partition(":")
		name = name.replace("+", " ").strip()
		shipped = LOCAL_FONTS.get(name)
		if not shipped:
			continue
		wanted = [int(w) for w in re.findall(r"\d+", axes.partition("@")[2])] or [400]
		slug = name.lower().replace(" ", "-")
		for weight in wanted:
			if weight not in shipped:
				continue
			# Double quotes only: report print formats are JS templates, and Frappe's
			# template engine fails on text that holds single quotes.
			rules.append(
				'@font-face{font-family:"%s";font-style:normal;font-weight:%s;font-display:swap;'
				'src: url("%s/%s-%s.ttf");}' % (name, weight, FONTS_PATH, slug, weight)
			)
	return "\n".join(rules)


def requote_font_faces(text):
	"""Our own @font-face rules with the family in double quotes, as `font_faces` writes them now."""
	return _OWN_FONT_FACE_RE.sub(r'\1"\2"', text) if text else text


def localise(text, jinja=True):
	"""
	Return a print format's HTML / CSS with its outside resources made local:
	Google Fonts become @font-face rules on the shipped copies, and (Jinja
	formats) an api.qrserver.com QR image becomes `qr_data_uri(...)`.

	The rules use a root-relative ": url(" so Frappe's `scrub_urls` makes them
	absolute on the site's own host before wkhtmltopdf runs.
	"""
	if not text:
		return text

	if "fonts.g" in text:
		text = _PRECONNECT_RE.sub("", text)
		text = _LINK_RE.sub(lambda m: "<style>\n%s\n</style>" % font_faces(m.group(1)), text)
		text = _IMPORT_RE.sub(lambda m: font_faces(m.group(1)), text)

	if jinja and "qrserver.com" in text:
		text = _QR_SRC_RE.sub(lambda m: "{{ qr_data_uri(%s, %s) }}" % (m.group(2), m.group(1)), text)

	return text
