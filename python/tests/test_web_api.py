from datetime import datetime
import json
import os
import re
import shutil
import tempfile
import unittest
from unittest import mock

from fastapi.testclient import TestClient
from starlette.websockets import WebSocketDisconnect

from .utils import storage_path
from ..model.configuration_manager import ConfigurationManager, _internal_save
from ..model.service_container import ServiceContainer
from ..model.time_of_day import SystemTimeOfDay, TimeOfDay
from ..web.app import WebSettings, create_app
from ..web.documents import SECRET_MASK, content_with_defaults, plugin_content_errors, redact, resolve_settings_lookups, restore_secrets, secret_fields, settings_lookup_items, unrestored_masks, validate_properties
from ..web.routers.settings import _settings_lookups
from ..web.sessions import SessionStore
from ..web.visibility import evaluate, find_problems, hidden_names, null_hidden

def _error_shape(test: unittest.TestCase, resp, status: int):
	test.assertEqual(resp.status_code, status, resp.text)
	body = resp.json()
	test.assertIs(body["success"], False)
	test.assertIsInstance(body["message"], str)
	return body

def refusal_code(test: unittest.TestCase, client: TestClient, url: str, headers: dict[str, str] | None = None) -> int:
	"""
	The code a refused WebSocket is closed with, checking it was accepted first: closed before the accept, uvicorn answers with an HTTP 403 and a
	browser sees only 1006, never the code (#970). Starlette's test client reports the code either way, so a test that only reads it proves nothing.
	"""
	try:
		ws = client.websocket_connect(url, headers=dict(headers or {})).__enter__()
	except WebSocketDisconnect as ex:
		test.fail(f"closed with {ex.code} before the handshake was accepted: a browser would see an HTTP 403 and no code")
	try:
		with test.assertRaises(WebSocketDisconnect) as closed:
			ws.receive_json()
	finally:
		ws.__exit__(None, None, None)
	return closed.exception.code

def decode_case_value(value):
	"""JSON files cannot hold NaN or Infinity: form_rules.json writes them as `{ "$number": "NaN" }` (FormValidation.test.ts decodes the same marker)."""
	if isinstance(value, dict) and "$number" in value:
		return float(value["$number"])
	return value

class WebApiTestBase(unittest.TestCase):
	"""Each test works on a private copy of the test storage, so writes never touch the original."""
	token: str|None = None
	# see python/web/access.py: how the device asks for a sign-in
	auth = "auto"
	local = True

	def setUp(self):
		self.tmp = tempfile.TemporaryDirectory()
		self.storage = os.path.join(self.tmp.name, ".storage")
		shutil.copytree(storage_path(), self.storage)
		# the device schemas are factory content (not a secret): the API is tested against the ones in the repository, whatever the copied storage holds
		shutil.copytree(os.path.join(os.path.dirname(os.path.dirname(__file__)), "storage", "schemas"), os.path.join(self.storage, "schemas"), dirs_exist_ok=True)
		self.cm = ConfigurationManager(storage_path=self.storage)
		root = ServiceContainer()
		root.add_service(ConfigurationManager, self.cm)
		root.add_service(TimeOfDay, SystemTimeOfDay())
		self.app = create_app(WebSettings(api_token=self.token, auth=self.auth, local=self.local), root, self._routers())
		self.client = TestClient(self.app, raise_server_exceptions=False)

	def tearDown(self):
		self.client.close()
		self.tmp.cleanup()

	def write_datasource_settings(self, ident: str, doc: dict) -> str:
		"""Create the stored settings of a datasource; the CI test storage has no datasources/plugins folders."""
		folder = os.path.join(self.storage, "datasources", ident)
		os.makedirs(folder, exist_ok=True)
		settings_file = os.path.join(folder, "settings.json")
		with open(settings_file, "w") as f:
			json.dump(doc, f)
		cob = self.cm.find(settings_file)
		if cob is not None:
			cob.evict()
		return settings_file

	def _routers(self):
		routers = {}
		routers.update(self.cm.load_routers(self.cm.enum_datasources()))
		return routers

class TestSettings(WebApiTestBase):
	def test_get_device_settings_has_id_and_rev(self):
		for name in ("system", "display", "theme"):
			resp = self.client.get(f"/api/settings/{name}")
			self.assertEqual(resp.status_code, 200, resp.text)
			doc = resp.json()
			self.assertEqual(doc["_id"], f"{name}-settings")
			self.assertTrue(doc["_rev"])

	def test_put_round_trip_changes_rev(self):
		doc = self.client.get("/api/settings/system").json()
		doc["locale"] = "fr-FR"
		resp = self.client.put("/api/settings/system", json=doc)
		self.assertEqual(resp.status_code, 200, resp.text)
		saved = resp.json()
		self.assertTrue(saved["success"])
		self.assertNotEqual(saved["rev"], doc["_rev"])
		again = self.client.get("/api/settings/system").json()
		self.assertEqual(again["locale"], "fr-FR")
		self.assertEqual(again["_rev"], saved["rev"])

	def test_put_without_id_is_accepted(self):
		doc = self.client.get("/api/settings/system").json()
		doc.pop("_id")
		self.assertEqual(self.client.put("/api/settings/system", json=doc).status_code, 200)

	def test_put_stale_rev_is_conflict_with_current_rev(self):
		doc = self.client.get("/api/settings/system").json()
		first = dict(doc, locale="de-DE")
		self.assertEqual(self.client.put("/api/settings/system", json=first).status_code, 200)
		second = dict(doc, locale="es-ES")  # still carries the old _rev
		body = _error_shape(self, self.client.put("/api/settings/system", json=second), 409)
		current = self.client.get("/api/settings/system").json()
		self.assertEqual(body["rev"], current["_rev"])
		self.assertEqual(current["locale"], "de-DE")

	def test_put_id_mismatch(self):
		doc = self.client.get("/api/settings/system").json()
		doc["_id"] = "display-settings"
		_error_shape(self, self.client.put("/api/settings/system", json=doc), 400)

	def test_put_rejects_bad_bodies(self):
		_error_shape(self, self.client.put("/api/settings/system", json=["not", "a", "dict"]), 422)
		_error_shape(self, self.client.put("/api/settings/system", content=b"{nope", headers={"content-type": "application/json"}), 422)
		doc = self.client.get("/api/settings/system").json()
		doc["timezoneName"] = 42
		body = _error_shape(self, self.client.put("/api/settings/system", json=doc), 422)
		self.assertEqual(body["errors"][0]["path"], ["timezoneName"])

	def test_unknown_settings_name_is_404(self):
		for name in ("nope", "..", "%2e%2e", "..%2f..%2fsecrets", "system-settings"):
			_error_shape(self, self.client.get(f"/api/settings/{name}"), 404)
			_error_shape(self, self.client.get(f"/api/schemas/{name}"), 404)

	def test_schemas(self):
		for name in ("system", "display", "theme"):
			resp = self.client.get(f"/api/schemas/{name}")
			self.assertEqual(resp.status_code, 200)
			self.assertIn("schema", resp.json())

class TestValidateProperties(unittest.TestCase):
	def test_rules_shared_with_the_form(self):
		path = os.path.join(os.path.dirname(__file__), "form_rules.json")
		with open(path, "r", encoding="utf-8") as f:
			cases = json.load(f)["cases"]
		self.assertGreater(len(cases), 10)
		for case in cases:
			with self.subTest(case["name"]):
				errors = validate_properties({ "f": decode_case_value(case["value"]) }, [case["field"]])
				self.assertEqual(errors[0]["message"] if errors else None, case["error"])
				if errors:
					self.assertEqual(errors[0]["path"], ["f", *case.get("path", [])])

	def test_missing_required_is_reported_and_headers_are_skipped(self):
		props = [{ "name": "a", "type": "string", "required": True }, { "name": "h", "type": "header", "title": "H" }]
		self.assertEqual(validate_properties({}, props), [{ "path": ["a"], "message": "Required" }])

	def test_items_lookup_limits_the_values(self):
		props = [{ "name": "tf", "type": "string", "lookup": "fmt", "required": True }]
		lookups = { "fmt": { "items": [{ "name": "24h", "value": "24h" }, { "name": "12h", "value": "12h" }] } }
		self.assertEqual(validate_properties({ "tf": "12h" }, props, lookups), [])
		self.assertEqual(validate_properties({ "tf": "9h" }, props, lookups)[0]["message"], "Not one of the allowed values")
		# a URL lookup cannot be checked here
		self.assertEqual(validate_properties({ "tf": "anything" }, props, { "fmt": { "url": "/x" } }), [])

class TestVisibility(unittest.TestCase):
	def test_rules_shared_with_the_form(self):
		path = os.path.join(os.path.dirname(__file__), "form_visibility.json")
		with open(path, "r", encoding="utf-8") as f:
			cases = json.load(f)["cases"]
		self.assertGreater(len(cases), 10)
		for case in cases:
			with self.subTest(case["name"]):
				self.assertEqual(evaluate(case["predicate"], case["values"]), case["visible"])

	PROPS = [
		{ "name": "randomizeDate", "type": "boolean" },
		{ "name": "customDate", "type": "string", "format": "date", "required": True, "visibleIf": { "field": "randomizeDate", "const": False } },
	]

	def test_hidden_properties_are_not_validated_and_are_stored_as_null(self):
		doc = { "randomizeDate": True, "customDate": "2026-01-01" }
		self.assertEqual(hidden_names(self.PROPS, doc), { "customDate" })
		self.assertEqual(null_hidden(doc, self.PROPS), { "randomizeDate": True, "customDate": None })
		self.assertEqual(validate_properties(null_hidden(doc, self.PROPS), self.PROPS), [])
		# visible again: required applies
		shown = null_hidden({ "randomizeDate": False }, self.PROPS)
		self.assertEqual(validate_properties(shown, self.PROPS), [{ "path": ["customDate"], "message": "Required" }])

	def test_find_problems(self):
		self.assertEqual(find_problems(self.PROPS), [])
		self.assertIn("unknown field 'nope'", find_problems([{ "name": "a", "visibleIf": { "field": "nope", "const": 1 } }])[0])
		self.assertIn("needs const, enum, set or contains", find_problems([{ "name": "a", "visibleIf": { "field": "a" } }])[0])
		cyc = [{ "name": "a", "visibleIf": { "field": "b", "set": True } }, { "name": "b", "visibleIf": { "field": "a", "set": True } }]
		self.assertTrue(any("cycle" in m for m in find_problems(cyc)))

