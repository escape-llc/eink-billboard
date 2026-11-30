"""
What the app holds of the machine's countable resources, for the System page's Resources card (#958): so a leak is seen growing before it stops the device.

#952 was found only by reading the Pi's cgroup by hand: each render left two zombie processes, and the container's pids limit (2048, threads count too) filled until no thread could
start. Each reading here is one that would have shown it, or a neighbour of it:

- `processes`: the pids cgroup's count against its limit (Linux, cgroup v2): threads, processes and unreaped zombies all take a slot.
- `zombies`: processes that ended and nobody reaped: our own children, and in a container the children of PID 1 (where orphans go).
- `threads`: the app's threads (the operating system's count), and Python's by name with the numbers taken out, so a pool that grows stands out.
- `open_files`: the app's file descriptors against the soft limit (POSIX), or its handles (Windows, no limit).
- `connections` (#966): the app's own sockets (`app`: every one on a port it listens on, the listener and each browser's requests and live link, of any state) and those it opened to
  other hosts (`outbound`), and of those the ones `closing` (`CLOSE_WAIT`: the far end closed, we have not yet), which is what grows when sockets leak.

A **baseline** is taken once, `BASELINE_DELAY_SECONDS` after the start (when the app has settled: its pools and first renders are up), and each count's change since is said as
a change per day once the baseline is `GROWTH_MIN_SECONDS` old (sooner, a pool's ups and downs read as a trend). Like the rest of the System page, a reading the machine cannot give
is left out, never an error; only numbers and our own thread names leave the device.
"""
from collections import Counter
import logging
import os
import re
import sys
import threading
import time
from typing import Any

import psutil

logger = logging.getLogger(__name__)

# the cgroup v2 hierarchy, and this process's place in it (`0::/path`; a container with its own cgroup namespace sees `/`)
CGROUP_ROOT = "/sys/fs/cgroup"
PROC_CGROUP = "/proc/self/cgroup"
# what a container runtime leaves in its containers: Podman's, then Docker's
CONTAINER_MARKERS = ("/run/.containerenv", "/.dockerenv")
# when the baseline is taken, and how old it must be before a change is said per day
BASELINE_DELAY_SECONDS = 600.0
GROWTH_MIN_SECONDS = 3600.0
# the counts whose growth is said
GROWING = ("processes", "zombies", "threads", "open_files", "app_connections", "outbound", "closing")

_lock = threading.Lock()
_baseline: dict[str, int] | None = None
_baseline_at: float | None = None

def thread_groups(names: list[str]) -> list[dict[str, Any]]:
	"""Thread names with their numbers taken out (`ThreadPoolExecutor-0_3` is `ThreadPoolExecutor`), counted, the most first: a pool is one line however many it has."""
	def group(name: str) -> str:
		plain = re.sub(r"[-_]?\d+", "", name).strip(" -_")
		return plain or "unnamed"
	counted = Counter(group(name) for name in names)
	return [{ "name": name, "count": count } for name, count in sorted(counted.items(), key=lambda item: (-item[1], item[0]))]

def _read_int(path: str) -> int | None:
	try:
		with open(path, encoding="utf-8") as f:
			text = f.read().strip()
	except OSError:
		return None
	return int(text) if text.isdigit() else None

def pids_cgroup(root: str = CGROUP_ROOT, proc_cgroup: str = PROC_CGROUP) -> dict[str, int | None] | None:
	"""The pids controller's count and limit for this process's cgroup (v2); the limit None when there is none (`max`). None where it cannot be read (Windows, cgroup v1)."""
	try:
		with open(proc_cgroup, encoding="utf-8") as f:
			group = next((line.strip()[3:] for line in f if line.startswith("0::")), None)
	except OSError:
		return None
	if group is None:
		return None
	folder = os.path.join(root, group.lstrip("/"))
	current = _read_int(os.path.join(folder, "pids.current"))
	if current is None:
		return None
	limit = _read_int(os.path.join(folder, "pids.max"))
	return { "current": current, "limit": limit }

def in_container(markers: tuple[str, ...] = CONTAINER_MARKERS) -> bool:
	return any(os.path.exists(marker) for marker in markers)

def zombie_count(me: psutil.Process, container: bool) -> int | None:
	"""Ended processes nobody reaped: our own descendants, and in a container PID 1's children too (orphans go to it; its processes are all the container's)."""
	try:
		found = { child.pid for child in me.children(recursive=True) if child.status() == psutil.STATUS_ZOMBIE }
		if container and me.pid != 1:
			for process in psutil.process_iter(["ppid", "status"]):
				if process.info["status"] == psutil.STATUS_ZOMBIE and process.info["ppid"] == 1:
					found.add(process.pid)
		return len(found)
	except psutil.Error as e:
		logger.debug(f"The zombie processes could not be counted ({type(e).__name__}).")
		return None

