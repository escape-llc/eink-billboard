"""
The System page's Resources card (#958): what the app holds of the machine's countable resources, and how each count grows, so a leak like #952's (two zombies a render, until
the container's pids limit stopped every new thread) is seen before it stops the device.
"""
import os
import subprocess
import sys
import tempfile
import threading
import time
import unittest
from collections import namedtuple
from unittest.mock import patch

import psutil

from ..web import resources
from ..web.resources import connection_groups, counts, growth_per_day, pids_cgroup, thread_groups, zombie_count
from .test_web_api import WebApiTestBase

class TestThreadGroups(unittest.TestCase):
	def test_a_pool_is_one_group_whatever_its_numbers(self):
		groups = thread_groups(["MainThread", "ThreadPoolExecutor-0_0", "ThreadPoolExecutor-0_1", "ThreadPoolExecutor-3_7", "asyncio_0", "asyncio_1", "output-led", "7"])
		self.assertEqual(groups, [
			{ "name": "ThreadPoolExecutor", "count": 3 },
			{ "name": "asyncio", "count": 2 },
			{ "name": "MainThread", "count": 1 },
			{ "name": "output-led", "count": 1 },
			{ "name": "unnamed", "count": 1 },
		])

class TestPidsCgroup(unittest.TestCase):
	def _tree(self, group: str, current: str|None, limit: str|None) -> tuple[str, str]:
		work = tempfile.mkdtemp()
		self.addCleanup(lambda: __import__("shutil").rmtree(work, ignore_errors=True))
		proc = os.path.join(work, "cgroup")
		with open(proc, "w", encoding="utf-8") as f:
			f.write(f"0::{group}\n")
		folder = os.path.join(work, "root", group.lstrip("/"))
		os.makedirs(folder, exist_ok=True)
		for name, value in (("pids.current", current), ("pids.max", limit)):
			if value is not None:
				with open(os.path.join(folder, name), "w", encoding="utf-8") as f:
					f.write(value + "\n")
		return os.path.join(work, "root"), proc
	def test_the_count_and_the_limit_of_this_process_cgroup(self):
		root, proc = self._tree("/user.slice/libpod-abc.scope/container", "111", "2048")
		self.assertEqual(pids_cgroup(root, proc), { "current": 111, "limit": 2048 })
	def test_no_limit_is_none_and_a_container_namespace_is_the_root(self):
		root, proc = self._tree("/", "33", "max")
		self.assertEqual(pids_cgroup(root, proc), { "current": 33, "limit": None })
	def test_left_out_when_it_cannot_be_read(self):
		root, proc = self._tree("/g", None, "2048")
		self.assertIsNone(pids_cgroup(root, proc))
		self.assertIsNone(pids_cgroup(root, os.path.join(root, "no-such-file")))

class TestGrowth(unittest.TestCase):
	def test_nothing_is_said_until_the_baseline_is_an_hour_old(self):
		self.assertEqual(growth_per_day({ "processes": 40 }, None, None), {})
		self.assertEqual(growth_per_day({ "processes": 40 }, { "processes": 33 }, resources.GROWTH_MIN_SECONDS - 1), {})
	def test_each_count_s_change_per_day(self):
		# #952's rate: about two zombies a render, 104 renders a day on the test Pi
		now = { "processes": 137, "zombies": 104, "threads": 31, "open_files": 40 }
		baseline = { "processes": 33, "zombies": 0, "threads": 31, "open_files": 42, "outbound": 3 }
		self.assertEqual(growth_per_day(now, baseline, 86400), { "processes": 104.0, "zombies": 104.0, "threads": 0.0, "open_files": -2.0 })
		self.assertEqual(growth_per_day(now, baseline, 43200)["processes"], 208.0)
	def test_counts_leave_out_what_was_not_read(self):
		self.assertEqual(counts({ "threads": 5, "processes": { "current": 9, "limit": None }, "zombies": None }), { "threads": 5, "processes": 9 })
		self.assertEqual(counts({ "connections": { "app": 4, "outbound": 1, "closing": 1 } }), { "app_connections": 4, "outbound": 1, "closing": 1 })

Addr = namedtuple("Addr", "ip port")
Conn = namedtuple("Conn", "laddr raddr status")