class TestDescriptors(unittest.TestCase):
	"""Every descriptor in the repository (not the test storage) must have well-formed `visibleIf` rules."""
	@staticmethod
	def _property_lists(node, where):
		if isinstance(node, dict):
			props = node.get("properties")
			if isinstance(props, list) and all(isinstance(p, dict) and "name" in p for p in props):
				yield where, props
			for k, v in node.items():
				yield from TestDescriptors._property_lists(v, f"{where}/{k}")
		elif isinstance(node, list):
			for i, v in enumerate(node):
				yield from TestDescriptors._property_lists(v, f"{where}[{i}]")

	def test_visible_if_rules_are_well_formed(self):
		import glob
		root = os.path.dirname(os.path.dirname(__file__))
		files = glob.glob(os.path.join(root, "storage", "schemas", "*.json")) \
			+ glob.glob(os.path.join(root, "plugins", "*", "*-info.json")) \
			+ glob.glob(os.path.join(root, "datasources", "*", "*-info.json"))
		self.assertGreater(len(files), 5)
		checked = 0
		for path in files:
			with open(path, "r", encoding="utf-8") as f:
				doc = json.load(f)
			for where, props in self._property_lists(doc, os.path.relpath(path, root)):
				checked += 1
				with self.subTest(where):
					self.assertEqual(find_problems(props), [])
		self.assertGreater(checked, 5)

class TestDescribe(unittest.TestCase):
	"""A descriptor's `describe` template (the playlist editor's one line per track) names only fields of its own instanceSettings."""
	def test_placeholders_are_known_fields(self):
		import glob, re
		root = os.path.dirname(os.path.dirname(__file__))
		files = glob.glob(os.path.join(root, "plugins", "*", "*-info.json")) + glob.glob(os.path.join(root, "datasources", "*", "*-info.json"))
		described = 0
		for path in files:
			with open(path, "r", encoding="utf-8") as f:
				doc = json.load(f)
			template = doc.get("describe")
			if template is None:
				continue
			described += 1
			names = {p["name"] for p in ((doc.get("instanceSettings") or {}).get("schema") or {}).get("properties", [])}
			with self.subTest(doc["id"]):
				self.assertIsInstance(template, str)
				self.assertLessEqual(set(re.findall(r"\{([^}]*)\}", template)), names)
		self.assertGreater(described, 8)

class TestLinks(unittest.TestCase):
	"""A property's `link` (a button to someone else's page, such as where to get an API key) is a secure address and a label."""
	def test_links_are_https_with_a_label(self):
		import glob
		root = os.path.dirname(os.path.dirname(__file__))
		found = 0
		for path in glob.glob(os.path.join(root, "plugins", "*", "*-info.json")) + glob.glob(os.path.join(root, "datasources", "*", "*-info.json")):
			with open(path, "r", encoding="utf-8") as f:
				doc = json.load(f)
			for where, props in TestDescriptors._property_lists(doc, doc["id"]):
				for prop in props:
					link = prop.get("link")
					if link is None:
						continue
					found += 1
					with self.subTest(f"{where}/{prop['name']}"):
						self.assertEqual(sorted(link), ["label", "url"])
						self.assertRegex(link["url"], r"^https://[^\s]+$")
						self.assertTrue(link["label"].strip())
		self.assertGreaterEqual(found, 1)

class TestDescriptorRules(unittest.TestCase):
	"""Every descriptor in the repository: names the form can hold, types both validators know, defaults that pass their own rules."""
	KNOWN_TYPES = ("string", "boolean", "number", "integer", "location", "schema", "array", "header")
	FORMATS = ("date", "uri", "color", "multiline")
	# names the descriptors used before the JSON Schema ones; nothing accepts them any more
	REMOVED = { "label": "title", "min": "minimum", "max": "maximum", "secret": "writeOnly" }
	REMOVED_PREDICATE = { "eq": "const", "ne": "not + const", "in": "enum" }

	@staticmethod
	def _files():
		import glob
		root = os.path.dirname(os.path.dirname(__file__))
		return root, glob.glob(os.path.join(root, "storage", "schemas", "*.json")) 			+ glob.glob(os.path.join(root, "plugins", "*", "*-info.json")) 			+ glob.glob(os.path.join(root, "datasources", "*", "*-info.json"))

	def _each_property(self):
		root, files = self._files()
		for path in files:
			with open(path, "r", encoding="utf-8") as f:
				doc = json.load(f)
			for where, props in TestDescriptors._property_lists(doc, os.path.relpath(path, root)):
				for prop in props:
					yield f"{where}/{prop['name']}", prop

	def test_names_and_types(self):
		seen = 0
		for where, prop in self._each_property():
			seen += 1
			with self.subTest(where):
				# PrimeVue Form reads a dot or a bracket in a field name as a path into the values
				self.assertFalse(any(c in prop["name"] for c in ".[]"), "a field name cannot hold . [ or ]")
				self.assertIn(prop.get("type"), self.KNOWN_TYPES)
				self.assertIn(prop.get("format", "date"), self.FORMATS)
				for old, new in self.REMOVED.items():
					self.assertNotIn(old, prop, f"`{old}` is now `{new}`")
				self.assertFalse(self._predicate_keys(prop.get("visibleIf")) & set(self.REMOVED_PREDICATE), "a visibleIf uses a removed operator")
				if prop.get("format") == "multiline":
					self.assertEqual(prop.get("type"), "string", "`multiline` is a string's format")
					self.assertNotIn("writeOnly", prop, "a secret is one line (a password input)")
				if "rows" in prop:
					self.assertEqual(prop.get("format"), "multiline", "`rows` belongs to a `multiline`")
					self.assertTrue(isinstance(prop["rows"], int) and 1 <= prop["rows"] <= 20)
				if "schemes" in prop:
					self.assertEqual(prop.get("format"), "uri", "`schemes` belongs to a `uri`")
					self.assertTrue(prop["schemes"] and all(isinstance(x, str) and x for x in prop["schemes"]))
				if "test" in prop:
					# a check the server runs on the value (the Test button): a string field, and a route of our own API
					self.assertEqual(prop.get("type"), "string")
					self.assertTrue(isinstance(prop["test"].get("url"), str) and prop["test"]["url"].startswith("/api/"), "`test.url` is a route under /api/")
				if "pattern" in prop:
					# both JavaScript and Python read it: keep to what they share (no named groups, lookbehind or inline flags)
					re.compile(prop["pattern"])
					self.assertNotRegex(prop["pattern"], r"\(\?[<P(i-]")
		self.assertGreater(seen, 20)

	@staticmethod
	def _predicate_keys(p):
		if isinstance(p, dict):
			return set(p) | set().union(*(TestDescriptorRules._predicate_keys(v) for v in p.values()), set())
		if isinstance(p, list):
			return set().union(*(TestDescriptorRules._predicate_keys(v) for v in p), set())
		return set()

	def test_defaults_pass_their_own_rules(self):
		for where, prop in self._each_property():
			if prop.get("type") == "header" or prop.get("default") is None:
				continue
			with self.subTest(where):
				own = { k: v for k, v in prop.items() if k not in ("visibleIf", "required") }
				self.assertEqual(validate_properties({ prop["name"]: prop["default"] }, [own]), [])

	ITEM_TYPES = ("string", "boolean", "number", "integer", "location")

	def test_arrays_and_settings_lookups_have_the_supported_shape(self):
		root, files = self._files()
		infos = {}
		for path in files:
			with open(path, "r", encoding="utf-8") as f:
				infos[path] = json.load(f)
		by_id = { i.get("id"): i for i in infos.values() }
		def settings_of(info: dict) -> dict:
			return { p["name"]: p for p in ((info.get("settings") or {}).get("schema") or {}).get("properties") or [] if "name" in p }
		for path, info in infos.items():
			where = os.path.relpath(path, root)
			settings_props = { p["name"]: p for p in ((info.get("settings") or {}).get("schema") or {}).get("properties") or [] if "name" in p }
			for _, prop in self._each_property_of(info, where):
				if prop.get("type") != "array":
					continue
				with self.subTest(f"{where}/{prop['name']}"):
					items = prop.get("items") or {}
					if items.get("type") == "string":
						# a multi-select: the values come from `items.enum` or the field's own lookup, and nothing else is in the items
						self.assertTrue(items.get("enum") or prop.get("lookup"), "a multi-select needs `items.enum` or a `lookup`")
						self.assertLessEqual(set(items), { "type", "enum" })
						for chosen in prop.get("default") or []:
							self.assertIn(chosen, items.get("enum") or [chosen])
						continue
					self.assertEqual(items.get("type"), "object")
					fields = items.get("properties") or []
					self.assertTrue(fields, "an array of objects lists the fields of an object")
					names = [x["name"] for x in fields]
					self.assertEqual(len(names), len(set(names)))
					if items.get("key"):
						self.assertIn(items["key"], names)
					if "action" in items:
						# a step of ours run for a saved row (it is found by its key): a route under /api/, and a button label
						action = items["action"]
						self.assertTrue(items.get("key"), "a row action finds the saved row by its key")
						self.assertTrue(isinstance(action.get("url"), str) and action["url"].startswith("/api/"))
						self.assertTrue(isinstance(action.get("label"), str) and action["label"])
					for field in fields:
						# flat scalars, checked by the rules every other field has (a row's `visibleIf` names the row's fields: TestDescriptors checks them)
						self.assertIn(field.get("type"), self.ITEM_TYPES)
						self.assertNotIn("items", field, f"{field['name']}: a list inside a row is not supported")
						if field.get("writeOnly"):
							# a secret sent back masked is matched to its stored row by the key
							self.assertTrue(items.get("key"), f"{field['name']}: a secret in a row needs `items.key`")
			for lookups in self._lookup_maps(info):
				for lname, lk in lookups.items():
					if isinstance(lk, dict) and "settings" in lk:
						with self.subTest(f"{where}/lookups/{lname}"):
							# `from` names another data source whose list is chosen from (the Reminder Overlay's calendars are the Calendar's)
							other = lk.get("from")
							if other is not None and str(other).startswith("data-"):
								# a capability: the list is its provider's (the only one installed here; the device's choice when there are more)
								providers = [i for i, d in by_id.items() if other in (d.get("features") or []) and "api" in (d.get("features") or [])]
								self.assertEqual(len(providers), 1, "`from` a capability: one provider of it supplies the list")
								other = providers[0]
							if other is not None:
								self.assertIn(other, by_id, "`from` names a descriptor")
								self.assertNotEqual(other, info.get("id"))
							target = (settings_of(by_id[other]) if other is not None and other in by_id else settings_props).get(lk["settings"])
							self.assertIsNotNone(target, "a settings lookup names an array in the same descriptor's own settings, or the one `from` names")
							self.assertEqual((target or {}).get("type"), "array")
							fields = [x["name"] for x in (((target or {}).get("items") or {}).get("properties") or [])]
							self.assertIn(lk.get("value", "name"), fields)
							self.assertIn(lk.get("label", lk.get("value", "name")), fields)

	@staticmethod
	def _lookup_maps(node):
		if isinstance(node, dict):
			if isinstance(node.get("lookups"), dict):
				yield node["lookups"]
			for v in node.values():
				yield from TestDescriptorRules._lookup_maps(v)
		elif isinstance(node, list):
			for v in node:
				yield from TestDescriptorRules._lookup_maps(v)

	@staticmethod
	def _each_property_of(info, where):
		for w, props in TestDescriptors._property_lists(info, where):
			for prop in props:
				yield w, prop

	def test_settings_default_documents_agree_with_the_property_defaults(self):
		root, files = self._files()
		for path in files:
			with open(path, "r", encoding="utf-8") as f:
				info = json.load(f)
			settings = info.get("settings") or {}
			document = settings.get("default")
			if not isinstance(document, dict):
				continue
			for prop in (settings.get("schema") or {}).get("properties") or []:
				if prop.get("type") != "header" and prop.get("default") is not None and prop["name"] in document:
					with self.subTest(f"{os.path.relpath(path, root)}/{prop['name']}"):
						self.assertEqual(document[prop["name"]], prop["default"])

