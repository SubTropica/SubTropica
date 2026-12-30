"""Settings of the plugin: environment variables only.

No file holds a setting and no operation writes one, so an agent cannot change the
program that the server starts.  Each setting is read from the environment of the process
(the user's shell, or the ``env`` map of the MCP server), with a default.
"""

import os
import re
import shutil
import sys
import tempfile
from typing import Dict, List, Mapping, Optional, Set, Tuple

from .errors import RequestError

_DEFAULTS = {
    "SUBTROPICA_MAX_KERNELS": (4, 1, 64),
    "SUBTROPICA_TIME_LIMIT": (3600, 10, 7 * 86400),
    "SUBTROPICA_MEMORY_LIMIT_GB": (16, 1, 1024),
    "SUBTROPICA_MIN_FREE_DISK_GB": (5, 0, 1024),
}

#: Where wolframscript usually is.  These places are tried before the PATH, because a
#: directory of the PATH may be writable by an agent (a virtual environment of the project,
#: node_modules/.bin), and whoever can write there would choose the program that the server
#: starts outside the sandbox.
_WOLFRAMSCRIPT_PLACES = (
    "/usr/local/bin/wolframscript",
    "/opt/homebrew/bin/wolframscript",
    "/Applications/Wolfram.app/Contents/MacOS/wolframscript",
    "/Applications/Mathematica.app/Contents/MacOS/wolframscript",
    "/usr/bin/wolframscript",
)


