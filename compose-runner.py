#!/usr/bin/env python3
"""Search XCompose mappings from KRunner or a terminal (Python 3.9+)."""
import argparse
import hashlib
import locale
import os
from pathlib import Path
import re
import shutil
import subprocess
import sys
import unicodedata as ud
from dataclasses import dataclass

SERVICE = "io.github.jaandrle.ComposeRunner"
IFACE = "org.kde.krunner1"
OBJECT = "/runner"
PYTHON = "/usr/bin/python3"  # interpreter used by the D-Bus service
REQUIREMENTS = """Install the D-Bus and GObject bindings:
  Debian/Ubuntu: sudo apt install python3-dbus python3-gi
         Fedora: sudo dnf install python3-dbus python3-gobject
           Arch: sudo pacman -S python-dbus python-gobject
       openSUSE: sudo zypper install python3-dbus-python python3-gobject"""
LOCALE_DIR = Path("/usr/share/X11/locale")
HOME = Path.home()
DATA = Path(os.environ.get("XDG_DATA_HOME", str(HOME / ".local/share")))
CONFIG = Path(os.environ.get("XDG_CONFIG_HOME", str(HOME / ".config")))
BIN = Path(os.environ.get("XDG_BIN_HOME", str(HOME / ".local/bin")))
KEYS = re.compile(r"<([^>]+)>")
RULE = re.compile(r'^\s*((?:<[^>]+>\s*)+)\s*:\s*"((?:[^"\\]|\\.)*)"\s*([^#]*)(?:#\s*(.*))?$')
INCLUDE = re.compile(r'^\s*include\s+"([^"]+)"')
ESCAPE = re.compile(r'\\([0-7]{1,3}|x[0-9a-fA-F]{1,2}|.)')
KEY_NAMES = dict(zip(
	"space minus equal plus less greater bar slash backslash colon semicolon comma period apostrophe quotedbl asciitilde asciicircum underscore exclam ampersand asterisk numbersign braceleft braceright parenleft parenright question".split(),
	["Space", "-", "=", "+", "<", ">", "|", "/", "\\", ":", ";", ",", ".", "'", '"', "~", "^", "_", "!", "&", "*", "#", "{", "}", "(", ")", "?"]
))


def decode(value):
	# Compose octal/hex escapes encode bytes, not Unicode code points.
	out = bytearray()
	last = 0
	for m in ESCAPE.finditer(value):
		out.extend(value[last:m.start()].encode())
		token = m[1]
		if token[0] in "01234567":
			out.append(int(token, 8) & 255)
		elif token.startswith("x") and len(token) > 1:
			out.append(int(token[1:], 16))
		else:
			out.extend({"n": "\n", "r": "\r", "t": "\t"}.get(token, token).encode())
		last = m.end()
	out.extend(value[last:].encode())
	return out.decode("utf-8", errors="replace")


def locale_file():
	try:
		lang = locale.setlocale(locale.LC_CTYPE, "")
	except locale.Error:
		lang = "en_US.UTF-8"
	aliases = {}
	try:
		for line in (LOCALE_DIR / "locale.alias").read_text().splitlines():
			if line and not line.startswith("#"):
				fields = line.split()
				if len(fields) >= 2:
					aliases[fields[0].rstrip(":")] = fields[1]
		lang = aliases.get(lang, lang)
		for line in (LOCALE_DIR / "compose.dir").read_text().splitlines():
			fields = line.split()
			if len(fields) == 2 and fields[1].casefold() == lang.casefold():
				return LOCALE_DIR / fields[0].rstrip(":")
	except OSError:
		pass
	direct = LOCALE_DIR / lang / "Compose"
	return direct if direct.is_file() else LOCALE_DIR / "en_US.UTF-8/Compose"


def root_file():
	if os.environ.get("XCOMPOSEFILE"):
		return Path(os.environ["XCOMPOSEFILE"]).expanduser()
	for path in (CONFIG / "XCompose", HOME / ".XCompose"):
		if path.is_file():
			return path
	return locale_file()


def key_label(key):
	if key == "Multi_key":
		return "Compose"
	if key.startswith("KP_"):
		return "KP " + KEY_NAMES.get(key[3:].lower(), key[3:])
	return KEY_NAMES.get(key, key)


def normalize(s):
	return "".join(c for c in ud.normalize("NFKD", s.casefold()) if not ud.combining(c))


@dataclass(frozen=True)
class Entry:
	keys: tuple
	value: str
	comment: str
	custom: bool

	@property
	def sequence(self):
		return " ".join(map(key_label, self.keys))

	@property
	def combination(self):
		keys = self.keys[1:] if self.keys[:1] == ("Multi_key",) else self.keys
		return " ".join(map(key_label, keys))

	@property
	def codes(self):
		return " ".join(f"U+{ord(c):04X}" for c in self.value)

	@property
	def names(self):
		return " / ".join(ud.name(c, "UNNAMED CHARACTER") for c in self.value)

	@property
	def glyph(self):
		return "".join(c if c.isprintable() and not c.isspace() else
					   f"[U+{ord(c):04X}]" for c in self.value)

	@property
	def title(self):
		return f"{self.glyph} [{self.combination}] {self.comment or self.names}"

	@property
	def detail(self):
		return self.codes

	@property
	def id(self):
		return hashlib.sha256(repr(self.keys).encode()).hexdigest()[:24]

	@property
	def haystack(self):
		return normalize(" ".join((self.value, self.codes, self.codes.replace("+", ""),
								   self.sequence, " ".join(self.keys), self.comment, self.names,
								   "custom" if self.custom else "system")))