def _content_item(properties, lookups=None, features=None):
	return { "info": { "features": features or [], "instanceSettings": { "schema": { "properties": properties, "lookups": lookups or {} } } } }

class TestPluginContentErrors(unittest.TestCase):
	PLUGINS = { "p": _content_item([
		{ "name": "mode", "type": "string", "enum": ["on", "off"] },
		{ "name": "dataSource", "type": "schema", "required": True, "lookup": "ds", "visibleIf": { "field": "mode", "const": "on" } },
	], { "ds": { "schema": "data-sources", "features": ["media-overlay"] } }) }
	SOURCES = {
		"overlay-source": _content_item([{ "name": "text", "type": "string", "required": True }], features=["media-overlay"]),
		"image-source": _content_item([{ "name": "text", "type": "string", "required": True }], features=["media-image"]),
	}

	def test_a_source_without_the_lookups_features_is_not_one_of_the_choices(self):
		ok = plugin_content_errors(self.PLUGINS, self.SOURCES, "p", { "mode": "on", "dataSource": "overlay-source", "text": "x" }, [])
		self.assertEqual(ok, [])
		bad = plugin_content_errors(self.PLUGINS, self.SOURCES, "p", { "mode": "on", "dataSource": "image-source", "text": "x" }, [])
		self.assertEqual(bad, [{ "path": ["content", "dataSource"], "message": "Not one of the allowed values" }])

	def test_the_fields_of_a_hidden_choice_are_not_checked(self):
		# the choice is hidden (mode is off): its data source's required "text" does not apply
		errors = plugin_content_errors(self.PLUGINS, self.SOURCES, "p", { "mode": "off", "dataSource": "overlay-source" }, [])
		self.assertEqual(errors, [])

class TestChoicesInsideChoices(unittest.TestCase):
	"""A data source can choose its own parts (the Generated Image's text and image sources): their fields are checked and filled like its own, in the one content."""
	PLUGINS = { "show": _content_item([{ "name": "dataSource", "type": "schema", "required": True, "lookup": "ds" }],
		{ "ds": { "schema": "data-sources", "features": ["layer-background"] } }) }
	def _sources(self):
		master = _content_item([
			{ "name": "prompt", "type": "string", "required": True, "default": None },
			{ "name": "rewrite", "type": "boolean", "default": True },
			{ "name": "textSource", "type": "schema", "required": True, "default": "text-a", "lookup": "text", "visibleIf": { "field": "rewrite", "const": True } },
			{ "name": "imageSource", "type": "schema", "required": True, "default": "image-a", "lookup": "image" },
		], { "text": { "schema": "data-sources", "features": ["data-ai-text"] }, "image": { "schema": "data-sources", "features": ["data-ai-image"] } }, ["layer-background"])
		master["info"].update(id="master", name="Master")
		image_a = _content_item([{ "name": "imageModel", "type": "string", "required": True, "default": "m-1" }, { "name": "quality", "type": "string", "enum": ["low", "high"], "default": "low" }], features=["api", "data-ai-image"])
		image_a["info"].update(id="image-a", name="Image A")
		text_a = _content_item([{ "name": "textModel", "type": "string", "required": True, "default": "t-1" }], features=["api", "data-ai-text"])
		text_a["info"].update(id="text-a", name="Text A")
		return { "master": master, "image-a": image_a, "text-a": text_a }

	def test_the_parts_fields_take_their_defaults_even_when_the_choice_is_a_default(self):
		filled = content_with_defaults(self.PLUGINS, self._sources(), "show", { "dataSource": "master", "prompt": "p" })
		self.assertEqual({ k: filled.get(k) for k in ("textSource", "imageSource", "textModel", "imageModel", "quality") },
			{ "textSource": "text-a", "imageSource": "image-a", "textModel": "t-1", "imageModel": "m-1", "quality": "low" })
		# a hidden choice brings none of its part's fields
		quiet = content_with_defaults(self.PLUGINS, self._sources(), "show", { "dataSource": "master", "prompt": "p", "rewrite": False })
		self.assertNotIn("textModel", quiet)

	def test_the_parts_fields_are_checked_with_flat_paths(self):
		task = { "dataSource": "master", "prompt": "p", "rewrite": True, "textSource": "text-a", "imageSource": "image-a", "textModel": "t", "imageModel": None, "quality": "mid" }
		errors = plugin_content_errors(self.PLUGINS, self._sources(), "show", task, [])
		self.assertEqual(errors, [{ "path": ["content", "imageModel"], "message": "Required" }, { "path": ["content", "quality"], "message": "Not one of the allowed values" }])
		# a hidden choice is not checked, nor are its part's fields
		self.assertEqual(plugin_content_errors(self.PLUGINS, self._sources(), "show", { **task, "rewrite": False, "textModel": None, "imageModel": "m", "quality": "low" }, []), [])

	def test_a_part_chosen_where_a_page_source_belongs_says_where_it_went(self):
		errors = plugin_content_errors(self.PLUGINS, self._sources(), "show", { "dataSource": "image-a" }, [])
		self.assertEqual(errors, [{ "path": ["content", "dataSource"], "message": "Image A is now chosen inside Master: choose Master and pick it there" }])
		# a part of the wrong kind is not a choice
		wrong = plugin_content_errors(self.PLUGINS, self._sources(), "show", { "dataSource": "master", "prompt": "p", "rewrite": True, "textSource": "image-a", "imageSource": "image-a", "imageModel": "m" }, [])
		self.assertIn({ "path": ["content", "textSource"], "message": "Not one of the allowed values" }, wrong)

class TestSettingsLookups(unittest.TestCase):
	def test_the_lookups_of_a_descriptors_settings(self):
		self.assertEqual(_settings_lookups({ "info": { "settings": None } }), {})
		lookups = { "fmt": { "items": [] } }
		self.assertEqual(_settings_lookups({ "info": { "settings": { "schema": { "lookups": lookups } } } }), lookups)

FEEDS_PROPERTY = { "name": "feeds", "type": "array", "required": False, "maxItems": 3, "items": { "type": "object", "key": "name", "properties": [
	{ "name": "name", "type": "string", "required": True },
	{ "name": "url", "type": "string", "required": True, "pattern": "^https?://" },
] } }
FEED_LOOKUPS = { "feed": { "settings": "feeds", "value": "name" } }

def _feed_source():
	"""A data source that keeps a list of feeds in its settings, and whose task picks one."""
	return { "path": "x", "info": { "id": "feed-source", "name": "Feeds", "features": ["media-image"],
		"settings": { "schema": { "properties": [FEEDS_PROPERTY] } },
		"instanceSettings": { "schema": { "lookups": FEED_LOOKUPS, "properties": [{ "name": "feed", "type": "string", "required": True, "lookup": "feed" }] } } } }