class Settings:
    """The settings in effect, each with the place its value came from.

    Attributes
    ----------
    root : str or None
        Directory of the package (it contains ``SubTropica.wl``), or None if not found.
    wolframscript : str or None
        Absolute path of the executable, or None if not found.
    kernels, time_limit, memory_limit_gb, min_free_disk_gb : int
        Limits of a job.
    home : str
        Directory of the plugin's data, ``~/.subtropica/agent`` unless
        ``SUBTROPICA_AGENT_HOME`` names another.
    origin : dict
        For each setting, ``"environment"``, ``"default"``, ``"found"`` or ``"not found"``.
    """

    def __init__(self, env: Optional[Mapping[str, str]] = None) -> None:
        env = os.environ if env is None else env
        self.origin: Dict[str, str] = {}
        numbers = {}
        for name, (default, low, high) in _DEFAULTS.items():
            text = (env.get(name) or "").strip()
            if text == "" or text.startswith("${"):  # unset, or a placeholder left unexpanded
                numbers[name], self.origin[name] = default, "default"
                continue
            if re.fullmatch(r"[0-9]{1,9}", text) is None or not low <= int(text) <= high:
                raise RequestError("bad_setting", "%s must be an integer between %d and %d" % (name, low, high))
            numbers[name], self.origin[name] = int(text), "environment"
        self.kernels = numbers["SUBTROPICA_MAX_KERNELS"]
        self.time_limit = numbers["SUBTROPICA_TIME_LIMIT"]
        self.memory_limit_gb = numbers["SUBTROPICA_MEMORY_LIMIT_GB"]
        if self.origin["SUBTROPICA_MEMORY_LIMIT_GB"] == "default":
            # a limit above the installed memory never acts: the machine swaps first
            self.memory_limit_gb = default_memory_limit_gb(self.memory_limit_gb)
        self.min_free_disk_gb = numbers["SUBTROPICA_MIN_FREE_DISK_GB"]
        self.allow_unsafe = (env.get("SUBTROPICA_ALLOW_UNSAFE_LOCATIONS") or "").strip() == "1"
        self.interpreter = interpreter()
        self._env = dict(env)

        home = (env.get("SUBTROPICA_AGENT_HOME") or "").strip()
        if home and not home.startswith("${"):
            if not os.path.isabs(home):
                raise RequestError("bad_setting", "SUBTROPICA_AGENT_HOME must be an absolute path")
            self.home, self.origin["SUBTROPICA_AGENT_HOME"] = home, "environment"
        else:
            self.home = os.path.join(os.path.expanduser("~"), ".subtropica", "agent")
            self.origin["SUBTROPICA_AGENT_HOME"] = "default"

        self.user_base = self._user_base(env)
        self.wolframscript = self._wolframscript(env)
        self.root = self._root(env)

    def _user_base(self, env: Mapping[str, str]) -> Optional[str]:
        """The user's Wolfram directory if ``WOLFRAM_USERBASE`` moves it, else None.

        The kernel reads its initialization, the saved configuration of SubTropica and the
        installed paclets there, so the plugin must look there and pass the variable on.
        """
        text = (env.get("WOLFRAM_USERBASE") or "").strip()
        if text == "" or text.startswith("${"):
            self.origin["WOLFRAM_USERBASE"] = "default"
            return None
        if not os.path.isabs(text):
            raise RequestError("bad_setting", "WOLFRAM_USERBASE must be an absolute path")
        self.origin["WOLFRAM_USERBASE"] = "environment"
        return text

    def _wolframscript(self, env: Mapping[str, str]) -> Optional[str]:
        text = (env.get("SUBTROPICA_WOLFRAMSCRIPT") or "").strip()
        if text and not text.startswith("${"):
            if not os.path.isabs(text) or not os.path.isfile(text) or not os.access(text, os.X_OK):
                raise RequestError(
                    "bad_setting",
                    "SUBTROPICA_WOLFRAMSCRIPT must be the absolute path of an executable file",
                )
            self.origin["SUBTROPICA_WOLFRAMSCRIPT"] = "environment"
            return text
        found = next((place for place in _WOLFRAMSCRIPT_PLACES if os.path.isfile(place) and os.access(place, os.X_OK)), None)
        if found is None:
            found = shutil.which("wolframscript", path=safe_path(env))
        self.origin["SUBTROPICA_WOLFRAMSCRIPT"] = "found" if found else "not found"
        # the path as found, not its real path: a wolframscript that is started through a
        # link (Homebrew's, for example) can pick another kernel than the file it links to
        return os.path.abspath(found) if found else None

    def _root(self, env: Mapping[str, str]) -> Optional[str]:
        text = (env.get("SUBTROPICA_ROOT") or "").strip()
        if text and not text.startswith("${"):
            if not os.path.isabs(text) or not os.path.isfile(os.path.join(text, "SubTropica.wl")):
                raise RequestError(
                    "bad_setting",
                    "SUBTROPICA_ROOT must be the absolute path of a directory that contains SubTropica.wl",
                )
            self.origin["SUBTROPICA_ROOT"] = "environment"
            return text
        found = newest_paclet(self.user_base)
        self.origin["SUBTROPICA_ROOT"] = "found" if found else "not found"
        return found

    def unsafe_locations(self) -> List[str]:
        """What the plugin would run or read from a directory that the calling agent may
        be able to write: one sentence for each, empty if there is none.

        A job is refused while this list is not empty, unless
        ``SUBTROPICA_ALLOW_UNSAFE_LOCATIONS=1`` is set (tests, and a developer who lets the
        agent work in the checkout that the plugin runs).
        """
        writable = writable_directories(self._env)
        project = project_directories(self._env)
        found: List[str] = []
        if self.root and lies_inside(self.root, writable):
            found.append("the package directory %s (SUBTROPICA_ROOT) lies in the project of the agent or in a temporary directory, "
                         "so the agent could change the code that the plugin runs" % self.root)
        if lies_inside(_nearest_existing(self.home), project):
            found.append("the data directory %s (SUBTROPICA_AGENT_HOME) lies in the project of the agent" % self.home)
        if self.wolframscript and lies_inside(self.wolframscript, writable):
            found.append("wolframscript at %s (SUBTROPICA_WOLFRAMSCRIPT) lies in the project of the agent or in a temporary directory"
                         % self.wolframscript)
        if self.user_base and lies_inside(_nearest_existing(self.user_base), writable):
            found.append("the Wolfram user directory %s (WOLFRAM_USERBASE) lies in the project of the agent or in a temporary directory, "
                         "and the kernel runs the initialization files in it" % self.user_base)
        if lies_inside(self.interpreter, writable):
            found.append("the Python interpreter %s lies in the project of the agent or in a temporary directory" % self.interpreter)
        return found

    def limits(self) -> Dict[str, int]:
        return {"kernels": self.kernels, "time_limit": self.time_limit, "memory_limit_gb": self.memory_limit_gb}

    def describe(self) -> List[Dict[str, str]]:
        """Each setting with its value and where the value came from, for ``doctor``."""
        rows = [
            ("SUBTROPICA_ROOT", self.root or ""),
            ("SUBTROPICA_WOLFRAMSCRIPT", self.wolframscript or ""),
            ("SUBTROPICA_MAX_KERNELS", str(self.kernels)),
            ("SUBTROPICA_TIME_LIMIT", str(self.time_limit)),
            ("SUBTROPICA_MEMORY_LIMIT_GB", str(self.memory_limit_gb)),
            ("SUBTROPICA_MIN_FREE_DISK_GB", str(self.min_free_disk_gb)),
            ("SUBTROPICA_AGENT_HOME", self.home),
            ("WOLFRAM_USERBASE", self.user_base or ""),
        ]
        out = [{"setting": name, "value": value, "origin": self.origin[name]} for name, value in rows]
        out.append({"setting": "SUBTROPICA_ALLOW_UNSAFE_LOCATIONS", "value": "1" if self.allow_unsafe else "",
                    "origin": "environment" if self.allow_unsafe else "default"})
        out.append({"setting": "(interpreter of the supervisors)", "value": self.interpreter, "origin": "found"})
        return out

    def child_environment(self) -> Dict[str, str]:
        """The environment that the core gives a supervisor: the settings, resolved."""
        env = {
            "SUBTROPICA_MAX_KERNELS": str(self.kernels),
            "SUBTROPICA_TIME_LIMIT": str(self.time_limit),
            "SUBTROPICA_MEMORY_LIMIT_GB": str(self.memory_limit_gb),
            "SUBTROPICA_MIN_FREE_DISK_GB": str(self.min_free_disk_gb),
            "SUBTROPICA_AGENT_HOME": self.home,
        }
        if self.wolframscript:
            env["SUBTROPICA_WOLFRAMSCRIPT"] = self.wolframscript
        if self.root:
            env["SUBTROPICA_ROOT"] = self.root
        if self.user_base:
            env["WOLFRAM_USERBASE"] = self.user_base
        for name in ("HOME", "USER", "LANG", "LOGNAME"):
            if os.environ.get(name):
                env[name] = os.environ[name]
        env["PATH"] = safe_path(os.environ)
        if self.allow_unsafe:
            env["SUBTROPICA_ALLOW_UNSAFE_LOCATIONS"] = "1"
        for name in ("SUBTROPICA_POLL_SECONDS", "SUBTROPICA_KILL_GRACE_SECONDS"):  # test hooks of the supervisor
            if os.environ.get(name):
                env[name] = os.environ[name]
        return env