def open_files(me: psutil.Process) -> dict[str, int | None] | None:
	"""The app's file descriptors and the soft limit (POSIX), or its handles with no limit (Windows)."""
	try:
		if sys.platform == "win32":
			return { "current": me.num_handles(), "limit": None }
		import resource
		soft, _ = resource.getrlimit(resource.RLIMIT_NOFILE)
		return { "current": me.num_fds(), "limit": None if soft == resource.RLIM_INFINITY else soft }
	except (psutil.Error, OSError, ValueError) as e:
		logger.debug(f"The open files could not be counted ({type(e).__name__}).")
		return None

def connection_groups(connections: list[Any]) -> dict[str, int]:
	"""
	The app's sockets in two groups (#966): `app`, every one on a port the app listens on (so the listener, and each browser's connection to it, whatever its state), and
	`outbound`, the rest: connections it opened to other hosts; of those, `closing` are the ones the far end closed and we have not (`CLOSE_WAIT`).
	"""
	listening = { c.laddr.port for c in connections if c.status == psutil.CONN_LISTEN and c.laddr }
	app = [c for c in connections if c.laddr and c.laddr.port in listening]
	outbound = [c for c in connections if not (c.laddr and c.laddr.port in listening)]
	return { "app": len(app), "outbound": len(outbound), "closing": sum(1 for c in outbound if c.status == psutil.CONN_CLOSE_WAIT) }

def counts(readings: dict[str, Any]) -> dict[str, int]:
	"""The counts a baseline keeps, from a reading (what is missing is left out)."""
	connections = readings.get("connections") or {}
	values = { "processes": (readings.get("processes") or {}).get("current"), "zombies": readings.get("zombies"), "threads": readings.get("threads"),
		"open_files": (readings.get("open_files") or {}).get("current"), "app_connections": connections.get("app"), "outbound": connections.get("outbound"), "closing": connections.get("closing") }
	return { key: value for key, value in values.items() if isinstance(value, int) }

def growth_per_day(now: dict[str, int], baseline: dict[str, int] | None, age_seconds: float | None) -> dict[str, float]:
	"""Each count's change since the baseline, per day; nothing until the baseline is `GROWTH_MIN_SECONDS` old."""
	if baseline is None or age_seconds is None or age_seconds < GROWTH_MIN_SECONDS:
		return {}
	days = age_seconds / 86400
	return { key: round((now[key] - baseline[key]) / days, 1) for key in GROWING if key in now and key in baseline }

def readings() -> dict[str, Any]:
	"""This moment's counts, each left out when the machine cannot give it."""
	info: dict[str, Any] = {}
	try:
		me = psutil.Process()
	except psutil.Error:
		return info
	try:
		info["threads"] = me.num_threads()
	except psutil.Error:
		pass
	info["thread_groups"] = thread_groups([thread.name for thread in threading.enumerate()])
	pids = pids_cgroup()
	if pids is not None:
		info["processes"] = pids
	zombies = zombie_count(me, in_container())
	if zombies is not None:
		info["zombies"] = zombies
	files = open_files(me)
	if files is not None:
		info["open_files"] = files
	try:
		info["connections"] = connection_groups(me.net_connections(kind="inet"))
	except (psutil.Error, OSError):
		pass
	return info

def record_baseline() -> None:
	"""Keep this moment's counts as the baseline (once the app has settled)."""
	global _baseline, _baseline_at
	values = counts(readings())
	with _lock:
		_baseline, _baseline_at = values, time.monotonic()
	logger.debug(f"The resources' baseline: {values}")

def schedule_baseline(delay: float = BASELINE_DELAY_SECONDS) -> threading.Timer:
	"""Take the baseline once, `delay` seconds from now (a timer of its own, which ends when it has)."""
	timer = threading.Timer(delay, record_baseline)
	timer.name = "resources-baseline"
	timer.daemon = True
	timer.start()
	return timer

def resources_info() -> dict[str, Any]:
	"""The readings, the baseline's age and each count's growth per day since it."""
	info = readings()
	with _lock:
		baseline, at = _baseline, _baseline_at
	age = None if at is None else time.monotonic() - at
	if age is not None:
		info["baseline_age_seconds"] = int(age)
	info["growth_per_day"] = growth_per_day(counts(info), baseline, age)
	return info