class TestSettingsLookupChoices(unittest.TestCase):
	STORED = { "feeds": [{ "name": "a", "url": "http://a" }, { "name": "b", "url": "http://b" }, { "url": "http://nameless" }, "junk"] }

	def test_the_choices_are_the_items_of_the_stored_list(self):
		self.assertEqual(settings_lookup_items(FEED_LOOKUPS["feed"], self.STORED), [{ "name": "a", "value": "a" }, { "name": "b", "value": "b" }])
		self.assertEqual(settings_lookup_items(FEED_LOOKUPS["feed"], None), [])
		self.assertEqual(settings_lookup_items(FEED_LOOKUPS["feed"], { "feeds": "x" }), [])
		self.assertEqual(settings_lookup_items({ "settings": "feeds", "value": "url", "label": "name" }, { "feeds": [{ "name": "A", "url": "u" }] }), [{ "name": "A", "value": "u" }])

	def test_a_value_must_be_one_of_the_stored_choices_even_when_there_are_none(self):
		props = [{ "name": "feed", "type": "string", "lookup": "feed" }]
		stored = resolve_settings_lookups(FEED_LOOKUPS, self.STORED)
		self.assertEqual(validate_properties({ "feed": "a" }, props, stored), [])
		self.assertEqual(validate_properties({ "feed": "gone" }, props, stored)[0]["message"], "Not one of the allowed values")
		nothing = resolve_settings_lookups(FEED_LOOKUPS, None)
		self.assertEqual(validate_properties({ "feed": "a" }, props, nothing)[0]["message"], "Not one of the allowed values")
		self.assertEqual(validate_properties({ "feed": None }, props, nothing), [])

	def test_task_content_is_checked_against_the_owners_stored_settings(self):
		source = _feed_source()
		plugins = { "p": _content_item([{ "name": "dataSource", "type": "schema", "required": True, "lookup": "ds" }], { "ds": { "schema": "data-sources", "features": ["media-image"] } }) }
		def stored(kind, ident):
			return self.STORED if (kind, ident) == ("datasource", "feed-source") else None
		ok = plugin_content_errors(plugins, { "feed-source": source }, "p", { "dataSource": "feed-source", "feed": "a" }, [], stored)
		self.assertEqual(ok, [])
		gone = plugin_content_errors(plugins, { "feed-source": source }, "p", { "dataSource": "feed-source", "feed": "gone" }, [], stored)
		self.assertEqual(gone, [{ "path": ["content", "feed"], "message": "Not one of the allowed values" }])

class TestSettingsLookupRoutes(WebApiTestBase):
	def setUp(self):
		super().setUp()
		patcher = mock.patch.object(ConfigurationManager, "enum_datasources", lambda cm_self: [_feed_source()])
		patcher.start()
		self.addCleanup(patcher.stop)
		self.write_datasource_settings("feed-source", { "feeds": [{ "name": "a", "url": "http://a" }] })

	def test_the_choices_come_from_the_stored_settings(self):
		resp = self.client.get("/api/datasources/feed-source/lookups/feed")
		self.assertEqual(resp.status_code, 200, resp.text)
		self.assertEqual(resp.json(), [{ "name": "a", "value": "a" }])

	def test_only_a_declared_settings_lookup_is_served(self):
		_error_shape(self, self.client.get("/api/datasources/feed-source/lookups/nope"), 404)
		_error_shape(self, self.client.get("/api/datasources/not-a-source/lookups/feed"), 404)
		_error_shape(self, self.client.get("/api/plugins/not-a-plugin/lookups/feed"), 404)

	def test_the_list_in_the_settings_is_validated_with_a_path_to_the_row(self):
		doc = self.client.get("/api/datasources/feed-source/settings").json()
		doc["feeds"] = [{ "name": "a", "url": "http://a" }, { "name": "a", "url": "ftp://x" }]
		body = _error_shape(self, self.client.put("/api/datasources/feed-source/settings", json=doc), 422)
		self.assertEqual(body["errors"], [
			{ "path": ["feeds", "1", "url"], "message": "Not in the expected format" },
			{ "path": ["feeds", "1", "name"], "message": "Must be unique" },
		])
		doc["feeds"] = [{ "name": "a", "url": "http://a" }, { "name": "b", "url": "https://b" }]
		self.assertEqual(self.client.put("/api/datasources/feed-source/settings", json=doc).status_code, 200)

def _calendar_like_source():
	"""A data source whose settings rows hold a secret, a field shown for one choice, and a choice from another list of the same settings."""
	return { "path": "x", "info": { "id": "rows-source", "name": "Rows", "features": ["media-image"], "settings": { "schema": {
		"lookups": { "account": { "settings": "accounts", "value": "name" } },
		"properties": [
			{ "name": "accounts", "type": "array", "required": False, "items": { "type": "object", "key": "name", "properties": [
				{ "name": "name", "type": "string", "required": True },
			] } },
			{ "name": "calendars", "type": "array", "required": False, "items": { "type": "object", "key": "name", "properties": [
				{ "name": "name", "type": "string", "required": True },
				{ "name": "auth", "type": "string", "required": True, "enum": ["none", "basic"] },
				{ "name": "password", "type": "string", "required": True, "writeOnly": True, "visibleIf": { "field": "auth", "const": "basic" } },
				{ "name": "account", "type": "string", "required": False, "lookup": "account" },
			] } },
		] } } } }

class TestRowSecrets(unittest.TestCase):
	PROPS = _calendar_like_source()["info"]["settings"]["schema"]["properties"]

	def test_the_secrets_of_rows_are_found_with_their_lists_key(self):
		secrets = secret_fields(self.PROPS)
		self.assertEqual(secrets.names, frozenset())
		self.assertEqual(secrets.rows, { "calendars": ("name", frozenset({ "password" })) })

	def test_masked_in_every_row_and_restored_from_the_row_with_the_same_key(self):
		secrets = secret_fields(self.PROPS)
		stored = { "calendars": [{ "name": "a", "password": "pa" }, { "name": "b", "password": "pb" }, { "name": "c", "password": None }] }
		shown = redact(stored, secrets)
		self.assertEqual([r["password"] for r in shown["calendars"]], [SECRET_MASK, SECRET_MASK, None])
		self.assertEqual(stored["calendars"][0]["password"], "pa", "the stored document is not changed")
		# moved, one left out, one with a new value, and one whose secret was omitted
		back = { "calendars": [{ "name": "b", "password": SECRET_MASK }, { "name": "a" }, { "name": "c", "password": "new" }] }
		restored = restore_secrets(back, stored, secrets)
		self.assertEqual([r["password"] for r in restored["calendars"]], ["pb", "pa", "new"])
		self.assertEqual(unrestored_masks(restored, secrets), [])

	def test_a_renamed_row_cannot_be_matched_and_must_be_typed_again(self):
		secrets = secret_fields(self.PROPS)
		stored = { "calendars": [{ "name": "a", "password": "pa" }] }
		restored = restore_secrets({ "calendars": [{ "name": "renamed", "password": SECRET_MASK }] }, stored, secrets)
		self.assertEqual(unrestored_masks(restored, secrets), [{ "path": ["calendars", "0", "password"], "message": "Enter the key" }])

	def test_a_hidden_field_of_a_row_is_stored_as_null(self):
		doc = { "calendars": [{ "name": "a", "auth": "none", "password": "left over" }, { "name": "b", "auth": "basic", "password": "p" }] }
		self.assertEqual([r["password"] for r in null_hidden(doc, self.PROPS)["calendars"]], [None, "p"])

class TestRowSettingsRoutes(WebApiTestBase):
	def setUp(self):
		super().setUp()
		patcher = mock.patch.object(ConfigurationManager, "enum_datasources", lambda cm_self: [_calendar_like_source()])
		patcher.start()
		self.addCleanup(patcher.stop)
		self.write_datasource_settings("rows-source", { "accounts": [{ "name": "home" }], "calendars": [
			{ "name": "a", "auth": "basic", "password": "secret-a", "account": "home" },
		] })

	def stored(self) -> dict:
		_, doc = self.cm.datasource_manager("rows-source").open().get()
		return doc

	def test_a_row_secret_is_never_sent_and_is_kept_when_sent_back_masked(self):
		doc = self.client.get("/api/datasources/rows-source/settings").json()
		self.assertNotIn("secret-a", json.dumps(doc))
		self.assertEqual(doc["calendars"][0]["password"], SECRET_MASK)
		doc["calendars"].insert(0, { "name": "b", "auth": "none", "password": None, "account": None })
		self.assertEqual(self.client.put("/api/datasources/rows-source/settings", json=doc).status_code, 200)
		self.assertEqual([(r["name"], r["password"]) for r in self.stored()["calendars"]], [("b", None), ("a", "secret-a")])

	def test_a_renamed_row_with_a_masked_secret_is_422_at_the_row(self):
		doc = self.client.get("/api/datasources/rows-source/settings").json()
		doc["calendars"][0]["name"] = "renamed"
		body = _error_shape(self, self.client.put("/api/datasources/rows-source/settings", json=doc), 422)
		self.assertEqual(body["errors"], [{ "path": ["calendars", "0", "password"], "message": "Enter the key" }])
		self.assertEqual(self.stored()["calendars"][0]["password"], "secret-a")

	def test_a_row_chooses_from_another_list_of_the_settings_being_saved(self):
		doc = self.client.get("/api/datasources/rows-source/settings").json()
		doc["calendars"][0]["account"] = "work"
		body = _error_shape(self, self.client.put("/api/datasources/rows-source/settings", json=doc), 422)
		self.assertEqual(body["errors"], [{ "path": ["calendars", "0", "account"], "message": "Not one of the allowed values" }])
		# added in the same save: the choice is there
		doc["accounts"].append({ "name": "work" })
		self.assertEqual(self.client.put("/api/datasources/rows-source/settings", json=doc).status_code, 200)
		resp = self.client.get("/api/datasources/rows-source/lookups/account")
		self.assertEqual(resp.json(), [{ "name": "home", "value": "home" }, { "name": "work", "value": "work" }])

