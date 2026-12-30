# When something fails

## A request is refused

The answer has `error` (a short code) and `message` (what to change). Common codes:

| code | cause |
|---|---|
| `bad_character`, `syntax` | an expression contains something other than integers, names, `+ - * / ^ ( )` |
| `refused_name` | a parameter is called like a constant or a function (`Pi`, `Log`, ...) |
| `bad_label` | a mass label is not `0`, `m`, `M`, `m[i]`, `M[i]` |
| `bad_substitution` | the left side is not a kinematic symbol of the graph, or a substituted symbol occurs on a right side |
| `bad_exponent`, `exponent_too_large` | an exponent is not a number or `a + b*eps`, or is beyond the limits |
| `unknown_cni` | the library has no such entry: search first |
| `bad_job`, `unknown_job` | the job identifier is wrong |
| `bad_point` | a value of a point is not a rational number, or a name is not a symbol of the result |
| `busy` | too many calls wait for a kernel: try again later |
| `no_package`, `no_wolframscript` | the installation: run `doctor` |

## A job ends without `done`

Read `reason`, `messages` and `log_tail` of `result`.

| what you see | meaning | next step |
|---|---|---|
| `STIntegrate::undampedfallback`, then a long run | no certified integration order for the undamped scheme, the package used the older scheme | wait, or cancel and report |
| a message about linear reducibility, or "no order" | the integral is outside the reach of the method in these variables | try `find_roots: true`; otherwise report that SubTropica cannot do it directly |
| `timeout` | the user's time limit | lower `order`; a higher loop order may need hours |
| `memory` | the user's memory limit | lower `order`; report |
| `no_license_seat` | no Mathematica kernel started | another program holds the license, or the `wolframscript` in use belongs to a product that is not activated: `doctor` shows which one is used |
| `unsafe_location` (a refused start) | the package directory, the data directory, `wolframscript` or the Python interpreter lies in your project or in a temporary directory | report it to the user with the path that the message names; only the user can move it or lift the refusal. Do not try another way to run the job |
| `failed` with exit code and an empty log | the kernel died | run `doctor`; start again once |

## The installation

`doctor` reports, with the remedy for each problem: the settings in effect and where each
value came from, the Python version, the `wolframscript` in use, the package and its
version, the HyperFLINT binary and whether its version matches, polymake and ginsh, the
library, and whether the jobs directory is writable.

Settings are environment variables: `SUBTROPICA_ROOT` (the package directory, if it is not
an installed paclet), `SUBTROPICA_WOLFRAMSCRIPT`, `SUBTROPICA_MAX_KERNELS` (4),
`SUBTROPICA_TIME_LIMIT` (3600 s), `SUBTROPICA_MEMORY_LIMIT_GB` (16, or 60 % of the installed
memory if that is less), `SUBTROPICA_MIN_FREE_DISK_GB` (5). The user sets them, in the shell profile or in the
settings of the agent application. Jobs are kept under `~/.subtropica/agent/jobs/`.

Inside a sandbox the command may not be able to write the jobs directory or to start
Mathematica. Use the MCP tools there. Do not ask the user to make `~/.subtropica` writable
from the sandbox: during an integration the package reads files of the job directory as
code, so that directory must stay out of reach of anything that the user does not trust.
