# Requests

A request is one JSON object. The plugin reads it strictly: no duplicate keys, no `NaN`,
unknown keys are refused. Nothing in a request is evaluated as code.

## Forms

| `form` | keys | meaning |
|---|---|---|
| `graph` | `edges`, `nodes`, optional `substitutions` | a Feynman graph |
| `cni` | `cni`, optional `substitutions` | the graph of a library entry, by its `CNickelIndex` |
| `euler` | `integrand`, `variables` | an integral over positive variables |

### Graph

- `edges`: internal lines, each `[vertex, vertex, mass]`. Vertices are integers from 1.
- `nodes`: external legs, each `[vertex, mass]`. Leg `i` is the `i`-th item, with incoming
  momentum `p_i`. A leg's mass is the square root of its squared momentum.
- A mass is `0`, `m`, `M`, `m[i]` or `M[i]` with `i` from 1 to 99. Equal labels are equal
  masses. No other names are admitted as masses.

A one-loop bubble with one massive line and an off-shell leg:

```json
{"form": "graph",
 "edges": [[1, 2, "m"], [1, 2, "0"]],
 "nodes": [[1, "M"], [2, "M"]]}
```

Its result depends on `mm`, the square of the internal mass, and on `MM`, the squared
momentum of the leg.

The kinematic symbols of the result are the squares `mm`, `MM`, `mm[i]`, `MM[i]` of the
labels, and Mandelstam invariants `s12`, `s23`, ... in a cyclic basis of the legs in the
order of `nodes`.

### Euler integrand

- `variables`: names `x1`, `x2`, ... Each is integrated from 0 to infinity with the measure
  `dx`.
- `integrand`: a monomial times powers of polynomials in the variables, for example
  `x1^eps x2^eps (1 + x1 + x2)^(-3 eps)`. An exponent is a number or `a + b*eps`.
- Any other name is a parameter. A parameter may have any name of letters and digits that
  does not start a variable (`x` followed by digits), except constants and function names
  (`Pi`, `E`, `I`, `Log`, `Sqrt`, `Exp`, `Gamma`, ...) and the symbols of results (`Hlog`,
  `mzv`, `zeta`, `delta`, `Wm`, `Wp`).

## Expressions

Integers, names, `name[integer]`, `+ - * / ^`, parentheses. Two factors side by side
multiply (`3 eps`). Write a rational number as `1/2`. There are no decimal points, no
function calls, no strings.

Limits: 20,000 characters, integers of 50 digits, numeric exponents up to 20, exponents
linear in `eps`, 64 edges, 32 variables.

## Options

| key | values | default | meaning |
|---|---|---|---|
| `order` | integer from -12 to 8 | 0 | highest power of `eps` in the result |
| `dimension` | `D0 + c*eps` | `4 - 2*eps` | spacetime dimension |
| `substitutions` | object | none | kinematic symbol of the graph to a rational number or an expression |
| `subtraction` | `Automatic`, `Undamped`, `Damped` | `Automatic` | subtraction scheme |
| `integrator` | `Automatic`, `HyperFLINT`, `HyperIntica` | `Automatic` | integration engine |
| `find_roots` | `true`, `false`, `Automatic` | package default | allow square-root letters |
| `time_budget` | seconds | package default | limit of the package's search for an integration order |
| `memory_budget` | MB | package default | limit for HyperFLINT's child processes |
| `label` | text of 80 characters | none | a note kept with the job |

The left side of a substitution is a kinematic symbol that the package produces for the
graph. The right side may contain other kinematic symbols and new names, which become
parameters of the result: `{"s23": "s12*x"}` gives a result in `s12` and `x`. A symbol that
is substituted may not occur on a right side, and neither may `eps` or a name of the form
`x1, x2, ...`, which the package uses for its Feynman parameters.

The two legs of a two-point graph carry the same mass label, and the leg of a one-point
graph the label `0`: momentum conservation leaves no other choice.

The number of kernels and the limits on time, memory and disk are settings of the user
(environment variables, see `doctor`), not options of a request.