def default_memory_limit_gb(ceiling: int) -> int:
    """The default memory limit of a job: `ceiling` or 60 % of the installed memory,
    whichever is smaller, and at least 1."""
    try:
        installed = os.sysconf("SC_PHYS_PAGES") * os.sysconf("SC_PAGE_SIZE") / 2.0 ** 30
    except (ValueError, OSError, AttributeError):
        return ceiling
    return max(1, min(ceiling, int(0.6 * installed)))


def _version_key(name: str) -> Tuple[int, ...]:
    match = re.fullmatch(r"SubTropica-([0-9]+(?:\.[0-9]+){0,4})", name)
    return tuple(int(part) for part in match.group(1).split(".")) if match else ()


def newest_paclet(user_base: Optional[str] = None) -> Optional[str]:
    """The directory of the newest installed SubTropica paclet, found without a kernel.

    `user_base` is the user's Wolfram directory if ``WOLFRAM_USERBASE`` moves it: then the
    kernel sees the paclets there and not those of the usual places.
    """
    home = os.path.expanduser("~")
    repositories = [os.path.join(user_base, "Paclets", "Repository")] if user_base else [
        os.path.join(home, "Library", "Wolfram", "Paclets", "Repository"),
        os.path.join(home, "Library", "Mathematica", "Paclets", "Repository"),
        os.path.join(home, ".Wolfram", "Paclets", "Repository"),
        os.path.join(home, ".Mathematica", "Paclets", "Repository"),
    ]
    candidates: List[Tuple[Tuple[int, ...], str]] = []
    for repository in repositories:
        try:
            entries = os.listdir(repository)
        except OSError:
            continue
        for entry in entries:
            key = _version_key(entry)
            path = os.path.join(repository, entry)
            if key and os.path.isfile(os.path.join(path, "SubTropica.wl")):
                candidates.append((key, path))
    return max(candidates)[1] if candidates else None


#: Directories of the system that the runner always gets, after the entries of the user's
#: PATH that pass the test of `safe_path`.
SYSTEM_PATH = ("/usr/local/bin", "/opt/homebrew/bin", "/usr/bin", "/bin", "/usr/sbin", "/sbin")