class Index:
	def __init__(self, path=None):
		self.path = path
		self.entries = []
		self.dependencies = {}
		self.root = None

	@staticmethod
	def stamp(path):
		try:
			s = path.stat()
			return s.st_mtime_ns, s.st_size, s.st_ino
		except OSError:
			return None

	def refresh(self):
		root = (self.path or root_file()).resolve()
		if self.root == root and all(self.stamp(p) == s for p, s in self.dependencies.items()):
			return
		self.root = root
		self.dependencies = {}
		rules = {}
		prefixes = {}
		local = locale_file()

		def remove(keys):
			rules.pop(keys, None)
			for i in range(1, len(keys)):
				prefixes.get(keys[:i], set()).discard(keys)

		def insert(entry):
			keys = entry.keys
			for i in range(1, len(keys)):
				if keys[:i] in rules:
					remove(keys[:i])
			for longer in tuple(prefixes.get(keys, ())):
				remove(longer)
			rules[keys] = entry
			for i in range(1, len(keys)):
				prefixes.setdefault(keys[:i], set()).add(keys)

		def visit(path, stack):
			path = path.resolve()
			if path in stack or len(stack) >= 32:
				return
			self.dependencies[path] = self.stamp(path)
			try:
				lines = path.read_text(encoding="utf-8").splitlines()
			except (OSError, UnicodeError) as exc:
				print(f"Compose: {exc}", file=sys.stderr)
				return
			custom = not path.is_relative_to(LOCALE_DIR.resolve())
			for line in lines:
				if m := INCLUDE.match(line):
					name = re.sub(r"%[%HLS]", lambda a: {
						"%%": "%", "%H": str(HOME), "%L": str(local),
						"%S": str(LOCALE_DIR)}[a[0]], m[1])
					child = Path(name).expanduser()
					if not child.is_absolute():
						child = path.parent / child
					visit(child, stack | {path})
				elif m := RULE.match(line):
					keys = tuple(KEYS.findall(m[1]))
					value = decode(m[2])
					if value and "\0" not in value:
						insert(Entry(keys, value, (m[4] or "").strip(), custom))
		visit(root, set())
		self.entries = [(e, e.haystack) for e in rules.values()]

	def search(self, query="", limit=40):
		self.refresh()
		q = normalize(query.strip())
		tokens = q.split()
		found = []
		for e, haystack in self.entries:
			if not all(token in haystack for token in tokens):
				continue
			score = 0.45
			if q:
				if query.strip() == e.value:
					score = 1.0
				elif q in (normalize(e.codes), normalize(e.codes.replace("+", ""))):
					score = 0.98
				elif q in (normalize(e.sequence), normalize(e.sequence.removeprefix("Compose "))):
					score = 0.95
				elif q in normalize(e.comment or e.names):
					score = 0.8
				elif q in haystack:
					score = 0.65
			score = min(1.0, score + (0.03 if e.custom else 0))
			found.append((score, e))
		found.sort(key=lambda result: (-result[0], not result[1].custom, len(result[1].keys), result[1].sequence))
		return found if limit is None else found[:limit]


def serve(path):
	import dbus
	import dbus.service
	from dbus.mainloop.glib import DBusGMainLoop
	from gi.repository import GLib

	DBusGMainLoop(set_as_default=True)
	bus = dbus.SessionBus()
	name = dbus.service.BusName(SERVICE, bus=bus, do_not_queue=True)
	index = Index(path)

	class Runner(dbus.service.Object):
		def __init__(self):
			super().__init__(name, OBJECT)
			self.matches = {}

		@dbus.service.method(IFACE, in_signature="s", out_signature="a(sssida{sv})")
		def Match(self, query):
			query = str(query).strip()
			if query.casefold() == "compose":
				term = ""
			elif query.casefold().startswith("compose "):
				term = query[8:].strip()
			else:
				return []
			matches = []
			for score, e in index.search(term):
				self.matches[e.id] = e
				matches.append((e.id, e.title, "accessories-character-map", 70, score,
								{"subtext": e.detail, "category": "Compose"}))
			return matches

		@dbus.service.method(IFACE, in_signature="", out_signature="a(sss)")
		def Actions(self):
			return [("sequence", "Copy key sequence", "edit-copy"),
					("unicode", "Copy Unicode code", "edit-copy")]

		@dbus.service.method(IFACE, in_signature="ss", out_signature="")
		def Run(self, match_id, action_id):
			e = self.matches.get(str(match_id))
			if e is None:
				return
			value = {"sequence": e.sequence, "unicode": e.codes}.get(str(action_id), e.value)
			klipper = bus.get_object("org.kde.klipper", "/klipper")
			klipper.setClipboardContents(value, dbus_interface="org.kde.klipper.klipper")

		@dbus.service.method(IFACE, in_signature="", out_signature="")
		def Teardown(self):
			self.matches.clear()

	runner = Runner()
	GLib.MainLoop().run()