class TestSettingsValidation(WebApiTestBase):
	def test_put_out_of_range_and_unknown_choice_are_422_with_the_field_path(self):
		doc = self.client.get("/api/settings/theme").json()
		doc["fontScale"] = 4
		body = _error_shape(self, self.client.put("/api/settings/theme", json=doc), 422)
		self.assertEqual(body["errors"][0], { "path": ["fontScale"], "message": "Maximum 1.4" })
		doc = self.client.get("/api/settings/system").json()
		doc["timeFormat"] = "9h"
		body = _error_shape(self, self.client.put("/api/settings/system", json=doc), 422)
		self.assertEqual(body["errors"][0]["path"], ["timeFormat"])

class TestSchemaCaching(WebApiTestBase):
	def test_a_schema_is_revalidated_not_kept(self):
		resp = self.client.get("/api/schemas/theme")
		self.assertEqual(resp.status_code, 200)
		self.assertEqual(resp.headers["cache-control"], "no-cache")
		self.assertEqual(resp.json()["schema"], self.cm.read_schema("theme")["schema"])

class TestPaletteRoute(WebApiTestBase):
	"""The Theme tab's swatches are the device's own palette for the values in the form."""
	def test_every_role_is_computed_as_the_device_does(self):
		from ..model.theme import Palette, resolve
		settings = { "preset": "warm", "background": "black" }
		resp = self.client.post("/api/theme/palette", json=settings)
		self.assertEqual(resp.status_code, 200, resp.text)
		body = resp.json()
		self.assertEqual((body["inkSet"], body["confirmed"]), ("spectra6", False))
		roles = body["roles"]
		self.assertEqual([r["name"] for r in roles], Palette.roles())
		computed, _, _ = resolve(settings, "spectra6")
		self.assertEqual({ r["name"]: r["ink"] for r in roles }["text-primary"], computed.text_primary)
		self.assertEqual({ r["name"]: r["drive"] for r in roles }["bg-page"], "#000000")
		self.assertTrue(all(r["appearance"].startswith("#") and len(r["appearance"]) == 7 for r in roles))

	def test_values_that_are_not_valid_read_as_the_defaults(self):
		self.assertEqual(self.client.post("/api/theme/palette", json={ "preset": "nope", "background": 5 }).json(), self.client.post("/api/theme/palette", json={}).json())

class TestInksRoute(WebApiTestBase):
	"""Before the display has started the panel's inks are a guess from the display settings, and say so."""
	def test_guess_from_the_settings(self):
		resp = self.client.get("/api/display/inks")
		self.assertEqual(resp.status_code, 200, resp.text)
		body = resp.json()
		self.assertIs(body["confirmed"], False)
		self.assertEqual(body["inkSet"], "spectra6")
		self.assertEqual([i["name"] for i in body["inks"]], ["black", "white", "red", "yellow", "blue", "green"])
		self.assertEqual(body["inks"][2]["drive"], "#ff0000")

	def test_the_waveshare_models_and_the_mock_setting(self):
		from ..web.routers.display import guessed_ink_set
		self.assertEqual(guessed_ink_set({ "display_type": "waveshare", "model": "epd1in54c" }), "bwy")
		self.assertEqual(guessed_ink_set({ "display_type": "waveshare", "model": "epd7in5_V2" }), "bw")
		self.assertEqual(guessed_ink_set({ "display_type": "mock", "inks": "bwr" }), "bwr")
		self.assertEqual(guessed_ink_set(None), "spectra6")

class TestFontsRoute(WebApiTestBase):
	"""The theme preview loads the shipped fonts; the file comes from our table, never from the URL."""
	def test_a_shipped_font_is_served(self):
		for family, weight in (("Lexend", "normal"), ("Lexend", "bold"), ("DSEG7", "normal"), ("Atkinson Hyperlegible", "bold"), ("Fira Sans", "bold"), ("Barlow Semi Condensed", "bold")):
			with self.subTest(family=family, weight=weight):
				resp = self.client.get(f"/api/fonts/{family}", params={ "weight": weight })
				self.assertEqual(resp.status_code, 200)
				self.assertEqual(resp.headers["content-type"], "font/ttf")
				self.assertGreater(len(resp.content), 1000)

	def test_anything_else_is_not_found(self):
		for family in ("Comic Sans", "..", "%2e%2e%2fschemas", "lexend"):
			with self.subTest(family=family):
				self.assertEqual(self.client.get(f"/api/fonts/{family}").status_code, 404)
		# an unknown weight is the family's first face
		self.assertEqual(self.client.get("/api/fonts/Bitter", params={ "weight": "../../x" }).status_code, 200)

class TestNonFiniteNumbers(WebApiTestBase):
	"""Starlette's JSON parser accepts NaN, Infinity and 1e999; a stored NaN made every later GET a 500 (JSONResponse refuses it)."""
	RAW = '{"preset": "classic", "fontScale": %s}'

	def _put_raw(self, text: str):
		return self.client.put("/api/settings/theme", content=text.encode(), headers={ "content-type": "application/json" })

	def test_declared_number_rejects_non_finite(self):
		before = self.client.get("/api/settings/theme").json()
		for literal in ("NaN", "Infinity", "-Infinity", "1e999"):
			with self.subTest(literal):
				body = _error_shape(self, self._put_raw(self.RAW % literal), 422)
				self.assertEqual(body["errors"][0], { "path": ["fontScale"], "message": "Must be a finite number" })
		# nothing was stored, so the settings are still readable
		after = self.client.get("/api/settings/theme")
		self.assertEqual(after.status_code, 200, after.text)
		self.assertEqual(after.json()["_rev"], before["_rev"])

	def test_unknown_and_nested_keys_reject_non_finite(self):
		doc = self.client.get("/api/settings/theme").json()
		text = json.dumps(doc)[:-1] + ', "extra": NaN, "deep": {"list": [1, Infinity]}}'
		body = _error_shape(self, self._put_raw(text), 422)
		paths = [e["path"] for e in body["errors"]]
		self.assertIn(["extra"], paths)
		self.assertIn(["deep", "list", "1"], paths)
		self.assertTrue(all(e["message"] == "Must be a finite number" for e in body["errors"]))
		self.assertEqual(self.client.get("/api/settings/theme").status_code, 200)

class TestPluginsAndDatasources(WebApiTestBase):
	def test_lists(self):
		plugins = self.client.get("/api/plugins/list").json()
		datasources = self.client.get("/api/datasources/list").json()
		self.assertIn("slide-show", {p["id"] for p in plugins})
		self.assertIn("openai-image", {d["id"] for d in datasources})

	def test_unknown_ids_are_404_and_create_nothing(self):
		before = sorted(os.listdir(self.storage))
		evil = ("nope", "..", "%2e%2e", "..%2f..%2fevil", "..%5c..%5cevil", "x%00y")
		for ident in evil:
			for kind in ("plugins", "datasources"):
				_error_shape(self, self.client.get(f"/api/{kind}/{ident}/settings"), 404)
				_error_shape(self, self.client.put(f"/api/{kind}/{ident}/settings", json={"a": 1}), 404)
		self.assertEqual(sorted(os.listdir(self.storage)), before)
		self.assertFalse(os.path.exists(os.path.join(self.tmp.name, "evil")))

	def test_unknown_ids_are_not_echoed_back(self):
		probe = "zz-probe-zz"
		for url in (f"/api/plugins/{probe}/settings", f"/api/datasources/{probe}/settings", f"/api/settings/{probe}", f"/api/schemas/{probe}"):
			resp = self.client.get(url)
			self.assertEqual(resp.status_code, 404, url)
			self.assertNotIn(probe, resp.text, url)

	def test_datasource_settings_round_trip(self):
		self.write_datasource_settings("wikipedia-potd", {"contentCacheHours": 24, "contentCacheMB": 64, "staleDays": 30})
		resp = self.client.get("/api/datasources/wikipedia-potd/settings")
		self.assertEqual(resp.status_code, 200, resp.text)
		doc = resp.json()
		self.assertEqual(doc["_id"], "datasource-wikipedia-potd-settings")
		doc["contentCacheHours"] = 12
		self.assertEqual(self.client.put("/api/datasources/wikipedia-potd/settings", json=doc).status_code, 200)
		self.assertEqual(self.client.get("/api/datasources/wikipedia-potd/settings").json()["contentCacheHours"], 12)

	def test_missing_settings_is_404_and_first_save_needs_no_rev(self):
		# a plugin with no stored settings.json yet
		for ident in ("clock",):
			settings_file = os.path.join(self.storage, "datasources", ident, "settings.json")
			if os.path.exists(settings_file):
				os.remove(settings_file)
			cob = self.cm.find(settings_file)
			if cob is not None:
				cob.evict()
			resp = self.client.get(f"/api/datasources/{ident}/settings")
			body = _error_shape(self, resp, 404)
			self.assertIsNone(body["rev"])
			resp = self.client.put(f"/api/datasources/{ident}/settings", json={"x": 1})
			self.assertEqual(resp.status_code, 200, resp.text)

	def test_secrets_are_masked_and_kept(self):
		url = "/api/datasources/openai-api/settings"
		settings_file = self.write_datasource_settings("openai-api", {"apiKey": "sk-test-1", "modelsCacheHours": 24, "staleDays": 30})

		doc = self.client.get(url).json()
		self.assertEqual(doc["apiKey"], SECRET_MASK)
		self.assertNotIn("sk-test-1", json.dumps(doc))

		# saving the masked value back keeps the stored secret
		self.assertEqual(self.client.put(url, json=doc).status_code, 200)
		with open(settings_file) as f:
			self.assertEqual(json.load(f)["apiKey"], "sk-test-1")

		# omitting it keeps it too
		doc = self.client.get(url).json()
		doc.pop("apiKey")
		self.assertEqual(self.client.put(url, json=doc).status_code, 200)
		with open(settings_file) as f:
			self.assertEqual(json.load(f)["apiKey"], "sk-test-1")

		# a new value replaces it
		doc = self.client.get(url).json()
		doc["apiKey"] = "sk-test-2"
		self.assertEqual(self.client.put(url, json=doc).status_code, 200)
		with open(settings_file) as f:
			self.assertEqual(json.load(f)["apiKey"], "sk-test-2")
		self.assertEqual(self.client.get(url).json()["apiKey"], SECRET_MASK)

	def test_a_value_the_schema_does_not_declare_is_masked(self):
		# a key left by a setting that moved away (the OpenAI Image's key went to the OpenAI provider): its schema no longer marks it write-only
		self.write_datasource_settings("openai-image", { "apiKey": "sk-left-behind", "empty": "" })
		resp = self.client.get("/api/datasources/openai-image/settings")
		self.assertNotIn("sk-left-behind", resp.text)
		self.assertEqual((resp.json()["apiKey"], resp.json()["empty"]), (SECRET_MASK, ""))

