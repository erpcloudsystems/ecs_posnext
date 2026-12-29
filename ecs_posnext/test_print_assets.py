import unittest

from ecs_posnext.print_assets import font_faces, localise, requote_font_faces

GOOGLE_URL = "https://fonts.googleapis.com/css2?family=Cairo:wght@600;700&display=swap"


class TestPrintAssets(unittest.TestCase):
	def test_font_rules_hold_no_single_quote(self):
		"""A single quote breaks the JS templates report print formats are made of."""
		rules = font_faces(GOOGLE_URL)
		self.assertEqual(rules.count("@font-face"), 2)
		self.assertNotIn("'", rules)
		self.assertNotIn("'", localise(f'@import url("{GOOGLE_URL}");', jinja=False))

	def test_requote_repairs_only_our_rules(self):
		rules = font_faces(GOOGLE_URL)
		other = "@font-face{font-family:'Other';src:url(/files/o.ttf);} .a{font-family:'Cairo'}"
		broken = rules.replace('"Cairo"', "'Cairo'") + other
		self.assertEqual(requote_font_faces(broken), rules + other)
		self.assertEqual(requote_font_faces(rules + other), rules + other)
		self.assertIsNone(requote_font_faces(None))