class TestConnectionGroups(unittest.TestCase):
	def test_the_app_s_own_sockets_and_outbound_ones(self):
		# what the test Pi had with the System page open (#966): the listener, three of the browser's, one HTTPS download the far end closed
		pi = [
			Conn(Addr("::", 8080), (), psutil.CONN_LISTEN),
			Conn(Addr("::ffff:10.0.0.31", 8080), Addr("::ffff:10.0.0.137", 55611), psutil.CONN_ESTABLISHED),
			Conn(Addr("::ffff:10.0.0.31", 8080), Addr("::ffff:10.0.0.137", 54127), psutil.CONN_ESTABLISHED),
			Conn(Addr("::ffff:10.0.0.31", 8080), Addr("::ffff:10.0.0.137", 59672), psutil.CONN_TIME_WAIT),
			Conn(Addr("10.0.0.31", 46204), Addr("93.184.215.14", 443), psutil.CONN_CLOSE_WAIT),
		]
		self.assertEqual(connection_groups(pi), { "app": 4, "outbound": 1, "closing": 1 })
	def test_every_port_the_app_listens_on_is_its_own(self):
		# HTTPS on another port, and an outbound connection that happens to use a high local port
		conns = [Conn(Addr("::", 8443), (), psutil.CONN_LISTEN), Conn(Addr("::", 8443), Addr("10.0.0.2", 5000), psutil.CONN_ESTABLISHED),
			Conn(Addr("10.0.0.31", 51000), Addr("1.2.3.4", 443), psutil.CONN_ESTABLISHED), Conn((), (), psutil.CONN_NONE)]
		self.assertEqual(connection_groups(conns), { "app": 2, "outbound": 2, "closing": 0 })
	def test_none_open(self):
		self.assertEqual(connection_groups([]), { "app": 0, "outbound": 0, "closing": 0 })

class TestReadings(unittest.TestCase):
	@unittest.skipIf(sys.platform == "win32", "a zombie is POSIX's: an ended child its parent has not waited for")
	def test_an_unreaped_child_is_counted_as_a_zombie(self):
		me = psutil.Process()
		before = zombie_count(me, container=False)
		assert before is not None
		child = subprocess.Popen([sys.executable, "-c", "pass"])
		try:
			deadline = time.monotonic() + 10
			while psutil.Process(child.pid).status() != psutil.STATUS_ZOMBIE and time.monotonic() < deadline:
				time.sleep(0.05)
			self.assertEqual(zombie_count(me, container=False), before + 1)
		finally:
			child.wait()
		self.assertEqual(zombie_count(me, container=False), before)
	def test_the_app_s_threads_and_open_files_are_read(self):
		info = resources.readings()
		self.assertGreater(info["threads"], 0)
		self.assertIn("MainThread", [group["name"] for group in info["thread_groups"]])
		self.assertGreater(info["open_files"]["current"], 0)
		if sys.platform == "win32":
			self.assertIsNone(info["open_files"]["limit"])
	def test_a_thread_that_starts_is_counted(self):
		stop = threading.Event()
		threads = [threading.Thread(target=stop.wait, name=f"leaky-{n}", daemon=True) for n in range(3)]
		for t in threads:
			t.start()
		try:
			groups = { group["name"]: group["count"] for group in resources.readings()["thread_groups"] }
			self.assertEqual(groups.get("leaky"), 3)
		finally:
			stop.set()
			for t in threads:
				t.join()

class TestBaseline(unittest.TestCase):
	def setUp(self):
		saved = (resources._baseline, resources._baseline_at)
		def restore():
			resources._baseline, resources._baseline_at = saved
		self.addCleanup(restore)
	def test_no_baseline_no_growth(self):
		resources._baseline, resources._baseline_at = None, None
		info = resources.resources_info()
		self.assertNotIn("baseline_age_seconds", info)
		self.assertEqual(info["growth_per_day"], {})
	def test_growth_against_a_day_old_baseline(self):
		threads = resources.readings()["threads"]
		resources._baseline, resources._baseline_at = { "threads": threads - 10 }, time.monotonic() - 86400
		info = resources.resources_info()
		self.assertGreaterEqual(info["baseline_age_seconds"], 86400)
		self.assertAlmostEqual(info["growth_per_day"]["threads"], 10.0, delta=3.0)
	def test_the_baseline_is_taken_once_on_a_timer_of_its_own(self):
		resources._baseline, resources._baseline_at = None, None
		timer = resources.schedule_baseline(0.01)
		self.assertTrue(timer.daemon)
		timer.join(5)
		self.assertFalse(timer.is_alive())
		self.assertIn("threads", resources._baseline or {})

class TestResourcesRoute(WebApiTestBase):
	def test_the_resources_are_on_the_system_answer(self):
		with patch.object(resources, "pids_cgroup", lambda: { "current": 40, "limit": 2048 }):
			body = self.client.get("/api/system").json()["resources"]
		self.assertEqual(body["processes"], { "current": 40, "limit": 2048 })
		self.assertGreater(body["threads"], 0)
		self.assertIn("MainThread", [group["name"] for group in body["thread_groups"]])
		self.assertIsInstance(body["growth_per_day"], dict)
		self.assertEqual(sorted(body["connections"]), ["app", "closing", "outbound"])