class TestSecretMaskOnFirstSave(WebApiTestBase):
	URL = "/api/datasources/openai-api/settings"

	def _no_stored_settings(self):
		settings_file = self.write_datasource_settings("openai-api", {})
		os.remove(settings_file)
		cob = self.cm.find(settings_file)
		if cob is not None:
			cob.evict()
		return settings_file

	def test_the_literal_mask_is_not_stored_as_a_secret(self):
		settings_file = self._no_stored_settings()
		body = _error_shape(self, self.client.put(self.URL, json={ "apiKey": SECRET_MASK }), 422)
		self.assertEqual(body["errors"][0], { "path": ["apiKey"], "message": "Enter the key" })
		self.assertFalse(os.path.exists(settings_file))

	def test_the_literal_mask_is_refused_when_the_stored_settings_have_no_key(self):
		self.write_datasource_settings("openai-api", { "other": 1 })
		doc = self.client.get(self.URL).json()
		doc["apiKey"] = SECRET_MASK
		_error_shape(self, self.client.put(self.URL, json=doc), 422)

	def test_a_first_save_with_a_real_key_is_stored(self):
		self._no_stored_settings()
		self.assertEqual(self.client.put(self.URL, json={ "apiKey": "sk-new", "modelsCacheHours": 24, "staleDays": 30 }).status_code, 200)

class TestSchemaFile(WebApiTestBase):
	def test_a_missing_schema_file_is_the_uniform_404(self):
		os.remove(os.path.join(self.storage, "schemas", "theme.json"))
		body = _error_shape(self, self.client.get("/api/schemas/theme"), 404)
		self.assertIn("id", body)

class TestFactoryDefaults(WebApiTestBase):
	def test_factory_system_defaults_are_valid_and_listed(self):
		# a fresh install saves its defaults unchanged, so each default must be a value the form can show
		schema_path = os.path.join(os.path.dirname(__file__), "..", "storage", "schemas", "system.json")
		with open(schema_path, "r", encoding="utf-8") as f:
			schema = json.load(f)
		defaults = schema["default"]
		self.assertEqual(validate_properties(defaults, schema["schema"]["properties"], schema["schema"]["lookups"]), [])
		zones = {x["value"] for x in self.client.get("/api/lookups/timezone").json()}
		self.assertIn(defaults["timezoneName"], zones)

class TestLookups(WebApiTestBase):
	def test_lookups(self):
		tz = self.client.get("/api/lookups/timezone").json()
		self.assertIn("America/New_York", {x["value"] for x in tz})
		self.assertEqual({x["value"] for x in self.client.get("/api/lookups/locale").json()}, {"en-US", "es-ES", "fr-FR", "de-DE"})

	def test_the_providers_of_a_capability(self):
		# the device's choice of weather provider lists the providers of `data-weather`, and only a capability of our own list is asked about
		# not set up (no key yet): it is listed, and says so; with a key it is set up
		# Open-Meteo needs no key: it is set up as installed
		self.assertEqual(self.client.get("/api/lookups/providers/data-weather").json(), [{ "name": "Open-Meteo", "value": "open-meteo-api", "ready": True },
			{ "name": "OpenWeatherMap (not set up)", "value": "openweathermap-api", "ready": False }])
		self.write_datasource_settings("openweathermap-api", { "apiKey": "k-123" })
		self.assertEqual(self.client.get("/api/lookups/providers/data-weather").json()[1], { "name": "OpenWeatherMap", "value": "openweathermap-api", "ready": True })
		# the calendar provider is set up once it has a calendar or a holiday set
		self.assertEqual([x["ready"] for x in self.client.get("/api/lookups/providers/data-calendar").json()], [False])
		self.write_datasource_settings("calendar-sources", { "calendars": [], "holidays": [{ "name": "US", "country": "US" }] })
		self.assertEqual(self.client.get("/api/lookups/providers/data-calendar").json(), [{ "name": "Calendar Sources", "value": "calendar-sources", "ready": True }])
		self.assertEqual({x["value"] for x in self.client.get("/api/lookups/providers/data-ai-image").json()}, { "openai-image", "google-image" })
		resp = self.client.get("/api/lookups/providers/..%2Fsettings")
		self.assertEqual(resp.status_code, 404)
		self.assertNotIn("settings", resp.json()["message"])
		self.assertEqual(self.client.get("/api/lookups/providers/layer-overlay").status_code, 404)

	def test_plugin_contributed_router(self):
		resp = self.client.get("/api/datasource/newspaper/lookups/newspaperSlug")
		self.assertEqual(resp.status_code, 200)
		self.assertTrue(all({"name", "value"} <= x.keys() for x in resp.json()))

	def test_a_search_lookup_answers_what_the_text_finds(self):
		# the lookup's `search`: the typed text is `q`; it finds a paper by its name, its city or its slug, ignoring case, at most MOST_FOUND
		from ..datasources.newspaper.api import MOST_FOUND
		from ..datasources.newspaper.constants import NEWSPAPERS
		def found(q: str) -> list[str]:
			return [x["value"] for x in self.client.get("/api/datasource/newspaper/lookups/newspaperSlug", params={ "q": q }).json()]
		self.assertIn("ny_nyt", found("NEW YORK TIMES"))
		self.assertEqual(found("ny_nyt"), ["ny_nyt"])
		self.assertIn("co_tg", found("colorado springs"))
		self.assertEqual(found("no paper is called this"), [])
		# no text: every paper, as before the search existed
		self.assertEqual(len(found("  ")), len(NEWSPAPERS))
		self.assertLessEqual(len(found("a")), MOST_FOUND)

class TestSchedule(WebApiTestBase):
	def test_lists(self):
		pl = self.client.get("/api/schedule/playlist/list").json()
		self.assertTrue(pl["success"])
		self.assertGreater(len(pl["playlists"]), 0)
		self.assertTrue(all("_rev" in p for p in pl["playlists"]))
		tl = self.client.get("/api/schedule/timer/list").json()
		self.assertTrue(tl["success"])
		self.assertGreater(len(tl["timed"]), 0)

	def test_lists_are_empty_not_errors_without_schedules(self):
		for name in os.listdir(os.path.join(self.storage, "schedules")):
			os.remove(os.path.join(self.storage, "schedules", name))
		self.assertEqual(self.client.get("/api/schedule/playlist/list").json(), {"success": True, "playlists": []})
		self.assertEqual(self.client.get("/api/schedule/timer/list").json(), {"success": True, "timed": []})
		render = self.client.get("/api/schedule/tasks/render").json()
		self.assertTrue(render["success"])
		self.assertEqual(render["render"], [])

	def test_render(self):
		resp = self.client.get("/api/schedule/tasks/render", params={"start": "2026-01-05", "days": 2})
		self.assertEqual(resp.status_code, 200, resp.text)
		doc = resp.json()
		self.assertEqual(doc["days"], 2)
		self.assertTrue(doc["start_ts"].startswith("2026-01-05T00:00:00"))
		self.assertGreater(len(doc["render"]), 0)
		self.assertTrue({"schedule", "id", "scheduled_time"} <= doc["render"][0].keys())

	def test_render_validates_parameters(self):
		for params in ({"days": 0}, {"days": 100000}, {"days": "x"}, {"start": "not-a-date"}):
			_error_shape(self, self.client.get("/api/schedule/tasks/render", params=params), 422)