def _identity(path: str) -> Optional[Tuple[int, int]]:
    """Device and inode of a path (links followed), or None if it does not exist."""
    try:
        status = os.stat(path)
    except OSError:
        return None
    return (status.st_dev, status.st_ino)


def _nearest_existing(path: str) -> str:
    """The path itself, or the nearest directory above it that exists."""
    current = os.path.abspath(path)
    while not os.path.lexists(current):
        parent = os.path.dirname(current)
        if parent == current:
            break
        current = parent
    return current


def _project_root(start: str) -> Optional[str]:
    """The nearest directory at or above `start` that holds a ``.git`` entry, if any."""
    path = os.path.abspath(start)
    while True:
        if os.path.lexists(os.path.join(path, ".git")):
            return path
        parent = os.path.dirname(path)
        if parent == path:
            return None
        path = parent


def project_directories(env: Mapping[str, str]) -> List[str]:
    """The directories that the calling agent can be expected to write: its working
    directory, the project around it (the nearest directory above with a ``.git`` entry),
    and ``CLAUDE_PROJECT_DIR``.  The home directory and ``/`` never count."""
    found = [os.getcwd()]
    root = _project_root(os.getcwd())
    if root:
        found.append(root)
    value = (env.get("CLAUDE_PROJECT_DIR") or "").strip()
    if value and os.path.isabs(value):
        found.append(value)
        root = _project_root(value)
        if root:
            found.append(root)
    home = _identity(os.path.expanduser("~"))
    top = _identity("/")
    return [path for path in found if _identity(path) not in (None, home, top)]


def writable_directories(env: Mapping[str, str]) -> List[str]:
    """`project_directories` and the places where anyone may write: an activated virtual
    environment, a conda prefix, the temporary directories."""
    found = project_directories(env) + [tempfile.gettempdir(), "/tmp", "/private/tmp", "/var/tmp", "/private/var/folders", "/var/folders"]
    for name in ("VIRTUAL_ENV", "TMPDIR", "CONDA_PREFIX"):
        value = (env.get(name) or "").strip()
        if value and os.path.isabs(value):
            found.append(value)
    home = _identity(os.path.expanduser("~"))
    top = _identity("/")
    return [path for path in found if _identity(path) not in (None, home, top)]


def _identities(paths: List[str]) -> Set[Tuple[int, int]]:
    return {identity for identity in (_identity(path) for path in paths) if identity is not None}


def lies_inside(path: str, directories: List[str]) -> bool:
    """Whether `path`, as written or resolved, lies at or below one of `directories`.

    The test compares device and inode of every directory above the path, so that another
    spelling of a directory (letter case on a volume that ignores it, a second mount point
    such as ``/System/Volumes/Data``) and a link into or out of it are seen for what they
    are.  A path with a component that does not exist is taken to lie inside: nothing is
    known about what will be there.
    """
    marks = _identities(directories)
    for candidate in {os.path.abspath(path), os.path.realpath(path)}:
        current = candidate
        while True:
            identity = _identity(current)
            if identity is None or identity in marks:
                return True
            parent = os.path.dirname(current)
            if parent == current:
                break
            current = parent
    return False


def safe_path(env: Mapping[str, str]) -> str:
    """The PATH that the runner gets.

    The PATH of the caller is not handed on.  Of its entries only those are kept that are
    absolute, exist, and lie outside every directory that the calling agent may be able to
    write (`writable_directories`), and they are kept as their real paths, so that a link
    which is exchanged after this test changes nothing.  The directories of the system
    (`SYSTEM_PATH`) follow.
    """
    suspects = writable_directories(env)
    kept: List[str] = []
    for entry in (env.get("PATH") or "").split(os.pathsep):
        if not entry or not os.path.isabs(entry) or not os.path.isdir(entry):
            continue
        if lies_inside(entry, suspects):
            continue
        real = os.path.realpath(entry)
        if real not in kept:
            kept.append(real)
    for entry in SYSTEM_PATH:
        if entry not in kept and os.path.realpath(entry) not in kept:
            kept.append(entry)
    return os.pathsep.join(kept)


def interpreter() -> str:
    """The Python that starts supervisors: the interpreter behind a virtual environment,
    as its real path, so that neither the ``python3`` link of an activated environment of
    the project nor a ``.pth`` file in its site-packages is executed for a job."""
    return os.path.realpath(getattr(sys, "_base_executable", None) or sys.executable)
