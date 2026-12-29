import threading
import unittest
from http.server import BaseHTTPRequestHandler, HTTPServer
from unittest.mock import patch

import frappe

from ecs_posnext.api.invoices import _get_print_image_response


class TestPrintImages(unittest.TestCase):
	def serve(self, handle):
		class Handler(BaseHTTPRequestHandler):
			def do_GET(self):
				handle(self)

			def log_message(self, *args):
				pass

		server = HTTPServer(("127.0.0.1", 0), Handler)
		threading.Thread(target=server.serve_forever, daemon=True).start()
		self.addCleanup(server.server_close)
		self.addCleanup(server.shutdown)
		return server.server_port

	def test_redirect_to_storage_uses_the_storage_host(self):
		"""S3 refuses a signed URL that arrives with the site's Host header."""
		seen = {}

		def storage(request):
			seen["storage"] = (request.headers["Host"], request.headers["Cookie"])
			request.send_response(200)
			request.end_headers()
			request.wfile.write(b"image")

		storage_port = self.serve(storage)

		def site(request):
			seen["site"] = (request.headers["Host"], request.headers["Cookie"])
			request.send_response(302)
			request.send_header("Location", f"http://127.0.0.1:{storage_port}/qr.png?signature=1")
			request.end_headers()

		with patch.dict(frappe.conf, {"webserver_port": self.serve(site)}):
			response = _get_print_image_response("https://site.example.com/qr", True, {"sid": "abc"})

		self.assertEqual(response.content, b"image")
		self.assertEqual(seen["site"], ("site.example.com", "sid=abc"))
		self.assertEqual(seen["storage"], (f"127.0.0.1:{storage_port}", None))