class TestScheduleRender(WebApiTestBase):
	"""The render endpoint over schedules the test writes itself (the CI storage has no other timer tasks to rely on)."""
	def _item(self, ident: str, trigger, enabled: bool = True) -> dict:
		return { "id": ident, "enabled": enabled, "title": f"Title {ident}", "task": { "plugin_name": "p", "content": {} }, "trigger": trigger }

	def _write_tasks(self, items: list[dict]) -> None:
		folder = os.path.join(self.storage, "schedules")
		for name in os.listdir(folder):
			os.remove(os.path.join(folder, name))
		with open(os.path.join(folder, "tasks.json"), "w", encoding="utf-8") as f:
			json.dump({ "_schema": "urn:inky:storage:schedule:tasks:1", "id": "rt", "name": "Render", "items": items }, f)

	def _set_timezone(self, name: str) -> None:
		doc = self.client.get("/api/settings/system").json()
		doc["timezoneName"] = name
		resp = self.client.put("/api/settings/system", json=doc)
		self.assertEqual(resp.status_code, 200, resp.text)

	def _at(self, hour: int, minute: int, days=None) -> dict:
		return { "on_startup": False, "day": { "type": "dayofweek", "days": days if days is not None else [0,1,2,3,4,5,6] }, "time": { "type": "specific", "hour": hour, "minute": minute } }

	def test_disabled_items_are_not_rendered(self):
		self._write_tasks([self._item("on", self._at(9, 0)), self._item("off", self._at(10, 0), enabled=False)])
		doc = self.client.get("/api/schedule/tasks/render", params={ "start": "2026-01-05", "days": 2 }).json()
		self.assertEqual({r["id"] for r in doc["render"]}, {"on"})
		self.assertNotIn("off", [x["id"] for x in doc["not_render"]])

	def test_the_response_names_the_zone_the_times_are_in(self):
		self._write_tasks([self._item("a", self._at(9, 0))])
		self._set_timezone("Asia/Kolkata")
		doc = self.client.get("/api/schedule/tasks/render", params={ "start": "2026-01-05", "days": 1 }).json()
		self.assertEqual(doc["timezone"], "Asia/Kolkata")
		self.assertTrue(doc["start_ts"].endswith("+05:30"))
		self.assertTrue(doc["render"][0]["scheduled_time"].endswith("+05:30"))

	def test_weekday_numbering_matches_the_ui(self):
		# 2026-01-04 is a Sunday: day 0
		self._write_tasks([self._item("sun", self._at(9, 0, [0])), self._item("mon", self._at(9, 0, [1]))])
		doc = self.client.get("/api/schedule/tasks/render", params={ "start": "2026-01-04", "days": 2 }).json()
		got = {(r["id"], r["scheduled_time"][:10]) for r in doc["render"]}
		self.assertEqual(got, {("sun", "2026-01-04"), ("mon", "2026-01-05")})

	def test_one_bad_trigger_is_reported_and_the_rest_render(self):
		bad_hours = { "on_startup": False, "day": { "type": "dayofweek", "days": [0,1,2,3,4,5,6] }, "time": { "type": "hourofday", "hours": [25], "minutes": [0] } }
		bad_minutes = { "on_startup": False, "day": { "type": "dayofweek", "days": [0,1,2,3,4,5,6] }, "time": { "type": "hourofday", "hours": [9], "minutes": [60] } }
		bad_days = { "on_startup": False, "day": { "type": "dayofweek", "days": "monday" }, "time": { "type": "specific", "hour": 1, "minute": 0 } }
		no_day = { "on_startup": False, "time": { "type": "specific", "hour": 1, "minute": 0 } }
		self._write_tasks([
			self._item("good", self._at(9, 0)), self._item("h", bad_hours), self._item("m", bad_minutes),
			self._item("d", bad_days), self._item("nd", no_day), self._item("junk", "nonsense")  # type: ignore
		])
		with self.assertLogs("python.web.routers.schedule", level="WARNING"):
			resp = self.client.get("/api/schedule/tasks/render", params={ "start": "2026-01-05", "days": 1 })
		self.assertEqual(resp.status_code, 200, resp.text)
		doc = resp.json()
		self.assertEqual({r["id"] for r in doc["render"]}, {"good"})
		self.assertEqual({x["id"] for x in doc["invalid"]}, {"h", "m", "d", "nd", "junk"})
		for x in doc["invalid"]:
			self.assertTrue(x["message"])
			self.assertEqual(x["schedule"], "rt")

	def test_dst_gap_time_is_not_printed_with_a_bogus_offset(self):
		self._set_timezone("America/New_York")
		self._write_tasks([self._item("gap", self._at(2, 30))])
		doc = self.client.get("/api/schedule/tasks/render", params={ "start": "2024-03-10", "days": 2 }).json()
		times = [r["scheduled_time"] for r in doc["render"]]
		self.assertEqual(times, ["2024-03-10T03:30:00-04:00", "2024-03-11T02:30:00-04:00"])
		self.assertEqual(doc["start_ts"], "2024-03-10T00:00:00-05:00")
		self.assertEqual(doc["end_ts"], "2024-03-12T00:00:00-04:00")

	def test_start_with_an_offset_is_converted_to_the_system_zone(self):
		self._set_timezone("America/New_York")
		self._write_tasks([self._item("a", self._at(9, 0))])
		# 01:00 UTC on the 11th is 21:00 on the 10th in New York
		doc = self.client.get("/api/schedule/tasks/render", params={ "start": "2024-03-11T01:00:00+00:00", "days": 1 }).json()
		self.assertEqual(doc["start_ts"], "2024-03-10T00:00:00-05:00")
		self.assertTrue(doc["render"][0]["scheduled_time"].startswith("2024-03-10T09:00:00"))

	def test_start_time_without_an_offset_is_422_but_a_day_needs_none(self):
		self._set_timezone("America/New_York")
		self._write_tasks([self._item("a", self._at(9, 0))])
		for start in ("2024-03-10T09:00:00", "2024-03-10 09:00", "nonsense", "2024-03-1"):
			with self.subTest(start):
				_error_shape(self, self.client.get("/api/schedule/tasks/render", params={ "start": start, "days": 1 }), 422)
		for start in ("2024-03-10", "2024-03-10T09:00:00-05:00", "2024-03-10T14:00:00Z"):
			with self.subTest(start):
				doc = self.client.get("/api/schedule/tasks/render", params={ "start": start, "days": 1 }).json()
				self.assertEqual(doc["start_ts"], "2024-03-10T00:00:00-05:00")

	def test_every_instant_in_the_render_response_has_an_offset(self):
		self._set_timezone("America/New_York")
		self._write_tasks([self._item("a", self._at(9, 0))])
		doc = self.client.get("/api/schedule/tasks/render", params={ "start": "2024-03-09", "days": 3 }).json()
		for text in [doc["start_ts"], doc["end_ts"], *[r["scheduled_time"] for r in doc["render"]]]:
			self.assertIsNotNone(datetime.fromisoformat(text).utcoffset(), text)

	def test_out_of_range_start_is_422_not_500(self):
		self._write_tasks([self._item("a", self._at(9, 0))])
		for start in ("9999-12-31", "9999-12-31T23:59:59+00:00", "0001-01-01", "0001-01-01T00:00:00-12:00"):
			resp = self.client.get("/api/schedule/tasks/render", params={ "start": start, "days": 62 })
			_error_shape(self, resp, 422)

class TestErrorsAndAuth(WebApiTestBase):
	def test_unknown_api_path_is_json_404(self):
		_error_shape(self, self.client.get("/api/nope"), 404)

	def test_unhandled_error_hides_details(self):
		with mock.patch.object(ConfigurationManager, "settings_manager", side_effect=RuntimeError("secret path /etc/x")):
			body = _error_shape(self, self.client.get("/api/settings/system"), 500)
		self.assertNotIn("secret path", json.dumps(body))

	def test_not_ready_without_container(self):
		self.app.state.root_container = None
		_error_shape(self, self.client.get("/api/settings/system"), 503)

class TestToken(WebApiTestBase):
	token = "t0ken"

	def test_requires_bearer_token(self):
		_error_shape(self, self.client.get("/api/settings/system"), 401)
		_error_shape(self, self.client.get("/api/settings/system", headers={"Authorization": "Bearer wrong"}), 401)
		_error_shape(self, self.client.get("/api/settings/system", headers={"Authorization": "Basic t0ken"}), 401)
		_error_shape(self, self.client.put("/api/settings/system", json={}), 401)
		ok = self.client.get("/api/settings/system", headers={"Authorization": "Bearer t0ken"})
		self.assertEqual(ok.status_code, 200)

	def test_docs_need_the_token_too(self):
		for url in ("/api/docs", "/api/openapi.json"):
			with self.subTest(url):
				_error_shape(self, self.client.get(url), 401)
				self.assertEqual(self.client.get(url, headers={ "Authorization": "Bearer t0ken" }).status_code, 200)

	def test_docs_open_with_a_session_cookie(self):
		self.assertEqual(self.client.post("/api/session", headers={ "Authorization": "Bearer t0ken" }).status_code, 200)
		self.assertEqual(self.client.get("/api/openapi.json").status_code, 200)
		self.assertEqual(self.client.get("/api/docs").status_code, 200)

class TestDocsWithoutAToken(WebApiTestBase):
	def test_docs_stay_open(self):
		self.assertEqual(self.client.get("/api/docs").status_code, 200)
		self.assertIn("paths", self.client.get("/api/openapi.json").json())

