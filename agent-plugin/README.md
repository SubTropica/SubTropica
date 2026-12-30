# SubTropica for AI agents

This directory lets an AI coding agent run SubTropica and query its library of known
Feynman integrals. It contains

- a skill, `skills/subtropica/`, which tells an agent when and how to use the package;
- a command, `skills/subtropica/scripts/subtropica.py`, the batch entry point;
- a local MCP server, `skills/subtropica/scripts/mcp_server.py`, with the same operations
  as tools.

All three need only Python 3.9 or later and no further Python packages. Computations run on
your machine, with your Mathematica license.

## What it supports

- macOS on Apple silicon, with Claude Code 2.1 and Mathematica 15. The server also works
  with the official MCP client library for Python (2.4). Linux and other agents (Codex,
  Gemini CLI) should work and are untested.
- SubTropica 2.0 or later, as a paclet or as a checkout. Version 1.2.16 is refused.
- Inputs: a Feynman graph, an entry of the library, an Euler integrand. The propagator form
  of `STIntegrate` is not offered yet.
- One integration job at a time (an `evaluate` or a `doctor` can run beside it, with
  limits of its own). A job ends at the limits you set for time, memory and disk. There is
  no queue, and a stopped job does not resume.
- Numerical values at Euclidean points only.
- No integral is promised to finish: the method needs an integration order in which the
  integrand stays linear, and not every integral has one.

The plugin is not a sandbox. A job runs with your privileges. A request contains numbers,
names and polynomial expressions, which the plugin parses itself, and no text of a request
reaches Mathematica as code. Four conditions belong to this statement:

- The data directory (`~/.subtropica/agent`, or the directory that `SUBTROPICA_AGENT_HOME`
  names) must not be writable from the agent's sandbox. During an integration the package
  reads files of a job directory as code.
- The package directory, and the directories in which the package looks for its tools,
  must not be writable by the agent either. Do not let an agent with this plugin work in
  the checkout that `SUBTROPICA_ROOT` names, and do not start it with your home directory
  or the folder that holds your checkouts (`~/Projects`) as its project. At each load the
  package looks for helper programs under fixed names in `~/Projects`.
- The plugin refuses to start a job if the package directory, the data directory,
  `wolframscript` or its own Python interpreter lies in the project of the agent or in a
  temporary directory. `SUBTROPICA_ALLOW_UNSAFE_LOCATIONS=1` in the environment of the
  server lifts the refusal, for a developer who accepts that the agent can then change the
  code that runs outside its sandbox.
- The server itself starts with the `python3` of your PATH. If the project has an
  activated virtual environment, that is its Python: whoever can write there chooses the
  code of the server. Start the server with an absolute path (`/usr/bin/python3`) in that
  case. Jobs do not use the environment: their supervisor runs with the interpreter behind
  it, without its site directory.

The plugin looks for `wolframscript` in the usual installation directories and only then on
the PATH. The runner does not get your PATH. It gets the system directories and those
entries of your PATH that exist and lie outside the project, virtual environments and
temporary directories, as their real paths.

The suggested permission lets the agent start kernels (which use a license seat), cancel
jobs and remove finished ones without a question. Text fields of library records come from
submissions to the library and reach the agent as data.

## Install in Claude Code

```
claude plugin marketplace add SubTropica/SubTropica --sparse .claude-plugin agent-plugin
claude plugin install subtropica@subtropica
```

The first line fetches two directories of this repository and not the whole of it. Then
allow the tools, in the settings of Claude Code or when it first asks:

```
mcp__plugin_subtropica_subtropica__*
```

Ask the agent to "run the SubTropica doctor" to check the installation.

## Settings

Environment variables, each with a default. Set them in your shell profile, or in the `env`
block of `~/.claude/settings.json` if you start Claude Code from the desktop application,
which does not read the shell profile.

| variable | default | meaning |
|---|---|---|
| `SUBTROPICA_ROOT` | the newest installed paclet | the package directory, for a checkout |
| `SUBTROPICA_WOLFRAMSCRIPT` | the first of `/usr/local/bin`, `/opt/homebrew/bin`, the Wolfram or Mathematica application, `/usr/bin`, then the filtered PATH | absolute path of the executable |
| `SUBTROPICA_MAX_KERNELS` | 4 | parallel kernels of a job |
| `SUBTROPICA_TIME_LIMIT` | 3600 | seconds after which a job ends |
| `SUBTROPICA_MEMORY_LIMIT_GB` | 16, or 60 % of the installed memory if that is less | memory of a job and all its processes, compressed and swapped memory included |
| `SUBTROPICA_MIN_FREE_DISK_GB` | 5 | free disk space below which no job runs |
| `SUBTROPICA_AGENT_HOME` | `~/.subtropica/agent` | the data directory |
| `WOLFRAM_USERBASE` | not set | Wolfram's own variable for the user directory of the kernel; the plugin looks for paclets there and passes it on |
| `SUBTROPICA_ALLOW_UNSAFE_LOCATIONS` | unset | `1` lifts the refusal described above |
| `SUBTROPICA_MCP_RECORD` | unset | absolute path of a file to which the server appends every message (for debugging) |

`doctor` prints the values in effect and where each came from.

## Other agents

Any MCP client can start the server:

```json
{"mcpServers": {"subtropica": {"command": "/usr/bin/python3", "args": ["-I", "/path/to/agent-plugin/skills/subtropica/scripts/mcp_server.py"]}}}
```

Give it a time limit of at least 240 seconds for a tool call: `doctor` and `evaluate` start
a Mathematica kernel. An integration does not need it, since `integrate_start` returns at
once. Two examples, written from the documentation of these programs and not tested by us:

Codex, `~/.codex/config.toml` (its default limit is 60 seconds):

```toml
[mcp_servers.subtropica]
command = "/usr/bin/python3"
args = ["-I", "/path/to/agent-plugin/skills/subtropica/scripts/mcp_server.py"]
env_vars = ["SUBTROPICA_ROOT", "SUBTROPICA_WOLFRAMSCRIPT"]
tool_timeout_sec = 240
```

Gemini CLI, `~/.gemini/settings.json`:

```json
{"mcpServers": {"subtropica": {"command": "/usr/bin/python3", "args": ["-I", "/path/to/agent-plugin/skills/subtropica/scripts/mcp_server.py"], "timeout": 240000}}}
```

The server runs on your machine and speaks to its client over standard input and output.
Applications that accept only remote servers, such as ChatGPT in the browser, cannot use it.

The option `-I` keeps `PYTHONPATH` and the working directory out of the module path of the
server. The absolute path matters if the client starts the server with a PATH that begins
with a directory of the project, such as an activated virtual environment.

An agent that reads the open skill format can use the directory `skills/subtropica/` by
itself: it holds the skill text, the command and the server.

## Where the data is

Jobs are kept under `~/.subtropica/agent/jobs/`, one directory for each job with the
request, the result and a log. `subtropica.py jobs` lists them and removes finished ones.
Removing the plugin does not delete this directory.

## Tests

```
python3 tests/test_requests.py       # parser and validation
python3 tests/test_jobs_stub.py      # supervisor and jobs, with a stand-in for wolframscript
python3 tests/test_protocol.py       # MCP protocol
python3 tests/test_library.py        # library index and search
SUBTROPICA_ROOT=<tree> python3 tests/test_kernel.py           # with Mathematica, about 25 minutes
SUBTROPICA_ROOT=<tree> python3 tests/test_runner_hostile.py   # with Mathematica, about 5 minutes
```