def command_name(name=None):
	"""The command name for --install and --uninstall."""
	return name or Path(sys.argv[0]).stem or "compose-runner"


def installed_files(name=None):
	"""Every file --install creates and --uninstall removes."""
	target = BIN / command_name(name)
	return (target,
			DATA / "krunner/dbusplugins" / f"{SERVICE}.desktop",
			DATA / "dbus-1/services" / f"{SERVICE}.service")


def check_requirements():
	code = "import dbus.service, dbus.mainloop.glib; from gi.repository import GLib"
	try:
		result = subprocess.run([PYTHON, "-c", code], capture_output=True, text=True)
		error = []
		if result.returncode:
			error = result.stderr.strip().splitlines()[-1:] or [f"exit code {result.returncode}"]
	except OSError as exc:
		error = [str(exc)]
	if error:
		sys.exit(f"Not installed, {PYTHON} is missing requirements: {error[0]}\n{REQUIREMENTS}")


def is_our_script(path):
	"""True when the file at path is a copy of this script."""
	try:
		return SERVICE in path.read_text(encoding="utf-8", errors="replace")[:2048]
	except OSError:
		return False


def remove_legacy():
	"""Remove the script of an older install below DATA."""
	legacy = DATA / "compose-runner" / "compose-runner.py"
	try:
		legacy.unlink()
	except OSError:
		return
	try:
		legacy.parent.rmdir()
	except OSError:
		pass
	print(f"Removed an old version: {legacy}")


def install(update=False, name=None):
	check_requirements()
	target, desktop, service = installed_files(name)
	for path in (target, desktop, service):
		path.parent.mkdir(parents=True, exist_ok=True)
	if not update and target.exists() and Path(__file__).resolve() != target.resolve() \
			and not is_our_script(target):
		sys.exit(f"Not installed: {target} exists and is not a copy of this script.\n"
					 "Use --update to replace it, or --name NAME to install as another command.")
	if Path(__file__).resolve() != target.resolve():
		shutil.copyfile(__file__, target)
	remove_legacy()
	desktop.write_text(f"""[Desktop Entry]
Name=Compose
Comment=Search XCompose key mappings
Type=Service
Icon=accessories-character-map
X-KDE-PluginInfo-Name={SERVICE}
X-KDE-PluginInfo-EnabledByDefault=true
X-Plasma-API=DBus
X-Plasma-DBusRunner-Service={SERVICE}
X-Plasma-DBusRunner-Path={OBJECT}
X-Plasma-Runner-Match-Regex=^[Cc][Oo][Mm][Pp][Oo][Ss][Ee]($| )
X-Plasma-Runner-Syntaxes=compose :q:
X-Plasma-Runner-Syntax-Descriptions=Search Compose mappings
X-Plasma-Request-Actions-Once=true
""")
	# D-Bus service files require absolute executable paths.
	quoted = str(target).replace("\\", "\\\\").replace('"', '\\"')
	service.write_text(f'[D-BUS Service]\nName={SERVICE}\nExec={PYTHON} "{quoted}"\n')
	print(f"Installed:\n{target}\n{desktop}\n{service}")
	if str(BIN) not in os.environ.get("PATH", "").split(os.pathsep):
		print(f"Warning: {BIN} is not in PATH. Add it to PATH to use the compose-runner command.")
	print("Restart KRunner: kquitapp6 krunner. Then press Alt+Space.")
	print("You can delete the downloaded script. The installed copy can uninstall itself.")


def uninstall(name=None):
	files = installed_files(name)
	for path in files:
		try:
			path.unlink()
			print(f"Removed: {path}")
		except FileNotFoundError:
			print(f"Not installed: {path}")
	remove_legacy()
	print("Restart KRunner: kquitapp6 krunner")
	print(f"Stop a running runner: pkill -f {files[0]}")


def main():
	parser = argparse.ArgumentParser(description=__doc__)
	mode = parser.add_mutually_exclusive_group()
	mode.add_argument("--install", action="store_true", help="Install as a command into the bin directory")
	mode.add_argument("--update", action="store_true", help="Install again and replace files that exist")
	mode.add_argument("--uninstall", action="store_true")
	mode.add_argument("--list", action="store_true", help="Export all mappings for Television")
	mode.add_argument("--search", metavar="QUERY", help="Search without KRunner")
	parser.add_argument("--file", type=Path, help="Override the root Compose file")
	parser.add_argument("--name", metavar="NAME", help="Command name for --install/--uninstall (default: the script name)")
	args = parser.parse_args()
	if args.install:
		install(name=args.name)
	elif args.update:
		install(update=True, name=args.name)
	elif args.uninstall:
		uninstall(name=args.name)
	elif args.list or args.search is not None:
		for _, entry in Index(args.file).search(args.search or "", limit=None):
			print(f"{entry.title} · {entry.codes}")
	else:
		serve(args.file)


if __name__ == "__main__":
	main()