class TestSessions(WebApiTestBase):
	"""The web app signs in once and the server remembers it; the browser holds only an HttpOnly cookie."""
	token = "t0ken"
	BEARER = {"Authorization": "Bearer t0ken"}

	def sign_in(self):
		resp = self.client.post("/api/session", headers=self.BEARER)
		self.assertEqual(resp.status_code, 200, resp.text)
		return resp

	def test_sign_in_sets_a_cookie_scripts_cannot_read(self):
		cookie = self.sign_in().headers["set-cookie"]
		self.assertTrue(cookie.startswith("eink_session="))
		attributes = [a.strip().lower() for a in cookie.split(";")[1:]]
		self.assertIn("httponly", attributes)
		self.assertIn("samesite=strict", attributes)
		self.assertIn("path=/api", attributes)
		self.assertTrue(any(a.startswith("max-age=") for a in attributes))
		# plain HTTP is normal on a home network: a Secure cookie would never come back
		self.assertNotIn("secure", attributes)

	def test_the_cookie_alone_opens_the_api(self):
		_error_shape(self, self.client.get("/api/settings/system"), 401)
		self.sign_in()
		self.client.headers.pop("Authorization", None)
		self.assertEqual(self.client.get("/api/settings/system").status_code, 200)
		doc = self.client.get("/api/settings/system").json()
		self.assertEqual(self.client.put("/api/settings/system", json=doc).status_code, 200)

	def test_the_cookie_is_marked_secure_over_https(self):
		with TestClient(self.app, base_url="https://testserver") as https:
			cookie = https.post("/api/session", headers=self.BEARER).headers["set-cookie"]
		self.assertIn("secure", [a.strip().lower() for a in cookie.split(";")[1:]])

	def test_a_wrong_or_missing_token_starts_nothing(self):
		for headers in ({}, {"Authorization": "Bearer nope"}, {"Authorization": "Basic t0ken"}):
			resp = self.client.post("/api/session", headers=headers)
			_error_shape(self, resp, 401)
			self.assertNotIn("set-cookie", resp.headers)
		_error_shape(self, self.client.get("/api/settings/system"), 401)

	def test_an_unknown_cookie_is_refused(self):
		self.client.cookies.set("eink_session", "not-a-session", path="/api")
		_error_shape(self, self.client.get("/api/settings/system"), 401)

	def test_signing_out_ends_the_session(self):
		self.sign_in()
		self.assertEqual(self.client.get("/api/settings/system").status_code, 200)
		sid = self.client.cookies.get("eink_session")
		resp = self.client.delete("/api/session")
		self.assertEqual(resp.status_code, 200)
		self.assertIn("max-age=0", resp.headers["set-cookie"].lower())
		# the old ID is dead on the server even if somebody kept it
		self.client.cookies.clear()
		self.client.cookies.set("eink_session", sid, path="/api")
		_error_shape(self, self.client.get("/api/settings/system"), 401)

	def test_a_session_expires(self):
		now = [1000.0]
		self.app.state.sessions = SessionStore(ttl_seconds=60, clock=lambda: now[0])
		self.sign_in()
		self.assertEqual(self.client.get("/api/settings/system").status_code, 200)
		now[0] += 61
		_error_shape(self, self.client.get("/api/settings/system"), 401)

	def test_the_bearer_token_still_works_for_scripts(self):
		self.assertEqual(self.client.get("/api/settings/system", headers=self.BEARER).status_code, 200)

class TestSessionsWithoutAToken(WebApiTestBase):
	def test_nothing_to_sign_in_to(self):
		resp = self.client.post("/api/session")
		self.assertEqual(resp.json(), {"success": True, "required": False})
		self.assertNotIn("set-cookie", resp.headers)

class TestSessionStore(unittest.TestCase):
	def test_ids_are_unique_and_unguessable(self):
		store = SessionStore()
		ids = {store.create() for _ in range(20)}
		self.assertEqual(len(ids), 20)
		self.assertTrue(all(len(i) >= 40 for i in ids))
		self.assertFalse(store.valid(None))
		self.assertFalse(store.valid(""))
		self.assertFalse(store.valid("guess"))

	def test_the_oldest_are_dropped_when_there_are_too_many(self):
		now = [0.0]
		store = SessionStore(max_sessions=3, clock=lambda: now[0])
		first = store.create()
		now[0] += 1
		others = []
		for _ in range(3):
			others.append(store.create())
			now[0] += 1
		self.assertFalse(store.valid(first))
		self.assertTrue(all(store.valid(s) for s in others))

class TestWebApp(unittest.TestCase):
	"""The built web app in Vite's default layout: index.html and public/ files at the root, bundles in assets/."""
	def setUp(self):
		self.tmp = tempfile.TemporaryDirectory()
		self.dist = os.path.join(self.tmp.name, "dist")
		os.makedirs(os.path.join(self.dist, "assets"))
		files = {
			"index.html": "<html>spa</html>",
			"logo.svg": "<svg>logo</svg>",
			os.path.join("assets", "a-1234.js"): "console.log(1)",
		}
		for name, text in files.items():
			with open(os.path.join(self.dist, name), "w") as f:
				f.write(text)
		with open(os.path.join(self.tmp.name, "secret.txt"), "w") as f:
			f.write("not served")
		self.client = TestClient(create_app(WebSettings(app_path=self.dist)))
	def tearDown(self):
		self.client.close()
		self.tmp.cleanup()

	def test_spa_fallback(self):
		for path in ("/", "/settings", "/some/deep/route"):
			resp = self.client.get(path)
			self.assertEqual(resp.status_code, 200)
			self.assertIn("spa", resp.text)

	def test_serves_public_files_from_the_root_and_assets(self):
		logo = self.client.get("/logo.svg")
		self.assertEqual(logo.status_code, 200)
		self.assertEqual(logo.text, "<svg>logo</svg>")
		self.assertEqual(logo.headers["content-type"].split(";")[0], "image/svg+xml")
		asset = self.client.get("/assets/a-1234.js")
		self.assertEqual(asset.text, "console.log(1)")
		self.assertIn("immutable", asset.headers["cache-control"])
		self.assertNotIn("immutable", logo.headers.get("cache-control", ""))
		# index.html names this build's bundles: never kept without asking, or an update is not seen (an old tab ran the old app)
		for path in ("/", "/index.html", "/some/deep/route", "/logo.svg"):
			with self.subTest(path):
				self.assertEqual(self.client.get(path).headers.get("cache-control"), "no-cache")

	def test_a_missing_route_is_the_app_and_a_missing_bundle_is_a_404(self):
		self.assertIn("spa", self.client.get("/some/route").text)
		# a chunk of another build (a tab opened before an update): the app's page in its place cannot run as a module
		missing = self.client.get("/assets/Settings-OLDHASH.js")
		self.assertEqual(missing.status_code, 404)
		self.assertNotIn("spa", missing.text)

	def test_api_paths_never_fall_back_to_spa(self):
		resp = self.client.get("/api/whatever")
		self.assertEqual(resp.status_code, 404)
		self.assertEqual(resp.headers["content-type"], "application/json")

	def test_does_not_follow_a_link_out_of_the_bundle(self):
		link = os.path.join(self.dist, "assets", "outside.txt")
		try:
			os.symlink(os.path.join(self.tmp.name, "secret.txt"), link)
		except (OSError, NotImplementedError):
			self.skipTest("symbolic links are not available here")
		self.assertNotEqual(self.client.get("/assets/outside.txt").text, "not served")

	def test_does_not_escape_the_bundle_folder(self):
		for path in ("/../secret.txt", "/%2e%2e/secret.txt", "/assets/../../secret.txt", "/assets/%2e%2e/%2e%2e/secret.txt", "/..%2fsecret.txt", "/%00"):
			resp = self.client.get(path)
			self.assertNotEqual(resp.text, "not served", path)

class TestCors(unittest.TestCase):
	def test_the_session_cookie_may_be_used_from_the_configured_origin(self):
		client = TestClient(create_app(WebSettings(cors_origin="http://localhost:5173")))
		resp = client.options("/api/session", headers={"Origin": "http://localhost:5173", "Access-Control-Request-Method": "POST", "Access-Control-Request-Headers": "authorization"})
		self.assertEqual(resp.headers.get("access-control-allow-origin"), "http://localhost:5173")
		self.assertEqual(resp.headers.get("access-control-allow-credentials"), "true")

	def test_only_configured_origin_is_allowed(self):
		client = TestClient(create_app(WebSettings(cors_origin="http://localhost:5173")))
		ok = client.options("/api/settings/system", headers={"Origin": "http://localhost:5173", "Access-Control-Request-Method": "PUT"})
		self.assertEqual(ok.headers.get("access-control-allow-origin"), "http://localhost:5173")
		bad = client.options("/api/settings/system", headers={"Origin": "http://evil.example", "Access-Control-Request-Method": "PUT"})
		self.assertNotIn("access-control-allow-origin", bad.headers)

class TestAtomicSave(unittest.TestCase):
	def test_replaces_file_and_leaves_no_temp_files(self):
		with tempfile.TemporaryDirectory() as td:
			path = os.path.join(td, "s.json")
			_internal_save(path, {"a": 1})
			_internal_save(path, {"a": 2})
			with open(path) as f:
				self.assertEqual(json.load(f), {"a": 2})
			self.assertEqual(os.listdir(td), ["s.json"])

	def test_failure_propagates_and_keeps_original(self):
		with tempfile.TemporaryDirectory() as td:
			path = os.path.join(td, "s.json")
			_internal_save(path, {"a": 1})
			with mock.patch("os.replace", side_effect=OSError("disk full")):
				with self.assertRaises(OSError):
					_internal_save(path, {"a": 2})
			with open(path) as f:
				self.assertEqual(json.load(f), {"a": 1})
			self.assertEqual(os.listdir(td), ["s.json"])
			with self.assertRaises(TypeError):
				_internal_save(path, {"a": object()})
			with open(path) as f:
				self.assertEqual(json.load(f), {"a": 1})

class TestDescribedSettings(WebApiTestBase):
	"""The settings documents and the descriptor lists are described open models (#590): each answer has the keys the model names, and keeps every other."""
	def test_a_settings_document_and_the_descriptor_lists_are_their_models(self):
		from pydantic import TypeAdapter
		from ..web.openapi import Descriptor, Document
		document = self.client.get("/api/settings/system").json()
		Document.model_validate(document)
		self.assertIn("timezoneName", Document.model_validate(document).model_dump(by_alias=True))
		for kind in ("plugins", "datasources", "displays"):
			listed = self.client.get(f"/api/{kind}/list").json()
			self.assertTrue(listed, kind)
			TypeAdapter(list[Descriptor]).validate_python(listed)

if __name__ == '__main__':
	unittest.main()
