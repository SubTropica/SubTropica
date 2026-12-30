# SubTropica v2 for v1 users

Every input of v1 works in v2 and returns, at Euclidean kinematics, the value that the
current v1 code returns. What changes is the subtraction behind `STIntegrate`. A divergent
integral now takes the *undamped* subtraction of G. Salvatori
([arXiv:2612.17265](https://arxiv.org/abs/2612.17265)) whenever SubTropica can certify one
integration order for it, and the subtraction of v1 otherwise. One new option,
`"Subtraction"`, selects between the two, and `"Subtraction" -> "Damped"` gives the
subtraction and the expression of v1.

"The current v1 code" is the v1 development line (1.2.16.3), from which v2 branched. Against
the released paclet 1.2.16 a few values differ, because v2 contains the fixes made on that
line since the release (the section "Fixed" of `CHANGELOG.md`). Single-scale integrals such
as the massless sunrise were complex conjugates of their Euclidean values, the propagator
form had the wrong overall sign for an odd sum of exponents, and 64 stored library results
were corrected.

Four words recur on this page.

- A **route** is one of the two subtraction schemes: the *damped route* is the tropical
  subtraction of v1 (with the Nilsson-Passare continuation where v1 needs it), and the
  *undamped route* is the new one.
- A **gauge** is the Feynman parameter set to 1, as in `"Gauge" -> {x1 -> 1}`.
- A **term** is one integrand of the undamped expansion: the integrand itself with its
  divergences regulated at the endpoints (the *bulk term*), plus one term per divergent
  cone of the normal fan.
- An integration order has a **certificate** when SubTropica has shown that every
  integration along it stays in hyperlogarithms (linear reducibility), for the bulk term
  and for every other term.

## Before the first call

Install the HyperFLINT engine of the same version as the package. On a machine that had v1,
v2 uses its own engine in place of a path that v1 saved, and says so once with the message
`STHyperFlint::savedpath`. Without HyperFLINT the package integrates with HyperIntica. The
undamped route then serves the integrals for which one of its first two searches finds an
order (section 1), and the others take the damped route. If you select an engine of another
version yourself, divergent integrals take the damped route. In both cases
`$STLastRoute["Fallback"]` gives the reason.

## 1. The same input, v1 and v2

You type the same call. Which route runs depends on the divergences of the integral, which
the package classifies before it chooses.

| the integral | v1 | v2 with default options |
|---|---|---|
| no divergence in any gauge | one integration, no subtraction | the same |
| *class G*: logarithmic divergences that v1 subtracts without a continuation, such as the massless box | damped route | undamped route if a search of at most 20 s finds a certified order, otherwise the damped route, without a message |
| *class N*: divergences for which v1 needs the Nilsson-Passare continuation, or power divergences, such as the massless double box or a box with two massive legs | damped route | undamped route; the damped route after one message if no order has a certificate |

The record `$STLastRoute` says what happened in the last call.

```mathematica
box = {{{{1, 2}, 0}, {{2, 3}, 0}, {{3, 4}, 0}, {{1, 4}, 0}},
       {{1, 0}, {2, 0}, {3, 0}, {4, 0}}};
STIntegrate[box];
$STLastRoute
(* <|"Route" -> "Undamped", "Class" -> "G", "FastPath" -> True, "Gauge" -> x1,
     "Order" -> {x2, x3, x4}, "Tier" -> "Search", "Certificate" -> "Proven",
     "Terms" -> 9, "Status" -> "done", ...|> *)

dbox = {{{{1, 2}, 0}, {{2, 3}, 0}, {{4, 5}, 0}, {{5, 6}, 0},
         {{1, 4}, 0}, {{2, 5}, 0}, {{3, 6}, 0}},
        {{1, 0}, {4, 0}, {6, 0}, {3, 0}}};
STIntegrate[dbox];         (* class N *)
$STLastRoute
(* <|"Route" -> "Undamped", "Gauge" -> x1, "Order" -> {x7, x2, x4, x6, x3, x5},
     "Tier" -> "Search", "Certificate" -> "Proven", "Terms" -> 64, ...|> *)
```

The undamped route fixes one gauge and one integration order for the whole integral, from
the bulk term alone. Three keys of the record describe that choice.

- `"Tier"` names the search that found the order. The route tries four in turn:
  `"Search"` (a depth-first search with the compatibility-graph reduction of Brown and
  Panzer), `"Table"` (the same reduction as a table over subsets of the variables),
  `"HyperFLINT"` (HyperFLINT's own search), and `"Quadratic"` (HyperFLINT's search with
  square-root letters).
- `"Certificate"` names the weakest certificate among the terms: `"Proven"` (the reduction
  along the one order, which is a theorem), `"TableOnly"` (the table alone, which has no
  complete proof), or `"HyperFLINT"` (HyperFLINT's verify mode).
- `"FastPath" -> True` marks a class-G call that tried the undamped route under the 20 s
  rule of the table (`"Route"` says whether it stayed there).

**Square-root letters.** The box with two massive legs is a class-N integral whose order
needs square-root letters. The fourth search, `"Quadratic"`, finds it:

```mathematica
box2m = {{{{1, 2}, 0}, {{1, 3}, 0}, {{2, 4}, 0}, {{3, 4}, m}},
         {{1, 0}, {2, 0}, {4, m}, {3, m}}};
STIntegrate[box2m];
$STLastRoute
(* <|"Route" -> "Undamped", "Gauge" -> x2, "Order" -> {x3, x1, x4},
     "Tier" -> "Quadratic", "Certificate" -> "HyperFLINT", "Terms" -> 8, ...|> *)
```

A checkout of the development repository also has a file of stored one-loop values, which
the paclet does not contain. There a one-loop graph with up to five legs in the library's
own labelling returns its stored value, and the record reads `"Route" -> "Stored"`.
`"Subtraction" -> "Damped"` and `"Undamped"` switch this lookup off.

**Expressions and values.** The two routes return different expressions for the same
function. Their values agree at Euclidean points, where `STVerify` works. At a physical
point, principal-branch evaluations of the two expressions can disagree. For the massless
box at s₁₂ = 3/7 + i0 they differ by 5.06 i at ε⁰: there the undamped expression is the
analytic continuation from the Euclidean region, and v1's is not.
Numbers for the kinematics in `"Substitutions"` should be Euclidean for the same reason: a
number has no i0, so a physical one puts each logarithm on its principal branch. v2 then
prints `STIntegrate::physicalpoint`. For a value at a physical point use `STNIntegrate`.

## 2. New inputs

**`"Subtraction" -> Automatic | "Damped" | "Undamped"`**, on `STIntegrate`,
`STEvaluateGraph` and `STEvaluateEulerIntegral`.

- `Automatic` (default): the table above.
- `"Damped"`: the damped route for every integral.
- `"Undamped"`: the undamped route for every integral, without the classification and with
  all four search tiers, each with its own time limit. Where the route cannot proceed (no
  certified order, an option it does not serve), the call stops with
  `STIntegrate::undampedstop` and returns `$Failed`.

**`$STLastRoute`**: the record of the last decision. `"Route"` is `"Undamped"`, `"Damped"`,
`"Stored"`, or `"None"` for an integral that needs no integration (a scaleless one). Besides
the keys above the record holds the classes of the gauges, the rejected candidates with
their reasons, the versions of the HyperFLINT library and binary, and `"Fallback"` with the
reason when the damped route ran. A run on the undamped route also writes it to
`checkpoints/<problem ID>.route.m`.

**`"StopAt" -> "AfterIntegration"` and `STAssembleNumeric`**, for results whose symbolic
assembly is too large. On the undamped route the call stops when every term is integrated,
and `STAssembleNumeric[id, point]` sums the terms on disk in numbers.

```mathematica
tri = {{{{1, 2}, 0}, {{1, 3}, 0}, {{2, 3}, m}}, {{1, 0}, {2, m}, {3, m}}};   (* class N *)
stop = STIntegrate[tri, "Subtraction" -> "Undamped", "StopAt" -> "AfterIntegration"];
STAssembleNumeric[stop["CheckpointID"], {mm -> 2}]
(* -0.25/eps + 0.67328679513998632735... + O(eps) *)
STIntegrate[tri, "Subtraction" -> "Undamped", "StartAt" -> stop["CheckpointID"]]
(* the symbolic assembly of the same terms *)
```

The point gives a number to every kinematic symbol (here `mm`, the square of `m`). The
function evaluates the sum with each contour symbol `delta[x]` set to +1 and to −1, and
fails if the result depends on a sign. We integrated the three-loop massless ladder this
way: 400 terms, 22 minutes of integration on 4 kernels, and 1.5 to 3.5 minutes for the
assembly at one point.

The stop is served by the undamped route. A class-G or finite graph under `Automatic`
prints `STIntegrate::stopatignored` and runs to the end.

**`"CertifyOrder" -> False`** skips the certificates for an `"IntegrationOrder"` of yours,
at your own risk, and says so with `STIntegrate::uncertifiedorder`.

**`STUndampedSubtraction[integrand, xvars, coeffs, order]`** returns the terms of the
undamped expansion of an Euler integral along one order, in the format of
`STExpandIntegral`.

**`STBenchmark[..., "Subtraction" -> "Damped" | "Undamped"]`** passes the route to every
symbolic case. Such a run never writes the baseline.

## 3. Inputs of v1 that act differently

The table describes a call on the undamped route: a class-N call, or any call with
`"Subtraction" -> "Undamped"`. A class-G call under `Automatic` reaches that route only when
it steers nothing. It stays on the damped route with any `"StopAt"` value, with an
`"IntegrationOrder"`, or with a value other than the default for one of these options:
`"FindRoots"`, `"Rationalize"`, `"Carry"`, `"AutoRationalize"`, `"MethodLR"`,
`"LROrderBackend"`, `"MethodPolysAndPairs"`, `"IntegrationOrderVerify"`, `"CertifyOrder"`,
`"CheckDivergences" -> True`, `"SelectFaces"`, `"Parallelization"`, `"MemoryBudget"`, and
the options of the order search and the gauge scan (`"ScorePruneFactor"`, `"EulerFilter"`,
`SolverBound`, `"Heuristic"`, `"ScanScoreInterval"`, `"TimeUpperBound"`,
`"ScoreInParallel"`, `"ScoringMemoryFraction"`, `"MemoryPercentCutOff"`,
`"SetupInParallel"`, `"GaugeStrategy"`). `"Gauge"`, `"IncludeGauges"`, `"TimeBudget"` and
`"SimplifyOutput"` do not keep it there.

| input | v1 | v2, undamped route |
|---|---|---|
| `"IntegrationOrder" -> {x3, x1, x4}` | pins the order of each face, on trust | names the gauge (the variable left out) and the order of the whole integral; the route certifies it and records `"Tier" -> "User"`. An order that is not a permutation of the variables of one gauge sends the call to the damped route, with a message |
| `"IntegrationOrder"` with per-face rules | per-face pins | the damped route |
| `"FindRoots" -> False` | no square-root letters | the three tiers with rational letters only; the damped route after one message if they find no order |
| `"TimeBudget" -> N` | budget of the order search | limit in seconds of each search tier per gauge; for class G it can only lower the 20 s |
| `"MethodLR"`, `"LROrderBackend"`, `"MethodPolysAndPairs"`, `"IntegrationOrderVerify"`, `"CheckDivergences" -> True` | steer the order search | no effect; one message `STIntegrate::undampedignored` names them |
| `"Rationalize" -> True`, `"Carry" -> True` | rationalization | the damped route, after one message |
| `"SelectFaces"` on a fresh call | indices of faces | the damped route, after one message: the indices mean faces there |
| `"SelectFaces"` on a resume from `"StopAt" -> "AfterExpansion"` | indices of faces | indices of terms |
| `"StopAt" -> "AfterExpansion"`, `"AfterLinearOrder"` | checkpoint | checkpoint with the state of the route (gauge, order, certificate) |
| `"StopAt" -> "AfterMinimalLRCheck"` | linear reducibility per gauge | the orders of the depth-first search per gauge |
| `"StartAt" -> id` | resume | resumes on the route that wrote the checkpoint; refused with `STIntegrate::undampedresume` if an option contradicts it |
| `"Gauge" -> {x1 -> 1}`, `"IncludeGauges"` | fix or restrict the gauge | the same |
| `"Gauge" -> {}`, `"Representation" -> "LeePomeransky"`, an integrator other than HyperFLINT or HyperIntica | as given | the damped route |
| `"SimplifyOutput" -> f` | applied to every coefficient | the same; the default `Simplify` gets a size limit (see the messages below) |

## 4. What looks different

**Problem IDs and files.** A run on the undamped route keeps its directories and its
checkpoint under the problem ID with the suffix `_u`, so a call prints two IDs.
`STReadResults` with the first ID reads the `_u` directories and says so.

**Messages.** A successful default call prints nothing new. The others:

| message | meaning |
|---|---|
| `STIntegrate::undampedfallback` | the damped route runs in place of the undamped one; the text gives the reason: no certified order, an option that the undamped route does not serve, a failed integration, a coefficient that cannot be made positive at a Euclidean point, or a HyperFLINT binary of another version |
| `STIntegrate::undampedstop` | under `"Undamped"`: the route cannot proceed |
| `STIntegrate::undampedignored` | options without an effect on the route |
| `STIntegrate::undampedlarge` | after the route collected a coefficient by its hyperlogarithms and zeta values, the coefficient still had more than 50,000 leaves, or `Simplify` exceeded 600 s; the route returns it collected |
| `STIntegrate::stopatignored` | `"StopAt" -> "AfterIntegration"` on a call that the undamped route does not serve; the call runs to the end |
| `STIntegrate::uncertifiedorder` | `"CertifyOrder" -> False` with an order of yours |
| `STIntegrate::undampedfailed` | a resume left terms without a result (also after a partial `"SelectFaces"`) |
| `STIntegrate::undampedcheck`, `undampedresume` | a checkpoint of the route does not match its directories or the options of the resume |
| `STIntegrate::lettercollision` | two terms on disk claim one index of a square-root letter; the assembly stops |
| `STIntegrate::badsubtraction` | a value of `"Subtraction"` other than the three |
| `STReadResults::undamped` | the directories were read under the `_u` ID |
| `STAssembleNumeric::...` | no checkpoint, unfinished terms, symbols without a value, a letter that vanishes at the point, or a sum that depends on a contour sign |

**Time before the integration.** The classification runs before either route. It takes
under a second for most integrals and grows with the number of divergent rays (about half
a minute at 13 rays). A class-G integral without a fast order spends up to 40 s in the
search once, and later calls of the session on the same integral go to the damped route
directly.

**Speed.** On an Apple-silicon laptop with 4 kernels, once the kernels are up:

| integral | undamped | damped |
|---|---|---|
| massless box | 4.5 s | 9.6 s |
| box with two massive legs | 4.3 s | 11.3 s |
| massless double box, 64 terms | 16 s | |
| a three-loop class-G case of the benchmark | 9 s | 264 s |

The Short benchmark takes 166 s and the Long one 233 s.

**Expression sizes.** Results have a size comparable to those of v1 (0.5 to 1.5 times the
leaves on the benchmark). Because the forms differ, `STBenchmark` compares a result hash
with its baseline only when both runs took the same route.

## 5. The graphical interface

`STIntegrate[]` opens the same interface. Four things changed.

- **Execution panel.** A new menu "Subtraction" with the values Automatic, Damped and
  Undamped. "Stop at" has the new value "After integration".
- **Progress.** A run on the undamped route shows seven stages: Initialization, Searching
  for an integration order, Setting up the directories, Setting the order, Setting up the
  kernels, Integrating, Collecting results. A run on the damped route shows the stages of
  v1.
- **Estimate.** For a class-N integral, "Check complexity" reports "Undamped subtraction",
  the number of terms in the gauge of the estimate and "power divergence" where it applies,
  in place of the continuation counts of v1. For class G the estimate is that of v1.
- **Options summary.** The header of the integration window lists "Subtraction: Damped" or
  "Subtraction: Undamped" when you changed it, and the logged command has the option.

Two behaviours inherited from v1 can surprise you when you test v2. A diagram with a result
in the library shows "Loaded from library" and does not integrate: press "Integrate from
scratch" to run the kernel. The estimate's verdict on linear reducibility is the one for
rational letters, so an integral that needs square-root letters (the box with two massive
legs above) shows "Not linearly reducible" and still integrates.

## 6. Comparing with v1 and reporting

To compare the two routes, run the same call with `"Subtraction" -> "Damped"` and with
`"Subtraction" -> "Undamped"`, and evaluate both results at a Euclidean point, or use
`STVerify` on each. If the two disagree, or if a call falls back unexpectedly, send the
call, `$STLastRoute`, and the file `checkpoints/<problem ID>.route.m` if it exists.

## Quick reference

| you want | v1 | v2 |
|---|---|---|
| the route of v1 | (always) | `STIntegrate[g, "Subtraction" -> "Damped"]` |
| the undamped route or a failure | not available | `STIntegrate[g, "Subtraction" -> "Undamped"]` |
| which route ran, and why | not available | `$STLastRoute` |
| your own integration order | `"IntegrationOrder" -> order` per face, on trust | on the undamped route: `"IntegrationOrder" -> order` for the whole integral, certified |
| numbers without the symbolic assembly | not available | on the undamped route: `"StopAt" -> "AfterIntegration"`, then `STAssembleNumeric[id, point]` |
| the benchmark on one route | not available | `STBenchmark[..., "Subtraction" -> "Damped"]` |
