# Changelog

All notable public-facing changes to [SubTropica](https://subtropi.ca) are
documented in this file.  The format is based on
[Keep a Changelog](https://keepachangelog.com/en/1.1.0/) and the project
adheres to [Semantic Versioning](https://semver.org/spec/v2.0.0.html).

---

## [Unreleased]

### Fixed
- **README: names of the masses.** The text named the masses of external legs `M1, M2, ...` and
  said that results contain their squares. This holds for `M[1], M[2], ...`. The package reads
  `M1` as the squared mass itself. Its behaviour is unchanged.

## [2.0.1] - 2026-12-31

This release corrects the library and the function that updates it. The integration code is that
of 2.0.0. The package accepts only a HyperFLINT library of its own version, so install both
paclets again:

```mathematica
PacletInstall["https://subtropi.ca/SubTropica.paclet"]
PacletInstall["https://subtropi.ca/HyperFLINT.paclet"]
```

### Fixed
- **`STSyncLibrary[]` never worked with the published library.** It took the list of files for an
  error page, because the digits 404 occur in the checksums, and stopped with "Central library
  manifest not available yet". In addition, it would have recorded an incomplete download as
  complete, and a damaged download would have replaced the good file. Now a file is installed only
  if its checksum is right, old entries are removed only after every download has arrived, and a
  second call fetches what is missing. The button "Sync" of the library page uses the same
  function and reports failed files.
- **Diagrams with ten or more masses.** The library page and `STCNickelToGraph` read the mass
  string of an index one character at a time, so that the mass 10 became the masses 1 and 0. Both now
  read numbers. `STCNickelToGraph` also reads vertices from 10 on when they are written as
  decimal numbers.
- **Drawings of diagrams with a line that starts and ends at one vertex.** The library page did
  not draw this line, or drew two of them on top of each other.
- **Library: the massless envelope listed one paper twice** (issue 56). The paper
  arXiv:1312.2588 computes the three-loop envelope both with all legs on shell and with one
  leg off shell, and both records stood in the massless entry. The record of the off-shell
  case is now in a new entry, "1-mass envelope"
  (`e123|e23|e3|e|:0000|000|00|1|`).
- **Library: 30 records that were imported twice.** In 23 entries one paper appeared twice with
  the same content. Each pair is now one record with the fields of both copies. Where the
  copies disagreed on the location in the paper or on the orders in ε, the record follows the
  paper.
- **Library: the author of arXiv:1802.02419.** Nine records of this thesis listed further
  people as authors, or no author.
- **Library: masses of the records imported from Loopedia.** Loopedia lists the vertices of a
  graph in another order. The import in April 2026 renumbered the graph and left the masses in
  the old order, so that masses of external legs stood on propagators. 68 records are now in the
  entries of their own graphs. Four more records of arXiv:1705.06483 had the identifiers of
  other graphs; the stored series were right and are unchanged.
- **Library: 222 records filed under a wrong graph or wrong masses.** Most of them name an
  integral with an off-shell leg or with different external masses, and stood in the entry with
  massless legs or equal masses. Others had a planar graph in place of a non-planar one, or the
  reverse. We compared the doubtful ones with the propagators or the figures of the paper.
- **Library: 119 further records merged** with a second record of the same integral from the same
  paper.
- **Library: the 79 records of arXiv:2512.13794.** This paper takes all internal and external
  masses nonzero and different; 78 of its records stood in entries with massless propagators. The
  stated geometry is now that of the maximal cut, and five massless entries that had taken their
  function class from this paper are corrected.
- **Library: 122 records of Loopedia were missing.** During the import, configurations whose masses
  Loopedia marks as "nonzero" or "arbitrary" overwrote each other. 85 records are back, and 32 are
  joined with a second record of the same integral from the same paper. The other five have a
  vertex with only two lines, which the library excludes.
- **Library: graphs with a line that starts and ends at one vertex.** Two records stood under
  graphs without that line. The double tadpole is a new topology.
- **Library: eight records with off-shell legs** stood in entries with massless legs. Two records
  had the tenth and eleventh mass equal to the first.
- **The library now has 1,830 records in 1,122 entries.** No computed result was changed or
  removed.
- **Library: 30 links to Loopedia** opened the page of another graph.

## [2.0.0] - 2026-12-30

Version 2.0.0 contains the changes of this section and those of the section "Fixes of the
v1 line since 1.2.16" below it. `TUTORIAL.md` compares the inputs of v1 and v2.

### Added
- **A plugin for AI coding agents** (`agent-plugin/`, issue 57): a skill, a batch command
  and a local MCP server with the operations doctor, library search, integration as a job,
  its status and result, and evaluation at a Euclidean point. Requests are data that the
  plugin parses itself, and jobs have limits for time, memory and disk space. It needs
  Python 3.9 and no further Python packages. `agent-plugin/README.md` states what it
  supports and its limits.
- **The compatibility-graph reduction in HyperFLINT** (not yet the
  default). The engine has the reduction that certifies integration orders for the
  undamped route (`HyperFLINT/src/integrator/cg_reduction.cpp`; operations `cg_path`,
  `cg_table`, `cg_search`, `cg_batch` of the command-line binary, documented in
  `HyperFLINT/docs/op-contracts.md`). With the internal switch
  `` SubTropica`Private`$stCGBackend = "HyperFLINT" `` the route sends its searches and
  certificates there, the terms of a chart in one process, and the route record names the
  backend, the binary with its hash, and the numbers of requests sent, answered and
  fallen back. A request that the engine does not answer goes to the Mathematica module,
  which stays in the package. An answer that contradicts itself is not used, and one that
  shows a defect of the engine ends its use for the call. The engine agrees with the
  Mathematica module on 930 fixture cases graph by graph (`scripts/cg_reference.wl`, ctest
  `hf-cg-reference-fixtures`), fails that comparison when any of its seven edge clauses is
  left out, and reproduces the 62 stored table entries of HyperInt. On the way the callers
  of the reduction were made to fail closed: a score or a certificate counts only in the
  form that a certified order gives, where before any value other than `Infinity` or
  `None` would have counted (no case of this was observed).
- A fresh call with `"SelectFaces"` keeps the damped route, where the indices mean faces:
  after one message for an integral that would take the undamped route, and with
  `STIntegrate::undampedstop` under `"Subtraction" -> "Undamped"`. Until now the undamped
  route integrated the selected terms, took the missing ones for a failed integration,
  tried two more candidates and then fell back. Terms of the undamped expansion are
  selected on a resume from `"StopAt" -> "AfterExpansion"`.
- The prebuilt macOS command-line binary of HyperFLINT links FLINT, GMP and MPFR
  statically (preset `release-dist`), like the LibraryLink library, so a checkout no longer
  depends on the FLINT version of Homebrew.
- **`"Subtraction" -> Automatic | "Damped" | "Undamped"`** on `STIntegrate` and
  both evaluators selects the subtraction route. Under `Automatic` an
  integral whose candidate gauges are all finite takes the damped route of
  v1, unchanged. An integral with a
  gauge that needs a continuation or has a power divergence takes the
  undamped route: the gauge and one integration order are fixed first, from
  the letters of the bulk term alone (depth-first search with the
  compatibility-graph reduction, then its table over subsets, then
  HyperFLINT's search with rational and with quadratic letters), every term
  of the expansion gets a certificate of linear reducibility along that
  order, and the existing integration stage runs with the order pinned. If
  no gauge and order pass, the damped route runs after one message.
  `"Undamped"` forces the undamped route and stops where `Automatic` would
  fall back; `"Damped"` is the v1 route. `$STLastRoute` holds the record of
  the last decision: the route, the classes of the gauges, the gauge, the
  order, the tier, the kind of certificate (`"Proven"`, `"TableOnly"` or
  `"HyperFLINT"`), the number of terms and the rejected candidates.
  `"CertifyOrder" -> False` skips the certificates for a user's
  `"IntegrationOrder"`.
  The searches of a tier run on the parallel kernels, one per gauge, and
  HyperFLINT's two search tiers first try every gauge with a short budget.
  The route keeps its directories and its checkpoint under the problem ID
  with the suffix `_u`. After a failed integration it clears them and takes
  the next candidate, at most twice, before the damped route runs. A
  stored one-loop value is returned only under `Automatic`.
  Every checkpoint of the route stores its state (gauge, order, rung,
  certificate), and `"StartAt"` from such a checkpoint resumes on the route
  along the same order. A resume whose `"Subtraction"`, `"IntegrationOrder"`,
  `"Gauge"` or `"FindRoots"` contradicts the checkpoint is refused with
  `STIntegrate::undampedresume`. `"StopAt"` on the route: `"AfterExpansion"`,
  `"AfterLinearOrder"`, the new `"AfterIntegration"` (the results of the
  terms stay on disk, and the resume performs the assembly only), and
  `"AfterMinimalLRCheck"`, which returns the candidates of the search tier
  per gauge. Immediately before the integration the route checks that every
  term's directory holds the order of the route restricted to its variables
  and the letters that were certified, and stops with
  `STIntegrate::undampedcheck` otherwise.
- **`STAssembleNumeric[id, point]`** assembles a finished integration in
  numbers, for results whose symbolic assembly is too large: it evaluates the
  result of every term on disk with ginsh at a kinematic point, sums them
  with their prefactors and powers of eps, and returns the series with
  numerical coefficients. `id` is the checkpoint ID, for example the one
  returned under `"StopAt" -> "AfterIntegration"`. Every contour symbol
  `delta[x]` is taken at both signs, and the function fails when the sum
  depends on a sign beyond `"Tolerance"` (default 10^-10, relative).
- The record `$STLastRoute` of the undamped route is also written to
  `checkpoints/<problem ID>.route.m`, and it now holds the numbers of
  nonlinear factors that the integrator skipped per term, the versions of
  the HyperFLINT library and command-line binary, and the status of the
  run. The route requires the command-line binary of the package's own
  version: with another binary the two HyperFLINT search tiers are off, and
  with HyperFLINT as the integrator the damped route runs after one message.
- On the undamped route `"TimeBudget" -> N` is the limit in seconds of each
  search tier per gauge (the depth-first search, the table, HyperFLINT's two
  searches). Options of the damped route that have no effect there
  (`"MethodLR"`, `"LROrderBackend"`, `"IntegrationOrderVerify"`,
  `"MethodPolysAndPairs"`, `"CheckDivergences" -> True`) are named in one
  message `STIntegrate::undampedignored` when they are given with another
  value than their default. A search of the reduction and the certification
  of a candidate each have a memory limit (2 GB and 4 GB of the kernel's own
  evaluation).
- UI: the progress display has the stages of the undamped route, the
  Execution panel has a "Subtraction" select and the stop value "After
  integration", and the estimate names the undamped subtraction with its
  number of terms for an integral that takes it.
- `STAssembleNumeric` replaces the algebraic letters `Wm[i]`, `Wp[i]` of the
  term results by their roots (until now it failed on a result with such
  letters, which the quadratic rung produces beyond the leading orders),
  evaluates the functions on the parallel kernels when a pool exists
  (`"Parallel"`), and fails with `STAssembleNumeric::singularterm` at a point
  where a letter of a result vanishes.
- On the undamped route the default output simplification does not hand a
  coefficient of more than 50,000 leaves to `Simplify`, and gives `Simplify`
  at most 600 s on a smaller one. A larger coefficient is first collected
  by its functions (`Hlog`, `Log`, `mzv`, `zeta`) with `Together` on their
  coefficients, and gets `Simplify` if the collected form is within the
  limit. A coefficient that stays above the limit, or on which `Simplify`
  does not end in its time, stays collected: the call prints
  `STIntegrate::undampedlarge`, and `$STLastRoute` counts such coefficients
  under `"LargeCoefficients"`. A
  `"SimplifyOutput"` other than `Simplify` is applied as given. (For a
  two-loop library entry whose integration takes seconds, `Simplify` on the
  614,555 leaves of its ε⁰ coefficient ended with the kernel exiting within
  15 minutes.)
- Letter indices are kept apart across launcher calls. A resume of a partly
  integrated run with `"FindRoots"` on gave a re-integrated term the indices
  `Wm[i]`, `Wp[i]` of a term already on disk, with other roots, and the
  assembly then substituted the wrong root without a message, on both
  routes. The launcher now starts its indices above those on disk, a merge of
  letter tables that finds one index with two roots stops with
  `STIntegrate::lettercollision`, and `STAssembleNumeric` substitutes each
  term's own roots.
- On the undamped route an abort of the engine's period conversion
  (`ZeroInfPeriodAsMpl::contour`: a letter on the integration path) is a
  failed candidate: the route takes the next candidate, or hands over to the
  damped route with its one message. It no longer ends the call.
- **Logarithmically divergent integrals without a continuation (class G)
  take the undamped route when its search is fast.** Under `Automatic`, a
  call whose gauges are all finite or of class G runs the depth-first search
  of the undamped route with one budget of 20 s per call. If the search
  finds an order with a proven certificate for every term, the integral
  takes the undamped route (`$STLastRoute` has `"Class" -> "G"` and
  `"FastPath" -> True`). Otherwise the damped route runs as in v1, without
  a message. The damped route also keeps every call with a `"StopAt"`
  value, a resume, a user's `"IntegrationOrder"`, or an option that steers
  its own order search, gauge choice, faces or resources with a value other
  than the default (`"FindRoots"`, `"Rationalize"`, `"Carry"`, `"MethodLR"`,
  `"LROrderBackend"`, `"MethodPolysAndPairs"`, `"SelectFaces"`,
  `"Parallelization"`, `"ScorePruneFactor"`, `"Heuristic"`,
  `"MemoryBudget"` and the other scan and search options). `"TimeBudget"`
  lowers the budget of the search and does not raise it. The certificates
  of the candidates end at most one more budget later. If the integration
  on the fast path fails, the damped route follows with one message. After
  a search without an order or a failed integration, later calls of the
  session on the same integral go to the damped route directly. The
  two routes give two expressions with the same value at Euclidean points,
  where the package verifies its results. Evaluated with principal branches
  at a physical point, the two expressions can differ. `"Subtraction" ->
  "Damped"` gives the expression of v1.
- `STBenchmark` records the subtraction route of each case, stores it in
  the baseline, and compares a result hash with the baseline's only when
  both runs took the same route. A baseline without routes counts as one of
  the damped route.
- The undamped route accepts a power-divergent ray on a cone that is not
  simplicial. The term takes the simultaneous coefficient at the depths of
  all extreme rays and the volume of the whole cone (Theorem 2 of
  G. Salvatori's note "Subtracting power divergences", 15 December 2026).
- `STBenchmark` has the option `"Subtraction" -> Automatic | "Damped" |
  "Undamped"`, which it passes to every symbolic `STIntegrate` case. A run
  with `"Damped"` or `"Undamped"` never writes the baseline, also under
  `"UpdateBaseline" -> True`, which it ignores with a message.
- `scripts/revalidate_library.wl` takes arguments for sweeps of the v2 tree:
  a run directory (`rundir=`), options passed to `STIntegrate`
  (`opt.Subtraction=Undamped`), the route record of every call in its row
  with a check of the expected route (`expectroute=`), a comparison at more
  than one verification point (`points=`), and the recomputed value at both
  signs of its contour symbols (`deltaboth=1`). It points the package at the
  HyperFLINT binary of the checkout under test.
- A checkpoint of the undamped route is bound to its run: it holds a
  manifest of its term directories with hashes of their integrands and a
  seal over gauge, order and expansion. A resume stops with
  `STIntegrate::undampedcheck` when a directory is missing, added or
  rewritten, and is refused when the stored order was changed. A resume from
  `"AfterIntegration"` integrates terms that have no result.
- **`STUndampedSubtraction[integrand, xvars, coeffs, order]`** expands an Euler
  integral by the undamped subtraction formula of G. Salvatori
  (arXiv:2612.17265) along one integration order: the bulk term plus one term
  per divergent cone of the normal fan, each on a coordinate section with its
  volume. The result has the format of `STExpandIntegral`. A cone that is not
  simplicial gets its volume from a triangulation by its own rays. A ray of
  degree k > 0 contributes through the slice of depth k (proved in
  G. Salvatori's note "Subtracting power divergences" of 15 December 2026,
  also for a cone that is not simplicial, which the builder accepts since
  2026-12-21). The function rejects, with a reason, an input
  outside the formula's hypotheses: a numerical coefficient that is not
  positive in a factor with a negative or eps-dependent exponent, a
  coefficient or an exponent with a symbol it cannot handle, a polytope that
  is not full-dimensional. The undamped route of `STIntegrate` uses this
  expansion.
- **Compatibility-graph reduction** as a private module (`stCG...`), a port of
  HyperInt's reduction with the rules of Panzer's thesis (Definition 3.6.12,
  proven along one order by Proposition 3.6.15) and of Brown
  (arXiv:0910.0114). It drives the order search of the undamped route.
- **HyperFLINT reports the nonlinear factors it skipped.** The response of an
  integration request carries `"dropped_nonlinear_factors"`: the number of
  factors of degree two or more in the integration variable that the
  transform step skipped. The count is zero when the integration was exact
  whatever the order. The package records it per term and per face
  (`droppedFactors.m`) on the `"Parallelization" -> All` launcher; for
  HyperIntica terms the record needs a private switch that empties its caches
  before each term. Values do not change.
- Tests: `scripts/test_cg_reduction.wl`, `scripts/test_undamped.wl` and the
  C++ test `hf-dropped-nonlinear-counter`, all registered with ctest.
- **`STCGTable[polys, xvars]`** returns the polynomial reduction table of
  the HyperFLINT order search in the layout of HyperInt's table `L[S]`: an
  Association from each set of integrated variables to the irreducible
  polynomials left after integrating them out, i.e. the possible
  singularities of the partial integral.  The entry of a set S is built
  recursively: the entry of S without e is reduced by each variable e of S
  (leading coefficients, constant terms, discriminants and pairwise
  resultants) and the results are intersected.  Unlike `cgReduction` there is
  no compatibility graph and monomial letters are kept: on a subset that every
  order integrates linearly an entry contains the `cgReduction` entry, and it
  can hold extra letters.  Every subset has an entry.  Lists of groups (one
  per addend) are reduced separately (`"PerGroup"`).  As in the order search,
  expensive reduction steps are skipped and the affected entries reported;
  `"Complete" -> True` computes every step.  The engine side is a new
  `"table_only"` mode of the `find_lr_orders` op.

### Fixed
- **The start of the parallel kernels took more than a minute.** After loading the package,
  every new subkernel received the definitions of the whole package a second time (38 MB),
  through `DistributeDefinitions` of two launcher functions. The subkernels now use what
  they loaded. The first call of a session on the massless box with two kernels takes 18 s
  in place of 83 s, with the same result.
- The install hints of `ConfigureSubTropica` for FIESTA, PolyLogTools, Libra and DiffExp
  named repositories that no longer exist. The hints and the README have the current ones.
- **Repairs of defects in code that v2 inherits from v1** (the "side
  findings" of the v2 work, gates in `scripts/test_side_findings.wl`):
  - Loading the package took session variables away. It exported 177 local names
    of its start-up code (`args`, `opts`, `vars`, `data`, `result`, `path`,
    `v`, `i`, `x`, ...), so a session variable of such a name had no value
    after the load, and package loops over `v` and `i` failed for integration
    variables of that name. The package now exports only the names that its
    declaration block lists (`scripts/test_exports.wl`). Code that used an
    accidental name with its context, such as `` SubTropica`vars ``, has to
    drop the context.
  - Library: 66 imported phi^4 self-energies (arXiv:1705.06483, 3 to 6 loops, an odd
    number of propagators) had the sign of Euclidean propagators 1/k^2. They now
    have the sign that `STIntegrate` gives, with the propagators 1/(q^2 - m^2)
    (`scripts/fix_period_import_signs.py`). Fresh integrations confirm the sign for
    all 16 of them through five loops.
  - Library: the vacuum banana with four massive lines (`1111||:1111||`) had the value
    of the banana with one massive line. The new value starts at 2 m^4/eps^3 and agrees
    with pySecDec.
  - `STComputeAndVerify` marks a record that passed its numerical check as `verified`,
    which the interface needs to show the badge. Nine records of the library have the
    mark now.
  - Library: the massless penta-triangle `123|24|e|e5|e5|e|` has the class "MPL"
    and no longer "elliptic"; the entry `123|e4|e4|e4||:011|20|01|31||` has the
    leg masses `M[1]`, `M[2]` and 6 propagators; the tadpole topology has one leg.
  - Numerical kinematics outside the Euclidean region, such as `"Substitutions" ->
    {q[1]^2 -> 5}`, gave a value on the wrong side of the branch cut without a message:
    the massless bubble has `2 - Log[5] - I Pi` at eps^0 where the Feynman i0 gives
    `2 - Log[5] + I Pi`. The value is unchanged, and the call prints
    `STIntegrate::physicalpoint`, which refers to `STNIntegrate` for such a point.
    There is no message if a symbol is left among the invariants, as in `{MM1 -> z zb,
    MM2 -> (1 - z) (1 - zb), MM3 -> 1}`, and none for an integrand given as a tuple.
  - A session value of `m` or `M` changed the integrand: after `m = 1`, or in
    `Table[STIntegrate[g], {m, 1, 3}]`, every 1 of the integrand became `mm`, without a
    message. The public functions now ignore session values of the names that the
    package uses for itself; the numbers in the graph are used as they stand.
  - `STNIntegrate` and `STToPySecDec` with fractional exponents: pySecDec received the
    exponent 3/2 as 1 and 1/2 as -1, and returned the value of that integral without a
    message. Packages compiled for such exponents are built again.
  - `GetAlgebraicBackSubRules[expr]` prints a message for an expression that belongs to
    no recorded result when different results have different roots.
  - A user abort after a period conversion that failed and was replaced by another
    attempt ends the evaluation again and is no longer turned into `$Failed`.
  - An engine of another version that is found first, for example an old local build,
    gives way to the engine of the package.
  - Two sessions that evaluate one integral with pySecDec at two kinematic points no
    longer share the script that contains the point.
  - Two sessions in one working directory (two notebooks start in the same one)
    used the same file names: the polymake scripts were `trop1`, `trop2`, ..., and
    two fresh kernels that make the same calls number their problem IDs alike. One
    session deleted or read the files of the other, and a call failed. A default
    problem ID now ends with the process number (`SubTropicaID$7781p9299`), and so
    do the names of the polymake files.
  - A time limit around a call, `TimeConstrained[STIntegrate[...], t]`, could end
    the whole evaluation instead of the call: eight places of the package passed
    an abort on in a way that turned the end of the limit into an abort of
    everything around it. In a test with eight limits, three of seven that
    expired did so.
  - `STNIntegrate` returned 0 for a loop-momentum numerator such as
    `l[1].l[2]` with `Method -> "pySecDec"`, without a message. pySecDec 1.6
    truncates the coefficient 1/2 in its quadratic form; the same happened for
    every propagator with an odd coefficient of `l[i] l[j]`. The package now
    multiplies such a propagator by an integer and compensates the factor.
    `STIntegrate` was not affected.
  - `STNIntegrate` could return the value of another integral: two calls with
    the same propagators in a different order and the same list of exponents
    shared one compiled pySecDec integral. For the bubble with masses 1 and 2
    at q^2 = -3, `{A, B}` and `{B, A}` with the exponents `{2, 1}` gave
    -0.2310 both times, where the second is -0.1491.
  - A propagator integral with a loop-momentum numerator and a mass could lack a
    term of its expansion (`STwrapError`), since the scalar product `q[1].q[1]`
    was no admissible name for HyperFLINT.
  - A substitution written as `q[1].q[1] -> -5` was ignored for propagators
    without an explicit scalar product; only `q[1]^2 -> -5` worked.
  - A session value of `d`, as in `Do[STIntegrate[..., "Dimension" -> d - 2 eps],
    {d, {4, 6}}]`, entered the integrand and gave a wrong one without a message,
    because the package used the exported `d` as a placeholder for the
    dimension. The same holds for `dimension`, `numerator` and `Gauge`.
  - A `HyperFlintPath` saved by v1 kept the engine of v1 in v2. A saved path
    whose program is missing or has another version now gives way to the
    package's own engine, with the message `STHyperFlint::savedpath`. The saved
    file is left as it is.
  - On an Intel Mac with the HyperFLINT add-on, every integral with the default
    settings failed with `STHyperFlint::clidisabled`: the add-on holds the
    program for that platform and no in-process library, and the package refused
    the program. The package now uses the program if the installation has no
    library and the program has the version of the package.
  - `SubTropica.wl` loads the `HyperIntica.wl` of its own directory. Without a
    prepared `$Path` it could take the file of another version.
  - An earlier result with algebraic letters `Wm[i]`, `Wp[i]` lost their
    meaning with the next integration, because every integration numbers its
    letters from 1. A numerical evaluation then failed or, if the later result
    had letters too, gave a wrong value without a message.
    `GetAlgebraicBackSubRules[result]` returns the roots that belong to
    `result`, and `STVerify` uses them.
  - The verification point of a graph could lie on a boundary of the
    kinematics at most seeds (`s12 + s23 = M^2` for the library entry
    `1123_e_e4_e4_e_/0000_1_00_00_1_`), where the result cannot be evaluated.
    Such a point is now shifted. Points of other graphs are unchanged. A
    relation between two letters that holds at every point no longer rejects
    every seed.
  - An integral whose period conversion cannot decide the side of a contour
    (`ZeroInfPeriodAsMpl::contour`) ended with an abort, which also ended the
    evaluation around the call. The call now returns `$Failed`.
  - A call with an output order below the leading pole of the integral
    (`"Order" -> -3` for an integral that starts at eps^-2) returned
    `O(eps)`, which reads as zero through eps^0. It now returns the order
    term of the request, `O(eps^-2)`.
  - A massless tadpole returned a series whose coefficient was the text of
    a note ("This diagram vanishes in dim-reg ..."). `STGenerateIntegrand`
    now returns 0 for a diagram without a scale, and `STIntegrate` an empty
    series.
  - `STIntegrate[{pref, integrand, {}, {}}]` (no integration variables)
    ended with `Throw::nocatch`. It returns its value.
  - An unknown value of `"StopAt"` was ignored and the call ran to its end.
    It now ends at once with `STIntegrate::badstopat`.
  - The stored one-loop values answered calls that asked for something the
    stored series does not reflect: `"StopAt"`, `"StartAt"` and
    `"SetProblemID"` (no stop, no resume, no files), and
    `"Normalization"`, for which the stored series is a wrong value (by
    EulerGamma at eps^0 for `"Normalization" -> 1`). Such calls, and calls
    with `"Numerator"`, `"Substitutions"`, `"EuclideanRegionQ"` or
    `"TopSectorOnly"`, are now computed.
  - The run directories of a problem ID were matched by the pattern
    `integrands/<id>*`, which also matched every ID of which `<id>` is a
    prefix (the default IDs `SubTropicaID$798` and `SubTropicaID$7986` of
    two sessions in one working directory). A run could add the other's
    results to its sum and clear the other's directories. The directories
    of an ID are now `<id>` and `<id>_<suffix>` only.
  - `STResetKernelCaches[]` and the benchmark's reset overwrote the flag
    `$NoAlgebraicRootsContributions` as if it were a cache, so that a call
    with `"FindRoots" -> False` set a contribution with a nonlinear factor
    to zero on the first call of a session and failed on it after a reset.
    The reset leaves the flag alone, and `"FindRoots" -> False` sets it to
    `False` on every call (no silent zero).
  - The default `"SimplifyOutput" -> Simplify` had no limit on the damped
    route, and the kernel exited on a coefficient of 614,555 leaves. The
    damped route now uses the bounded simplification of the undamped route,
    with the message `STIntegrate::largecoefficients` when a coefficient is
    left collected.
  - `HyperIntica[f, {p, q, r}]` with three variables on which `f` depends
    integrated `p` from `q` to `r`. It integrates over the three variables,
    as `HyperInt` does. An integral over `x` from `a` to `b` whose
    integrand depends on the symbols `a` and `b` is written
    `HyperIntica[f, {x -> {a, b}}]`.
  - The Maple command file of the HyperInt route stayed open after each
    call (one file descriptor per call).
  - `STIntegrate::undampedfailed` counted the places of a missing term in
    the result, not the terms (v2 development line).
- A graph call that took the undamped route left the record of its inner
  call in `$integrationResult`, without the graph, so that `STSaveResult[]`
  filed the result under the Nickel index "unknown". The route now writes
  the record of the graph (v2 development line).
- `STReadResults` on the problem ID that a call prints returned an empty
  list after a run of the undamped route, whose directories are under the ID
  with the suffix `_u`. It now reads those, with a message (v2 development
  line).
- After a failed integration on the undamped route, the damped route of the
  same call ran with per-call settings of the route's inner call on the
  parallel kernels (among them the mark of an explicit `"Rationalize"`).
  The settings of the outer call are restored (v2 development line).
- **`STToGinsh` no longer leaks a file descriptor per call.** It wrote its
  temporary input with `WriteString[fileName, ...]`, which leaves the stream
  open. A kernel that had evaluated about a thousand expressions numerically
  died with "The product exited because of a license error" once a descriptor
  number passed 1024.
- **Malformed integrands now fail fast with a clear message instead of
  crashing in the polymake bridge** ([#51]).  `STPreAnalysis` (and every
  entry point that parses Euler integrands) assumed the integrand is a
  monomial times a product of powers of polynomials without checking; a
  top-level *sum* -- typically a paper example pasted from a PDF with a lost
  superscript, e.g. `(1+x1+x2) - 3 eps` in place of `(1+x1+x2)^(-3 eps)` --
  was taken apart addend-by-addend as if the addends were factors and died
  deep in the polymake bridge with `StringJoin::string` spam, `polymake exit
  status:256`, and a garbage return value.  The parser now validates the
  integrand shape and fails with the new `General::stbadintegrand` message
  (which includes the lost-superscript hint) and `$Failed`; when the
  rejected sum matches the lost-superscript paste shape (a single
  variable-dependent addend with a unique exponent-1 polynomial factor,
  plus a variable-free remainder), the parser reconstructs the intended
  integrand and suggests it via `General::stdidyoumean` (for the example
  above: "Did you mean: `x1^eps x2^eps (1+x1+x2)^(-3 eps)`").  A constant or
  non-polynomial product reaching the tropical-data layer is likewise
  refused with `General::stconstpoly` instead of generating a broken
  polymake script.  Failures are never cached and propagate as `$Failed`
  through every entry point: `STIntegrate` / `STEvaluateEulerIntegral`
  return `$Failed` (with `STEvaluateEulerIntegral::expansionfailed`)
  instead of an empty or sentinel-carrying series, and `STPreAnalysis`,
  `STSubtractionFormula`, `STNewton`, `STGetRegionVectors`, and the
  tropical helpers all fail closed.  The validation covers the
  single-power and pure-monomial fast paths too (variable-dependent
  exponents such as `(1+x1)^x2` are rejected), and `STNewton` now checks
  its input before `CoefficientRules` silently treats a non-polynomial
  as a constant.
  Two adjacent parser defects fell in the same sweep: a bare-polynomial
  integrand (top-level `Plus`, e.g. `1 + x1 + x2`) was silently mis-parsed
  as the monomial `x1 x2`, and a pure-monomial integrand crashed on
  `Transpose[{}]` instead of being reported as scaleless.
  `STPreAnalysis::usage` now states the required input form.

[#51]: https://github.com/SubTropica/SubTropica/issues/51

## [2.0.0] - Fixes of the v1 line since 1.2.16

These changes were made on the v1 line after the release of 1.2.16. No 1.2.17 was released,
and 2.0.0 contains all of them.

### Fixed
- **STIntegrate results are no longer the complex conjugate of the F - i0
  result when -F has a factor free of the Feynman parameters.** To bring an
  integrand into its monomial-polynomial form, `STFactor` applied
  `PowerExpand`, which treats every symbol as positive, so
  `(-MM x1 x2 x3)^(1 - 2 eps)` became `(-1)^(1 - 2 eps) MM^(1 - 2 eps) ...`.
  The factor `(-1)^(-2 eps) = E^(-2 Pi I eps)` belongs to `MM - i0`: the
  massless sunrise came out as `MM (-13 + 4 I Pi + 4 Log[MM])/8` at `eps^0`
  instead of `MM (-13 + 4 Log[-MM])/8`. Such a result is complex in the
  Euclidean region and is the complex conjugate of the Feynman value in the
  physical region. The expansion now acts only on the integration variables,
  so a factor free of them keeps its sign inside its power. Single-scale
  propagator-type integrals, such as massless sunrises and spectacles, were
  affected. At a physical point of the two-loop bubble-box with one massive
  line, pySecDec with contour deformation gives `-144.704 - 67.545 I` at
  `eps^-1`; the corrected result reproduces it, and the old one had `+202.6 I`.
- **60 stored library results, in 57 entries, are replaced by their complex
  conjugates.** They carried the same `MM - i0` side and were complex at their
  verification points. Their conjugates are real there, and recomputing 58 of
  them with the corrected code gives the conjugate to machine precision.
  STVerify against pySecDec passes for 51 of them; the other nine are
  three-loop graphs whose pySecDec runs exceed the time limit. Each record logs
  the change under `structural.corrections`.
- **Four imported three-loop results are replaced by recomputations that
  evaluate correctly.** The massless four-point integrals bubble
  double-triangle (a) and (b), sunrise-box and bubble triangle-box (b),
  imported from arXiv:2111.13595, are written with harmonic polylogarithms
  whose letters lie in (0, 1) at Euclidean points. SubTropica's evaluator,
  which STVerify and the GUI use, put them on the wrong sheet there: they
  came out complex and disagreed with pySecDec beyond the leading pole.
  STIntegrate's results for the same graphs are the same functions (they
  reproduce the pySecDec values recorded at import, and the recorded leading
  coefficient of the bubble triangle-box at two physical points), evaluate
  correctly, and agree with pySecDec at the verification points to about
  `10^-4`. They replace the imported expressions; each record keeps the
  import's provenance under `structural.corrections`.
- **STVerify finds the Euclidean region of the massive spectacles graph in a
  fresh kernel.** `stCanonicalizeGraphMasses` remapped the Global twins of `m`,
  `M`, `mm` and `MM` with `Symbol["Global`M"]` and so on, which created them on
  the first call. The `General::shdw` messages of that call made the
  Euclidean-region search report no region. Only twins that already exist are
  remapped now, and the four shadowing messages no longer appear on the first
  integration of a session.
- **STVerify's propagator and Euler forms work, and evaluate at Euclidean
  points.** A massive bubble in propagator form, written the STIntegrate way
  (`M[1] -> Sqrt[s]`), failed to build in pySecDec, because the propagator
  backend read leg masses only from `p[i]^2` rules; it now also reads `M[i]`,
  `M<i>` and `M<i>sq`. The propagator form takes the symbolic Substitutions of
  the STIntegrate call, builds the Euler integrand with them, and picks a
  Euclidean point for the remaining symbols. In the Euler form, the point went
  through the substitution normalizer, which renames `mm` to `m` and `MM` to
  `Msq`, so the backend's lookup of `mm` failed. The point is now taken on the
  coefficient symbols themselves, and by default it is Euclidean, also for
  `STNIntegrate` on an Euler integrand. Both forms evaluate the symbolic result
  with the iε of the graph form and warn when it is complex at a Euclidean
  point.
- **STIntegrate's propagator form has the correct overall sign when the
  exponents add up to an odd number.** `STSymanzik`, which builds the Feynman
  parameter integrand from a propagator list, omitted the factor `(-1)^N`,
  where `N` is the sum of the exponents with numerators counted negatively;
  for a non-integer sum the factor is the phase `E^(-I Pi N)` of the `+i0`
  prescription, and the prefactor is then complex.
  The graph form has applied this factor since 1.0.267, and pySecDec's result
  contains it. Without it the propagator form computed the integral of the
  product of `(-D)^(-nu)` instead of `D^(-nu)`, with `D = q^2 - m^2`: the
  one-loop triangle with one massive leg came out as `-1/(eps^2 s) + ...`,
  minus its graph-form value. The GUI's propagator mode, which calls
  `STSymanzik`, had the same sign. With the factor, the propagator form
  reproduces the closed forms of the massive bubble with a numerator `(l+p)^2`
  (the tadpole plus `m^2` times the bubble) and with a squared propagator.
  `scripts/test_numerators_pysecdec.wl` no longer applies the compensating
  sign it carried, and 17 of its 18 integrals agree with pySecDec, among them
  the six one-loop integrals whose exponents add up to an odd number; the
  remaining one, a sunrise with an `l1.l2` numerator, failed in the same way
  before. The harness also loaded `SubTropica.wl` from another worktree and,
  through a bare file name, could load an installed paclet instead; it now
  loads the copy in its own tree. No library result is affected, since all of them were computed from
  graphs. The example of Sec. 4.2 of the SubTropica paper (Listing 22, the
  family of arXiv:2509.18017, Eq. D.11, with five propagators net) used
  `"Normalization" -> -(4 E^EulerGamma)^(2 eps)`, whose minus sign stood in
  for the missing factor; with the factor, `(4 E^EulerGamma)^(2 eps)`
  reproduces the same values, and the benchmark case uses it.
- **STIntegrate with `"KernelsAvailable" -> 1` no longer launches
  subkernels.** When `Parallel`` is loaded with its default `"AutoLaunch" ->
  Automatic`, it arms an automatic launch of the default pool, one subkernel
  per processor core, on the first `ParallelEvaluate`, `ParallelMap`,
  `ParallelTable` or `WaitAll` with no kernel running. Launching a pool
  disarms it, but in a wolframscript session no pool had been launched, so
  the first parallel call of a serial integration started 14 subkernels on a
  14-core machine; `STResetKernelCaches[]` did the same. The serial setup now
  disarms the trigger, and `STResetKernelCaches[]` skips its subkernel step
  when no kernel runs. The integrand expansion of the massless sunrise takes
  0.8 s instead of 9 s, and the "No parallel kernels available" messages of
  the serial path are silenced. After a serial integration, a `ParallelMap`
  of the user's own runs sequentially until kernels are launched with
  `LaunchKernels[]` or `STSetupKernel[n]`.
- **`STNIntegrate[..., "Method" -> "FIESTA"]` has the correct sign for
  non-unit exponents.** FIESTA returns the integral of the propagators
  `m^2 - q^2`, and the wrapper converts it to SubTropica's `q^2 - m^2` with
  `(-1)^nEdges`, which is the right factor only when every exponent is 1. It
  now uses `(-1)^N`, with `N` the sum of the exponents passed to FIESTA.
- **STVerify no longer reports "No Euclidean region found" for a graph that
  has one.** On a two-loop triangle with a massive bubble on one side, STVerify
  found the Euclidean region and integrated there, but evaluated the symbolic
  result with the internal masses exactly real. The result carries
  `L (2 Pi I + 2 Log[-mm2])`, real only for `Log[-mm2] = Log[mm2] - I Pi`, so
  `Log[-mm2]` sat on its branch cut and the symbolic value picked up a spurious
  imaginary part. STVerify then retried at a non-Euclidean point, which it
  refuses to use, and printed the message about region finding. The internal
  masses now carry `+i 10^-12` relative, far below the shifts of the external
  invariants, so they decide only arguments built from the masses alone. The
  imaginary displacements of the external invariants are also solved for
  exactly: with the machine-precision solve the same triangle still failed at
  points with `mm2 > 4 mm1`, and it passes with exact values. A symbolic value
  that is still complex at a Euclidean point draws `STVerify::euclideanComplex`,
  and the comparison with the numerical value goes ahead. For the 156 library
  entries whose results were evaluated before and after, the real parts at
  their verification points move by at most 6*10^-10.
- **polymake, ginsh, python3 and Singular are found on Linux without
  configuration** ([#54](https://github.com/SubTropica/SubTropica/issues/54)).
  Their default paths were hard-coded to `/opt/homebrew/bin`, so on Linux the
  welcome banner reported polymake and python3 missing, polymake calls failed,
  and the GUI refused to start until `PolymakePath` and `PythonPath` were set
  by hand. The defaults now come from the kernel's `$PATH` and the standard
  install directories (`/usr/local/bin`, `/usr/bin`, Linuxbrew, `~/.local/bin`
  and the conda base prefixes on Linux; `/opt/homebrew/bin`, `/usr/local/bin`,
  `/opt/local/bin` on macOS). A command given by bare name is resolved through
  `$PATH` without requiring `which`, which some minimal Linux installations
  lack, and never against the working directory. A saved config that still
  holds the old built-in defaults, which every `ConfigureSubTropica` call used
  to save (the Homebrew paths, and an empty `SingularPath`), gives way to the
  new defaults on a machine where those paths do not exist; every other saved
  path is kept.
- **The GUI uses the configured Python interpreter.** It checked
  `$PythonCommand` but then ran whichever `python3` came first on the kernel's
  `$PATH`, which it inherits from the front end: on macOS, the Xcode stub in
  `/usr/bin`.
- **`STInstallDependency["pySecDec"]` starts pip with the configured
  interpreter.** It passed an undefined symbol in place of `$PythonCommand`.
  Where that interpreter is marked externally managed (PEP 668, as Homebrew
  and Arch Python are), pip still refuses, and pySecDec belongs in a virtual
  environment set with `ConfigureSubTropica[PythonPath -> ...]`.

## [1.2.16] - 2026-09-28

### Added
- **`Applyd` has a reference page** in the Documentation Center (usage-only
  page with the Möbius-map example of the paper's Sec. 4.3 listing) and a
  guide entry.
- **`Applyd` is public again.** The differential-form helper of the paper's
  Sec. 4.3 listing (`Applyd[expr, {x}]` applies the exterior derivative to the
  `d[x]` factors of `expr`, with the wedge-product rules) was public in v1.1.0 and
  had been private since the namespace refactor; it now carries a usage message,
  as does `d`.

### Changed
- **The benchmark case `eulerIntegrands[2]` is the true energy-energy
  correlator integrand** (arXiv:2512.23791 (A.14) at `J1 = 1`, `J2 = 2`, the
  quadratics `P`, `Q` of (3.17) in the denominator through
  `STFactorAndTrackRoots`). It used to divide the factored numerators by the
  numerators, which cancelled both quadratics and integrated `(1+x)^-3` in
  disguise; its hash and timing change, its eps^0 coefficient with the roots
  restored equals `Integrate[(1-x)/(P Q), {x, 0, 1}]`.
- **`"FindRoots"` and `"IntegrationOrder"` are string-keyed options** like
  the other pipeline options (`STIntegrate[diag, "FindRoots" -> True]`); they were
  the two legacy symbol-keyed exceptions, and `Options[STIntegrate]` now
  reports the quoted form.  The bare-symbol spelling `FindRoots -> True` /
  `IntegrationOrder -> {...}` stays accepted on every function (option
  names are matched by symbol name), so existing notebooks are unaffected.

### Fixed
- **`STFactorAndTrackRoots` (the paper's Sec. 4.3 energy-energy correlator
  example) never integrated under the default engine.** The roots it minted
  were `Unique` temporaries of `HyperIntica`Private`` (`abc$7634`), names the
  HyperFLINT bridge cannot carry, so the face came back as
  `STwrapError["... not yet integrated!"]` (the HyperIntica engine was fine).
  The roots are now the indexed symbols `label[1]`, `label[2]`, ... of the
  caller's context; `explicit[label]` accumulates them (a repeated call reuses
  the symbols, `explicit[label] =.` resets); and the function refuses a label
  with definitions or a reserved name, and a polynomial of degree zero in the
  variable (the old code returned `0` silently).
- **Symbol names the HyperFLINT tokenizer cannot carry are aliased instead of
  refused.** A Greek letter in a kinematic symbol (`\[Delta]J1`, the expansion
  parameters of the same Sec. 4.3 listing) or a `$` in a temporary made every
  HyperFLINT request fail (`inadmissible symbol name`); the bridge now renders
  such a symbol, and any symbol whose bare name would not decode back to
  itself (a context off the session's `$ContextPath`, two symbols with one
  short name), under an ASCII alias and maps every response back by name, and
  the three order-search request builders strip context prefixes as the
  integrator op always did. Names refused for other reasons (a function head,
  an engine atom token) are still refused.
- **`STBenchmark` counted an unintegrated result as a pass.** A returned
  expression carrying `STwrapError`, `$Failed`, `$Aborted`, `$TimedOut`, an
  indeterminate or infinite value is now a fail (tag `STBenchmark::badresult`
  in the case's message list; for the numerical categories only the value and
  error slots are inspected), a symbol leaked from a `Private`` context demotes
  the case to a warning (`STBenchmark::privleak`), and the benchmark reads its
  case list and runs each case with the tracked-root map `HyperIntica`explicit`
  localized, so the EEC case's root indices and hash do not depend on what ran
  before and a benchmark run never clears roots a user built.
- **Multi-mass graphs with indexed masses (`m[1]`, `m[2]`) failed under the
  HyperFLINT order search with `STwrapError["... not yet integrated!"]`.**
  The bridge extracted every JSON string array of a request with a regex
  that stopped at the first `]` inside an element, so any polynomial
  containing an indexed symbol truncated the array: the order search and
  `verify_order` ran on a mutilated polynomial set and certified orders that
  the integrator, which parses the true integrand, refused at the
  pending-letter guard; the same defect silently skipped integration
  variables and range endpoints with bracketed names in the `hyperflint` op.
  The bridge now parses requests structurally (`json_min.hpp`), every
  group-parsing op reports per-group polynomial counts (`nPolys`, schema 3)
  that the Mathematica callers check, every integration variable is
  registered in the integrator's context, the Mathematica side refuses a
  result in which one survives (outside the contour symbol `delta`), and
  names the integrator cannot carry are refused up front.
  `STBuildFactorTable` also accepts indexed coefficient names now (its
  clean-scope `Block` listed `mm[1]`, a `Block::lvsym` error).  Present since
  the LibraryLink transport of v1.2.x (`4fbe79c17`); the paper's box
  (unindexed `mm`) was never affected.
- **Automatic-gauge runs recover from a face that has no order on the
  all-orders ("Fast") letter set.**  The one-mass box with equal internal
  and external masses of the paper (Sec. 4.1.1,
  `STIntegrate[diag, "FindRoots" -> True]`) aborted since v1.2.x with
  `STEvaluateEulerIntegral::carrydemote` followed by `STIntegrate::noorder`.
  The letter set read off before the eps-expansion contains `U` (which
  enters only at O(eps) through `U^(2 eps)`), whose resultant with `F`
  admits no order with kinematic-only algebraic letters; the eps-truncated
  ("Standard") set is reducible.  The gauge scan flips to "Standard" only
  when every gauge scores `Infinity`, and the HyperFLINT search scores a
  carry-leg-only order with a finite (penalized) score, so the flip never
  happened; the integration pass then demoted that order and its `Abort[]`
  unwound past the `"Fast" -> "Standard"` and FindRoots escalations.  The
  post-scan per-face search of the automatic-gauge routes of
  `STEvaluateGraph` and `STEvaluateEulerIntegral` is now wrapped in the
  same `CheckAbort` trap that the pinned-gauge and no-scan routes already
  use: on a caught NOLR abort (never on a budget abort) the directories are
  rebuilt under `"Standard"`, FindRoots is escalated to `True` on the graph
  route when the user allows algebraic letters, and the per-face search runs
  once more; a genuine NOLR at that combination re-aborts as before.  The
  box now returns the closed form of the paper (also with the default
  `FindRoots -> Automatic`); the `Short` and `Long` benchmark suites and the
  `uq5` carry fixture give the same outcomes as before.  A line
  `[NOLR fallback] A face of gauge ... retrying with MethodPolysAndPairs -> "Standard"`
  reports the recovery.  The verdict messages of the first search
  (`carrydemote`, `noorder`, ...) are held until the outcome is known: a
  recovered run prints none of them, a run that still fails prints the
  verdict of its last attempt (the eps-truncated letter set).  The same holds
  for the pinned-gauge and no-scan routes, whose existing traps now also
  leave budget aborts, Strict-verify aborts and user interrupts untouched;
  with `"Integrator" -> "HyperInt"` the retry changes the extraction only
  (no FindRoots escalation, whose algebraic letters Maple cannot consume).
- **`"Integrator" -> "HyperIntica"` returns expressions again.**  Since
  2026-06-16 (`f2bf39e06`) the engine's `HyperInt` no longer evaluates the
  boundary periods by default (`"EvaluatePeriodsQ" -> False`), so every
  per-counter-term result on the HyperIntica route was the engine's raw
  wordlist (`{}` for zero, `{{coef, words}, ...}` otherwise); the assembly
  in `STReadResults` then failed with `Total::tllen` and returned an
  unevaluated `Total[...]`.  The two HyperIntica call sites of the
  integration launchers now pass `"EvaluatePeriodsQ" -> True` explicitly,
  which restores the per-face contract (an expression with `ZeroInfPeriod`
  heads, converted by the aggregator) on the default `"All"` strategy.  The
  `"BruteForce"` strategy with live subkernels has a separate, pre-existing
  defect (its integrator is a `Module` local that is never distributed to
  the subkernels), tracked separately.  The standalone `HyperIntica[...]`
  wrapper keeps its `"EvaluatePeriodsQ" -> False` default.  Any result
  obtained on the HyperIntica route between 2026-06-16 and this fix is
  suspect: depending on the face shapes the assembly failed loudly
  (`Total::tllen`) or collapsed silently to an empty list.

## [1.2.15] - 2026-09-15

Issue #52 round 6 (a 7-variable integrand whose linear-reducibility search
timed out on every gauge although the user had a working order).

### Added
- HyperFLINT `find_lr_orders` / `verify_order` gain a predicted-cost fuse
  (`HF_LR_MAX_STEP_COST`, on whenever the search runs under a time budget
  and always for a verification): a discriminant or resultant whose
  expanded Sylvester determinant would exceed the cap (a true upper bound
  on the result's term count, not a wall-clock guarantee) is refused before
  it starts.  The search skips
  that one reduction path and reports the result as incomplete
  (`search_complete: false`, `search_skipped_paths`); a found order stays
  sound.  A verification that depends on a skipped path reports
  `verify_inconclusive` instead of "not reducible".  The default cap (1e10,
  a fitted constant; the cap is forwarded to the CLI transport too) was
  calibrated on the reported integrand: the exhaustive search of its
  six-variable face (a 219-term polynomial) now returns the user's order in
  8 s and that of its five-variable pole face in a fraction of a second,
  and the verification of the pinned order returns "reducible" in under a
  second, where all three previously ran for 25 to 30 minutes without a
  verdict; the 52 searches of the benchmark suite are unchanged.
  Regressions `hf-issue52-lr-fuse-{verify,search,small,off}`.
- `STIntegrate::noorderincomplete`, `STEvaluateEulerIntegral::nolrincomplete`,
  `STEvaluateGraph::nolrincomplete`, `STIntegrate::incompletesearches`: an
  order search that ended without an order but was INCOMPLETE (a finite
  `"ScorePruneFactor"` discarded candidates, or the fuse skipped reduction
  paths) is now reported as such through the gauge scan and the final
  verdict, never as a non-reducibility verdict; the messages carry the
  skipped-path and pruned-call counts and name the remedy for each.
- `orderProvenance.m` records the fuse cap in force and the skipped-path
  count of the search that produced the order.
- `STIntegrate::intorderverifyinconclusive`: `"IntegrationOrderVerify"`
  handles the new inconclusive verdict (the pin is kept on trust;
  `"Strict"` still refuses to proceed).
- `ST_LR_DUMP_DIR` (developer knob): dumps every order-search request of a
  kernel session as JSON for replay through `hyperflint eval-json`.

### Changed
- `"TimeConstraint"` of `STFindLROrdersHF` / `STFindLROrdersScanHF` defaults
  to `Automatic`: no ceiling on the in-process transport (a `TimeConstrained`
  wrapper cannot interrupt a LibraryLink call, so the old 1800 s default
  could only discard a search that had already returned, which is what the
  user's `STFindLROrdersHF::timedout` after 1800 s was), and
  `Max[1800, 4 x engine budget + 300]` seconds on the CLI transport, where
  the child is killed.  The message names the option and the budget it
  follows.
- A face whose counter-term integrands are identically zero at every eps
  order is no longer searched for an integration order (it needs none); on
  the reported integrand this removed a six-variable search over a 219-term
  polynomial that ran for the whole scan budget at Order 0.
- `STFindLROrdersHF::prunednolr` prints the prune factor of the call, not
  the global default, and the number of fuse-skipped paths.
- The per-face pass now says when a skipped face carries a pinned order
  ("pinned order ... already recorded"), since the gauge scan applies pins
  inside its quiet section; the `IntegrationOrder` usage text describes
  where the recorded order lives (`bestOrder.m`, `orderProvenance.m`).
- `orderProvenance.m` records the effective per-call `"TimeBudget"`.

### Removed
- The unused `UnivarRat` helper type (a never-completed partial-fraction
  route) and its unit test, which had failed since June without affecting
  any result.

## [1.2.14] - 2026-09-03

Issue #52 rounds 4-5 (kernel deaths that looked like out-of-memory; the
final-period alphabet; contour bookkeeping).

### Added
- HyperFLINT no longer aborts when the final boundary-period evaluation
  meets a letter outside {-1, 0, 1}: the (regularized) 0->1 period is
  returned as an opaque atom with its word listed under
  `zero_one_periods`, and SubTropica decodes it into the exact
  `Hlog[1, word]` (Goncharov polylogarithm G(word; 1)), numerically
  evaluable.  Two engine regressions (`hf-issue52-zero-one-periods-*`)
  and one Mathematica-side regression (`st-issue52-zero-one-decode`).
- `STIntegrate::contourdeltavanishes`: when the assembled result does
  not depend on its contour symbols `delta[...]` at all (every
  eps-coefficient takes the same value at every sign assignment of the
  symbols as at zero, up to at most three symbols), the symbols are
  dropped with that certificate instead of being reported as
  unresolved.  The certificate covers cross terms between symbols; a
  result with more than three symbols is never dropped this way.
- `"MemoryBudget"` option (round 4) plus `HF_MEM_BUDGET_MB`: a peak-RSS
  fuse for the integration engine with a structured verdict; heap
  exhaustion is now a loud exit instead of a silent segmentation fault;
  engine exit codes are decoded in the error messages.
- `find_lr_orders` responses carry `search_complete`; a NOLR verdict from
  a search that `"ScorePruneFactor"` actually pruned is reported as an
  incomplete search (`STFindLROrdersHF::prunednolr`), never as a
  non-reducibility proof.
- The gauge scan's per-gauge `"TimeUpperBound"` now also caps the
  engine's order-search deadline for the scan legs (the in-process
  transport cannot be interrupted by `TimeConstrained`, so a leg could
  previously run to the full `"TimeBudget"`); the full budget is restored
  for the final per-face searches.  A scan leg whose search trips the
  cap is reported through the budget-trip ledger (`::budgettrips`) and
  the gauge scores as unavailable for this scan, so a small
  `"TimeUpperBound"` can now exclude a gauge that a longer search would
  accept; raise it, or pin the gauge with `"IncludeGauges"`.  The same
  holds, as before, for a finite `"ScorePruneFactor"`: a gauge whose
  pruned search finds no order is excluded from that scan (the scan
  quiets `STFindLROrdersHF::prunednolr`); an exhaustive search needs
  `"ScorePruneFactor" -> Infinity`.
- Alternating and depth-two-or-higher multiple zeta values from the
  engine (tokens such as `mzv_1_m3`, `mzv_3_5`) are decoded into exact
  `Hlog[1, word]` constants; `mzv_3_5` used to become `Zeta[3, 5]`, the
  Hurwitz zeta, a silent 35 % error in any weight-8 result.

### Fixed
- Exceptions raised inside HyperFLINT's OpenMP regions are captured and
  rethrown by the host thread after the barrier (both integration
  regions, all callbacks), so an engine error is reported as a
  structured failure instead of terminating the process: exit 134 on
  the subprocess transport, or a dead Wolfram kernel on the in-process
  transport (the "out of memory" symptom of issue #52 round 5).
- Negative-index multiple-zeta-value tokens from the engine (e.g.
  `mzv_1_m3`) no longer become `Zeta[1, -3]`, which Mathematica
  evaluates to ComplexInfinity (see the `Hlog[1, word]` decode above).
- Unknown engine atom tokens are rejected by the response decoder
  (`STHyperFlint::unknowntoken`) instead of being parsed into a wrong
  expression.

### Known limitations
- The order-pin route `IntegrationOrder -> {{_, 1} -> ...}` on faces
  whose evaluation passes through the engine's positive-letter contour
  deformation can produce a wrong finite part with a surviving
  `delta[...]` symbol; such a symbol means the coefficient is not
  reliable.  The deformation-side determination is being reworked.
- The armed divergence scan (`check_divergences`) can report a spurious
  `Log^3 / x^0` divergence on a finite face when the integration order
  is pinned; the default (unarmed) scan is unaffected.

## [1.2.13] - 2026-08-13

Issue #52 round 3 (budget-abort honesty + gauge questions).

### Added
- Per-call `"TimeBudget"` option (seconds; `0`/`Infinity` disables) on
  `STIntegrate`/`STIntegrateHF` and the order-search functions: an
  LR-search deadline that reaches the in-process engine, the CLI, and
  launched subkernels.
- Budget aborts carry dedicated verdicts at every level
  (`::noorderbudget` per face, `::nolrbudget` for a whole scan,
  `::budgettrips` post-scan summary gathered from subkernels) — an
  abort is never reported as a NOLR.
- `orderProvenance.m` sibling next to every `bestOrder.m` (versions,
  backend, prune, budget state, pinned-vs-searched, letter-set hash).
- `STExpandIntegral::projinput` warning on exactly projective input
  (no `[0, Infinity)^n` integral exists for any eps; gauge-fix first).
- HyperFLINT: structured `budget_exceeded` responses from
  `factor_table`/`find_lr_orders_scan`; the operand fuse also guards
  those op bodies.

### Fixed
- Fail-closed face scan: a budget/transport abort could silently leave
  the previous face's order in `bestOrder.m` and later passes reused
  it; an aborted face now never writes an order.
- Budget aborts no longer trigger the internal retry ladders (which
  re-ran the tripped search and destroyed its artifacts).
- Configuration-aware `::budgetexceeded` advice; corrected
  `IntegrationOrder` verification cost model in the documentation.

## [1.2.12] - 2026-08-10

### Added

- **`STVersionInfo[]`**, a one-call version and transport diagnostic: the
  running `$SubTropicaVersion`, the `PacletInfo.wl` manifest version, the
  loaded HyperFLINT LibraryLink `hf_version` and whether it matched, the
  CLI binary's self-reported version, the resolved paths, and the active
  transport.

### Changed

- **With a finite `"ScorePruneFactor"`, the rationalization (carry)
  escalation of the HyperFLINT order search is opt-in.**  The carry
  leg's search is exhaustive by construction and cannot honor a prune,
  so under a finite prune it was the one stage that could still run
  unbounded past any time budget.  The strict pruned verdict now stands
  unless `"Rationalize"` (or the deprecated `"Carry"`) is set
  explicitly.  When no order is found and the carry rung was skipped,
  the failure says so: `STEvaluateGraph::nolrcarryskip` /
  `STEvaluateEulerIntegral::nolrcarryskip` state that the skip is not a
  proof of non-reducibility and how to force the exhaustive search.
- **HyperFLINT LibraryLink resolution takes the first version-matching
  library, not the first existing one**, so a stale local
  `build-release` build no longer shadows a correct dist or add-on
  paclet library; when no candidate matches, the loader reports every
  rejected library with its version and the fix instead of failing
  silently.
- **In-tree HyperFLINT builds stamp themselves with the sibling
  `SubTropica.wl` version automatically** (the CMake `HF_VERSION`
  default was a hardcoded "1.2.0", so a plain
  `cmake -S . -B build-release` produced a library the runtime version
  gate silently rejected).  Configure now warns when a cached or
  explicit stamp differs from the sibling version, and the HyperFLINT
  README documents `-DHF_VERSION` and `WOLFRAM_LIBRARY_INCLUDE_DIR`.
- The welcome-banner benchmark reminder now says "SubTropica vX has not
  been benchmarked on this machine"; the old "New version (vX)" wording
  read as an update notice.
- `STHyperFlint` now says, via `STHyperFlint::lropt`, that the LR-search
  options (`"ScorePruneFactor"`, `"LROrderBackend"`, and
  `"EulerFilter" -> True`) have no effect on the single-integrand leaf,
  which integrates in the given variable order and runs no search.

### Fixed

- **A `SolverBound` trip now surfaces as its own verdict**
  (`STEvaluateGraph::nolrtrip` / `STEvaluateEulerIntegral::nolrtrip`):
  the search was aborted by the finite bound, which is not a proof that
  no linearly reducible order exists.  Previously the abort was
  reported as a plain "No linearly reducible integration orders found",
  and the once-per-kernel `STFubiniLR::boundtrip` warning never reached
  the user in either serial or parallel runs.  Trip flags are gathered
  from all subkernels and reset per run.
- `ConfigureSubTropica[HyperFlintPath -> ...]` re-resolves the
  LibraryLink library path while no library is loaded yet, so repointing
  a broken install takes effect immediately (a library already loaded in
  the session stays loaded).
- Configured tool paths beginning with `~` are expanded before use;
  previously they passed the existence checks but failed at process
  launch on the subprocess transports.
- `"ScorePruneFactor"` is validated: `Automatic`, `Infinity`, or a real
  number >= 1; the historic one-element-list shape is unwrapped with a
  message, and invalid values (which could silently disable pruning or,
  for a complex value, corrupt the result) are rejected loudly.
- Fibration-basis conversion: corrected the coefficient of all-equal-letter
  words in `HyperIntica.wl` (Mathieu Giroux).

## [1.2.11] - 2026-08-07

### Added

- **Six integral families from arXiv:2606.29612** (Chestnov, Crisanti,
  Giroux) in the bundled library, entered through the paper-intake
  workflow.  They illustrate the Euler-characteristic counting of that
  paper, including a four-loop form factor whose naive sector-by-sector
  sum undercounts the true Euler characteristic.  The library counts in
  `README.md` regenerate accordingly.

### Changed

- **`SolverBound` is now fail closed: an operand above the bound aborts
  the linearly-reducible order search instead of being skipped**
  ([#52]).  `STFubiniLR` forms discriminants and pairwise resultants of
  the singularity letters, and a finite `SolverBound` used to drop any
  operand with more terms than the bound.  The letters that operand
  would have contributed are then missing from the singularity set, the
  admissibility test `Exponent[letter, pivot] <= 1` passes strictly more
  often than it should, and the search can certify an order that is
  **not** linearly reducible.  On a 91-face production sample, 5 of the
  18 orders certified under `SolverBound -> 10` were not reducible.  A
  bound trip now raises `STFubiniLR::boundtrip` and abandons the search,
  so it can no longer be mistaken for a proof that no reducible order
  exists.  The C++ `find_lr_orders` already made this choice, throwing
  `LrBudgetExceeded` rather than returning a NOLR verdict.  To bound a
  runaway search without touching the verdict, use
  `"ScorePruneFactor" -> N`, which prunes candidate orders rather than
  singularities, or `"EulerFilter" -> True`, or `HF_LR_TIME_BUDGET_S`.
  Inert at the default bound `10^9`, where no operand can exceed the
  bound: verified byte-identical on 91 production faces.

### Fixed

- **`"ScorePruneFactor"` never reached the HyperFLINT order search on
  the raw-integrand routes** ([#52]).  On
  `STIntegrate[integrand, x1, ...]` and the Euler-tuple, propagator, and
  `STIntegrateHF` routes, `opts` binds to a single list of rules rather
  than to a sequence.  The bare `"ScorePruneFactor" /. {opts}` that
  resolved the block-scoped global therefore replaced once per inner
  rule list and produced `{1}` instead of `1`.  The request builder
  guards that field with `NumericQ`, which `{1}` fails, so the field was
  dropped and the order search ran exhaustively.  Setting
  `"ScorePruneFactor" -> 1` had no effect at all on precisely the routes
  where a user reaches for it.  Both wrapper sites now normalize with
  `Flatten[{opts}]`, as the sibling `"EulerFilter"` and `SolverBound`
  assignments already did.

- **HyperFLINT reported `<no reason>` when an integration step failed**
  ([#52]).  The `hyperflint` op's handler caught `IntegrationStepFailed`
  without binding the exception, so the response carried no `"reason"`
  field and the Mathematica side printed its `"<no reason>"`
  placeholder.  The discarded message names the actual cause, for
  instance a nonlinear factor in a denominator during partial
  fractioning, which for a non-reducible integration order is the whole
  diagnosis.  The handler now reports it, matching the sibling
  `HyperFLINTDivergentIntegral` catch.

[#52]: https://github.com/SubTropica/SubTropica/issues/52


## [1.2.10] - 2026-07-23

### Added

- **`"AllowSingularContinuation"` option** on `STIntegrate` /
  `STIntegrateHF` / `STEvaluateGraph` / `STEvaluateEulerIntegral`
  ([#50]).  Default `False`; set to `True` to retrieve the symbolic
  result, with any unevaluated boundary periods left in place, that the
  singular-continuation guard would otherwise replace with `$Failed`.

- **`"ContourDeltaResolution"` option** on `STIntegrate` /
  `STIntegrateHF` / `STEvaluateGraph` / `STEvaluateEulerIntegral`
  ([#50]).  Controls what happens when the contour symbol
  `delta[a] = sign(Im(a + i0)) = +-1` of an on-path singularity does
  not cancel in the assembled series (see Fixed below).  Default
  `Automatic` (equivalently `"Reality"`): probe the sign assignments
  numerically and apply the one that makes every `eps`-coefficient
  real, as a Euclidean-region answer must be, announcing the choice
  through the new `STIntegrate::contourdeltaresolved`.  Two conditions
  are verified before any substitution: flipping a sign must leave the
  REAL part of every coefficient unchanged (so the applied resolution
  provably cannot alter the physical answer, only remove an imaginary
  part), and every surviving symbol must carry a positive numeric
  letter, i.e. come from the derived on-path period dictionary rather
  than from a contour-bookkeeping fallback whose sign was never
  determined.  `None` always leaves `delta[a]` in the result with
  `STIntegrate::contourdelta`, so `STVerify`'s `delta[_]` resolver (or
  a hand substitution `delta[a] -> -1` for the standard `a - i0`
  reading) settles it instead; use it for physical-region kinematics,
  where a nonzero imaginary part is the physics.  Beyond the one scan
  of the final series that looks for the symbol, nothing runs unless a
  `delta` survives, and the stage never gates: when reality does not
  single out one side, `STIntegrate::contourdelta` now names the reason
  (resolution off, over the probe cap, an undeclared producer, a moving
  real part, an undecidable numeric probe, several real assignments, or
  a value that does not depend on the prescription at all).

- **`STIntegrate::nonunimod` informational message** ([#50]).  Fired by
  the tropical subtraction whenever a divergent ray pairs
  non-unimodularly with its integer W-vector (`W.rho = -m` with
  `m >= 2`, i.e. a divergent cone of lattice index `>= 2`).  These
  geometries are now handled exactly (see Fixed below); the message
  announces the mechanism and, being integrand-side, is independent of
  the requested expansion order.  Note it surfaces only on direct
  `STSubtractionFormula`/`STExpandIntegral` calls: the full
  `STIntegrate` pipeline expands on quieted parallel subkernels, so
  there the diagnostic ledger (below) rather than the printed message
  is the observable; post-fix correctness does not depend on either.  The encountered pairings are also
  recorded in the kernel-local diagnostic list
  `SubTropica`Private`$STNonUnimodularFindings` (never gates; populated
  in whichever kernel runs the subtraction, so full pipeline runs write
  it on their parallel subkernels while direct
  `STSubtractionFormula`/`STExpandIntegral` calls write it in the
  calling kernel).

### Changed

### Fixed

- **Wrong `eps` expansions on non-unimodular divergent cones: tropical
  subtraction now uses the exact `trop/m` normalization** ([#50]).
  `STSubtractionFormula` keeps its W-vectors integer (algebraic-letter
  hygiene), so on a divergent cone of lattice index `m >= 2` a W-vector
  pairs with its own ray as `W.rho = -m`.  The counterterm damping
  `(1-u)^(1-trop)` then integrates along the ray to
  `Gamma(1-trop/2)^2/Gamma(1-trop) x^((trop/2)W)/(-trop)` while the
  telescoping face term carries the full twist `x^(trop W)`: an
  eps-exact normalization defect that shifted finite orders (zeta(2)-
  and squared-log-level errors) with no marker, made results
  Cheng-Wu-gauge-dependent, and also silently corrupted absolutely
  convergent integrals of the same cone geometry.  The reported
  integrand returned `eps^-1 = 16.2930921781` instead of the true
  `20.5725087` (pySecDec/FIESTA/HyperInt).  The subtraction now uses
  the damping exponent `(1-u)^(1-trop/m)` and monomial twist
  `(trop/m).W` with `m = -W.rho` per divergent ray, which makes the
  telescope exact for every `m` (face integrands become genuinely
  scale-invariant along their rays); volumes, u-variables, letters, and
  all unimodular (`m = 1`) geometries are bit-identical to before.
  Verified: the reported integrand now gives `eps^-1 = 20.57250870`
  in both completing gauges (gauge invariance restored); the minimal
  reproducer family lands on its independently computed sector-wise
  truths to the pySecDec error level at all tested vertex coefficients;
  and a previously *silently* wrong absolutely convergent member is now
  exact to 17 digits at `eps^-1` including its finite order.

- **Deep orders blocked by `{+-a}` boundary periods: derived
  evaluation** ([#50]).  On the non-unimodular geometries above, the
  deeper expansion orders contain `(0, inf)` boundary periods
  `ZeroInfPeriod[word]` with equal-magnitude opposite-sign letters
  (`{+-9/7}` at `eps^0` for the reported integrand), which have a
  spurious pole on the integration path.  The six word shapes
  `{a,-a}`, `{-a,a}`, `{a,0,-a}`, `{-a,0,a}`, `{0,a,-a}`, `{0,-a,a}`
  (`a > 0` exact-numeric) now evaluate in closed form, as a
  principal-value real part plus the `I Pi` bookkeeping carried by the
  package's own contour symbol `delta[a] = sign(Im(a + i0)) = +-1` (the
  convention `FindRoots` branch choices already use), e.g.
  `Z{a,-a} = 3 zeta(2)/2 + log(a)^2/2 + delta[a] I Pi log 2`, so both
  admissible prescriptions live in one expression and
  `delta[a] -> -1` is the standard `a - i0` reading.  Derivation, two
  independent verifications, machinery anchoring, per-face quadrature
  gate, and the acceptance battery:
  `notes/issue50/derivation/eps0/eps0_derivation.md`.  At assembly the
  `delta` factors normally cancel, which certifies that the expansion
  does not depend on the prescription; when one survives, the default
  `"ContourDeltaResolution" -> Automatic` fixes it by reality (above).
  The reported integrand therefore runs OUT OF THE BOX: the default
  call returns the full series through `eps^0`, real-valued, with
  `eps^-1 = 20.57250870` and `eps^0 = -262.11319669` (pySecDec
  `-262.1131967 +- 3.6e-8`), gauge-invariant at both orders.
  Dictionary-evaluated words are recorded in the informational list
  `HyperIntica`$ZeroInfDeformedEvaluations`.

- **Loud failure on unevaluable boundary periods (guard retained)**
  ([#50]).  Boundary periods outside the derived dictionary --
  `{+-a}` words of higher depth or letter multiplicity (e.g.
  `{a,-a,a}`, `{a,0,0,-a}`), symbolic letters, or any other refusal
  (`ZeroInfPeriodAsMpl::singularity`) -- still mean the containing
  orders are incomplete.  `STIntegrate` detects every refused period
  in the assembled results (including at orders above the requested
  truncation) and fails loudly with `STIntegrate::singcontour`,
  returning `$Failed` instead of an incomplete expansion; the
  symbolic result remains retrievable under
  `"AllowSingularContinuation" -> True`.  The refused-word set is
  otherwise kept at the established `ZeroInfPeriodAsMpl` branch
  refusals: broader positive-letter refusals regressed the
  verified-correct issue-49 control, whose evaluation silently and
  consistently converts such words (recorded in the diagnostic list
  `HyperIntica`$ZeroInfSilentPositiveConversions`, no behavior
  change).  Numerical backends (`STVerify`, pySecDec, FIESTA) remain
  reliable for any still-guarded integrand.

[#50]: https://github.com/SubTropica/SubTropica/issues/50


## [1.2.9] - 2026-07-13

Bug-fix release for issue [#49]: divergence-check policy on parallel
subkernels, and cleaner handling of integrands whose tropical subtraction
requires a Nilsson-Passare continuation.

### Fixed

- **Spurious `First::nofirst` from `STPreAnalysis` / `STExpandIntegral`**
  ([#49]).  `STProduceUs` evaluated `First[{}]` before its geometric-property
  guard whenever a divergent facet admits no u-variable (an expected outcome
  that the Nilsson-Passare continuation search probes for), leaking the
  message during normal operation.  The property is now decided first,
  `STPreAnalysis` names the facets where it fails, `STProduceAllUs` no longer
  compares against a literal `First[{}]` sentinel, and `STSubtractionFormula`
  tests the actual `"NotFound"` sentinel (the historical `"NotFound!"` guard
  could never fire) and now returns `$Failed` with the new
  `STSubtractionFormula::geomfail` message instead of flowing the missing
  u-variable into the W-vector reconstruction; `STExpandIntegral` aborts on
  that failure like its existing not-well-defined guard.

- **`"CheckDivergences" -> False` was ignored by per-face HyperFLINT calls on
  parallel subkernels** ([#49]).  `STHyperFlint` resolves `Automatic` through
  the managed-scope marker `$stCheckDivergencesManaged`, but only one of the
  three policy globals was propagated to subkernels, so a warm kernel pool
  treated every per-face call as standalone and armed the boundary-divergence
  scan hard, flooding `STHyperFlint::divergent` and failing faces regardless
  of the user's option (environment-dependent: a cold pool could pick the
  correct marker up through a `DistributeDefinitions` closure).  The full
  policy triple (check, abort, managed marker) now travels through
  `STSetupKernel` (cold and warm paths) and the per-job `HyperSnapshot`.

- **Graph pipeline: explicit `"CheckDivergences" -> True` now runs in
  record-and-continue mode** (matching the raw-integrand route):
  `STEvaluateGraph` / `STEvaluateGraphFromPropagators` set
  `$HyperInticaAbortOnDivergence = False` for the run, so detections are
  recorded and summarized instead of hard-aborting sector-decomposed faces
  that are individually divergent by construction.

- **Stale tropical data after a Nilsson-Passare continuation.**
  `STExpandIntegral` reused the original integrand's Newton-polytope fan for
  the subtraction when the continuation produced exactly one integrand; the
  tropical data is now recomputed for the continued integrand.

[#49]: https://github.com/SubTropica/SubTropica/issues/49


## [1.2.8] - 2026-06-25

Documentation release.  Every public function now carries an options table and a
worked example in the in-product documentation, the Documentation Center search
works again, and there is a new gauge-fixing strategy for projective periods.

### Added

- **`GaugeStrategy -> "Derive"`** for `STIntegrate`.  For an eps-free,
  homogeneous (projective) integrand over `[0, Infinity)^n`, derive the
  Cheng-Wu gauge and a linearly-reducible integration order from a single order
  search on the homogeneous letters (the last-ordered variable becomes the
  gauge, set to 1), instead of scanning every gauge.

### Changed

- **Documentation overhaul.**  Every public function that takes options now
  carries a full options table, and every reference page carries a worked
  example.  The reference pages and the guide are reachable and searchable from
  the Documentation Center.

### Fixed

- **In-product documentation search.**  The Documentation Center search no
  longer errors on the installed paclet; the released paclet now ships the
  TextSearch index that its pages resolve against, and the guide page carries
  the metadata required to be indexed.


## [1.2.7] - 2026-06-25

### Added

- **Experimental automatic rationalization.**  The `Rationalize` option of
  `STIntegrate` looks for a rationalizing change of variables for square-root
  letters (currently the genus-zero, conic case) through an Euler substitution,
  extending the hyperlogarithm integrators to some integrals whose natural
  alphabet is algebraic.  `Rationalize` (`Automatic` / `True` / `False`) is the
  user-facing umbrella for the per-face root-handling escalation (strict, then
  `FindRoots` algebraic letters, then the Euler-rationalization rung) and
  supersedes the deprecated `Carry` option.
- **n-gon kinematic family collection.**  Explicit closed-form results for the
  one-loop n-gon integrals are added as native library results: the massless
  pentagon, hexagon (in harmonic polylogarithms), and heptagon (Murakami
  spherical-tetrahedron volume), the all-mass box (Murakami-Yano hyperbolic
  tetrahedron) and all-mass pentagon, and explicit multiple-polylogarithm forms
  for the Basso-Dixon, ladder, and fishnet families.  Generic-mass member
  configurations are registered for n = 2 through 8.
- **Per-result "Download .nb"** button, and Export / Notebook buttons on diagram
  entries, in the web interface.
- Bare Euler-integrand input to `STIntegrate` now defaults to the HyperFLINT
  backend.

### Changed

- **Computed-results library expansion (209 to 417).**  Most of the growth is the
  arXiv:1705.06483 phi^4 period import (two- through six-loop periods, with the
  external scale restored), together with the n-gon volumes and the exact
  ladder / box / triangle / fishnet closed forms above.  The bundled library now
  holds 503 topologies and 1,105 mass configurations.
- **Library reference audit.**  The n = 2, 3, and 4 external-leg entries were
  fact-checked against their cited references; off-shell references that had been
  attached to scaleless or wrong-mass entries were re-homed to the correct
  sibling configurations.

### Fixed

- n = 4 mis-encodings re-canonicalized into the correct off-shell
  configurations; one spurious n = 4 entry not present in its cited reference was
  removed.
- Closed-form display: `p_i^2` rendered as `M_i^2` in 19 ladder / box / triangle
  results, the pentagon `H(0; .)` reduced to `log`, ladder / fishnet cross-ratios
  grounded in Mandelstam `s_{ij}`, and `g_k` defined explicitly in the all-mass
  box result.
- Web UI: result-star precedence, collection reference cards, the
  install-packages banner copy, and the paper-thumbnail placeholder.


## [1.2.6] - 2026-06-19

### Added

- `STHyperFlint` integrator-level `"Carry"` option (`carry_discharge`): the carry
  DFS discharges carried degree-2 `Wm` / `Wp` letters at their integration step
  (requires `FindRoots -> True`).
- `ScorePruneFactor`, a score-driven branch-and-bound prune for `find_lr_orders`
  (HyperFLINT linear-reducibility order search).
- Library browser "Sort by" control (loops, propagators, mass scales, references).
- Three-loop sub-sector topologies from arXiv:2111.13595 (Issue #46): 29 new
  topologies plus single-scale bare-scalar results, with an import-attribution
  panel in the web interface.

### Changed

- Renamed the partial-fraction-decomposition function `PartialFractions` to
  `STPartialFractions` (its `Options` and usage text follow). Wolfram Language
  15.0 introduced a built-in, Protected `System`PartialFractions`, which
  shadowed the package symbol and silently rejected SubTropica's own definition
  at load (`Set::write` / `SetDelayed::write`). `STPartialFractions` follows the
  public `ST*` naming convention. Calls to `PartialFractions[f, var]` should
  become `STPartialFractions[f, var]`.

- Web UI About window now reports **computed results**, **singularity analyses**,
  and **proposed alphabets** as separate counts (matching the README library
  table), instead of a single lumped "results" figure.

### Fixed

- Wolfram Language 15.0 compatibility. SubTropica now loads and integrates
  cleanly under v15. The only incompatibility was the `PartialFractions` symbol
  collision noted above; the HyperFLINT LibraryLink dylib loads unchanged, and
  the package uses no functions whose signature or behavior changed in 15.0.

- `verify_order_is_lr` no longer reports a multi-group false negative: the
  HyperFLINT linear-reducibility verification now reads the intersection-refined
  set table, matching the order search by construction.
- Web UI: result-provenance stars are restored under the split-result schema,
  and library search now matches aliases and author names.
- Submission worker: the CORS header is set on all responses, so POST replies
  are readable (fixes the spurious "Network error" reported on submission).
- Library data: several one-loop entries re-expressed to the physical `s + i0`
  channel.


## [1.2.5] — 2026-06-16

### Added

- **`STNewton` and `STForgetCoefficients`.**  `STNewton[polynomial, xvars]`
  returns the Newton-polytope data of a polynomial (vertices, rays, facets,
  equations); `STForgetCoefficients[polynomial, xvars]` reduces a polynomial
  to its monomial support (coefficients set to one).
- **`STHyperFlint` factored output (`SimplifyOutput -> False`).**  Returns
  the unexpanded, factored result instead of the fully reduced rational
  form.  For single-variable, single-linear-pole integrands this is the
  closed residue form with spectator polynomials kept factored, produced
  in a fraction of the time of the reduced result and numerically
  agreeing with it.
- **Library: singularity analyses and proposed alphabets.**  The library
  now ships 415 Landau-singularity analyses and 404 proposed alphabets
  alongside the computed integral results, browsable on the website.
- **Website: diagram deep-linking.**  A `?q=<Nickel index>` URL opens the
  browser directly to the corresponding diagram.
- **Website: planar diagrams drawn planar.**  Provably planar graphs are
  laid out without edge crossings (precomputed Tutte embeddings and
  planar external-leg order), in both the library view and the editor
  canvas.
- **Website: provenance and alphabet display.**  Per-record provenance
  indicators, highlighting of verified alphabet letters, an Euler-drop
  tooltip on each rational letter, and display of the change of variables
  used for a result.

### Changed

- **Diagram names and planarity flags corrected.**  CanonicalNames that
  contradicted computed planarity were fixed, mass-scale descriptors were
  normalized, and a few misattached results were re-homed.

### Fixed

- **Linearly reducible order search no longer reports false positives.**
  `STIntegrate`, `STHyperFlint`, and `STFindLROrdersHF` could previously
  accept an integration order that is not actually linearly reducible and
  then fail at integration time with a nonlinear-denominator error.  The
  order search now agrees with HyperInt's polynomial reduction, so
  automatically found orders integrate reliably.


## [1.2.4] — 2026-06-13

HyperFORM integrator backend; Espresso retired (Lungo is now the sole
Fubini method); larger result submissions and faster website library
browsing; factor-prediction lookups for the Fubini reduction.

### Added

- **HyperFORM integrator backend.**  `"Integrator" -> "HyperFORM"` and
  the standalone `STHyperForm[integrand, vars]` evaluate Euler
  integrals with Adam Kardos' HyperFORM package (hyperlogarithms in
  FORM, github.com/adamkardos/HyperFORM).  FORM (>= 5.0) and HyperFORM
  are new optional dependencies: configure with
  `ConfigureSubTropica[FormPath -> ..., HyperFormPath -> ...]` (both
  auto-discovered), check via the `HyperFORM` badge in the welcome
  banner or `STCheckDependencies[]`.  It handles individually
  convergent rational faces with multiple-zeta-value boundary
  constants; faces outside that scope fail loudly rather than
  returning a partial result.
- **`STBuildFactorTable` and `STFactorPredictor`.**  Tabulate and look
  up the polynomial factorizations that arise along a known
  linearly reducible order, so the Fubini reduction can reuse
  factor information instead of recomputing it at each variable.
- **New `STIntegrate` option `"Carry" -> False`.**  Exposes the
  carry-discharge keep rule of the linearly reducible order search as
  a user-visible toggle (default off).

- **`HF_LAZY_SUM` lazy-sum lever, exposed through `STHyperFlint`** (dev
  1.2.3.5).  Setting the `HF_LAZY_SUM` environment variable to `"1"`
  (e.g. `SetEnvironment["HF_LAZY_SUM" -> "1"]`) makes HyperFLINT
  integrate the top-level addends of a sum SEPARATELY and add the
  result tables, instead of fusing them at parse time.  On R-class
  counterterm faces (sums of denominator-disjoint addends, where fusion
  cross-multiplies the denominators into a multi-million-term
  numerator) this is ~10^2 on a Log^2 face and up to ~10^3-10^5 on the
  heavier Log^5 faces, with a byte-identical-value result.  The flag is
  read by the engine per call, so it works on both the in-process
  LibraryLink dylib and the CLI subprocess; the dylib must be built
  with the lazy-sum source.  Default off.  MWE:
  `notes/hf_tree_merge/lazy_sum_MWE.wl`.

- **`$STHyperFlintAllowCLI` transport master-switch** (dev 1.2.3.5).  A
  global flag (default `False`) that restricts ST -> HF communication
  (`STHyperFlint`, `STFindLROrdersHF`, `STBuildFactorTable`,
  `STFindLROrdersScanHF`) to the in-process LibraryLink dylib.  Set
  `True` to re-enable the CLI subprocess transport for development.

### Changed

- **Espresso retired.**  `MethodLR -> "Espresso"` is no longer a valid
  setting; the accepted values are now `{"Lungo", "Doppio"}`, and
  Lungo is the sole Fubini method (it carries the `FindRoots` and
  `Carry` modifiers).  Selecting the removed method aborts with
  `STIntegrate::badmlr`.
- **Larger result submissions and faster library browsing.**  Result
  submissions now accept payloads up to 16 MB (previously 1 MB), so
  high-weight results with large symbols can be contributed.  The
  online library loads each result's heavy data (series, symbol,
  alphabet) on demand when you open it, so browsing the catalogue is
  faster.  Stored results are unchanged for kernel users:
  `STVerify`, library lookups, and notebook export all work as
  before.  Note: builds older than 1.2.4 cannot `STVerify` against
  the updated online library; upgrade to this release.
- **ST -> HF transport defaults to LibraryLink only** (dev 1.2.3.5).
  With the new `$STHyperFlintAllowCLI = False` default, `STHyperFlint`
  and the HF order-finding / factor-table ops no longer fall back to
  the (slower, easily-confused) CLI subprocess when the in-process
  LibraryLink dylib is unavailable on the main kernel; they now fail
  loudly with `::clidisabled` instead.  The Parallelize subkernel CLI
  exception (the RSS lever, `OMP_NUM_THREADS=1` per subprocess) is
  preserved regardless of the flag, and `HF_FORCE_CLI` is honoured only
  when `$STHyperFlintAllowCLI = True`.  CONSEQUENCE: because the dylib
  version gate is strict-equality (`hf_version` must equal
  `$SubTropicaVersion`), a fresh checkout whose LibraryLink dylib is
  stale or version-mismatched now hard-errors by default until a
  version-matched dylib is built (`cd HyperFLINT && cmake -S . -B
  build-omp -DHF_VERSION=<version> && cmake --build build-omp --target
  hyperflint_librarylink`), OR `$STHyperFlintAllowCLI = True` is set.
  Dev/benchmark scripts that pinned the CLI transport
  (`$STHyperFlintUseLibraryLink = False`) were updated to also set
  `$STHyperFlintAllowCLI = True`.

- **Library results split** (dev 1.2.3.5).  Heavy result payloads
  (`resultCompressed`, `resultTeX`, `symbolTeX`, `normalizedSymbolTeX`,
  `wDefinitions`, `algebraicLetters`, `resultInputForm`) moved out of
  `entry.json` into an id-addressed sibling `results.json` per config
  directory; stubs keep every light field plus `resultDataId` (16-hex,
  `.n` collision suffix) and an inline `resultTeXPreview`.  All 179
  result-bearing entries (191 heavy records) migrated;  `ui/library.json`
  shrank 18.9 % (7.20 MB -> 5.84 MB).  The website lazy-loads sibling
  data on demand (`ensureResultData`, kernel-server `/api/results`
  route, preview rendering until the fetch lands); the submission
  workflow and the kernel write paths (`STSaveResult`, result deletion)
  write the split format; alignment validator + de-migration guard
  enforced in CI (`scripts/library_audit/validate_results_split.py
  --armed`).  The heavy-field list is pinned in three languages
  (`scripts/_results_split_common.py`, `SubTropica.wl`, `ui/app.js`);
  schema documented in `docs/naming-conventions.md` §9.1 and
  `notes/conventions.md` §10.
  **Compatibility**: paclets older than this build cannot `STVerify`
  against the post-migration public library (remote entries are now
  light stubs and the old reader does not fetch the sibling); upgrade
  to a split-aware build.  **Deploy warning**: the Firebase deploy
  procedure MUST gain the `results/` flatten-copy step (Plan 3) before
  the next website deploy, or the deployed site loses access to heavy
  result data.

### Fixed

- **Carry-discharge default.**  A carry-discharge rule for the
  FindRoots linearly reducible order search shipped enabled by default
  in v1.2.3; it is now off by default, restoring the 1.2.2 linearly
  reducible order semantics.  Set `"Carry" -> True` to opt in.
- **Result rendering on the website.**  Fixed several library results
  that rendered as errors in the browser (oversized expansions and a
  notation-cleanup bug affecting square-root letters).


## [1.2.3] — 2026-06-10

AnTropica retirement; HyperFLINT multi-pole partial-fraction and
PERFPOW performance wave; the issue #41 shadowing fix; n-gon family
and a major library refresh; SubTropicaII preview.

### Added

- **`SubTropicaII.wl` (preview).**  A standalone companion package
  with an LR scan and an improved Maple interface.  Ships in the
  repository only; not loaded by the core paclet.
- **HyperFLINT performance wave.**  FactoredRat-Cauchy multi-pole
  partial fractions (`HF_FR_CAUCHY_PF`, default ON), a perfect-power
  fast path (`HF_LF_PERFPOW_FAST`) with detector sub-timers, a
  `UnivarRat` type for R(y)[x] polynomial arithmetic, and a strict
  Euler-drop filter with the `HF_LR_MAX_DEG` cap for the LR-order
  search.
- **n-gon kinematic family** in the library, plus the inlined
  box-ladder closed form (Davydychev $\Phi^{(L)}$) on the family
  card.  Library counts: 424 topologies, 1,015 mass configurations,
  1,816 literature records, 203 computed results.

### Changed

- **AnTropica retired** (dev 1.2.2.7).  The experimental BVSW
  rationalization engine and all its SubTropica wiring are gone:
  `MethodLR -> "AnTropica"`, `FindRoots -> "AnTropica"`,
  `STFubiniWithAnTropica`, `STFubiniAT2`, and the `$STAnTropica*`
  globals.  Superseded by the Doppio FindRoots tier and the HyperFLINT
  carry-discharge port.  The package lives on unmaintained in `attic/`;
  Doppio now uses an inlined `dpEulerConic` (parity-gated, t25).
  `MethodLR` values are validated at option ingest: anything outside
  `{"Lungo", "Espresso", "Doppio"}` aborts with `STIntegrate::badmlr`
  instead of silently falling through to Espresso.  (List as of
  dev 1.2.3.4: `{"Lungo", "Doppio"}` — Espresso has since been
  retired, see above.)

### Fixed

- **Front-end symbol shadowing after `Needs["SubTropica`"]`**
  ([#41](https://github.com/SubTropica/SubTropica/issues/41)).  Bare
  context-qualified tokens in the package source minted `Global`-context
  twins of the public symbols `eps`, `M`, `m`, `MM`, `mm`, `l`, `p`, `s`,
  `mzv` at load time (Wolfram Language creates a symbol the moment the
  reader encounters its token, even inside code that never runs), so
  notebooks highlighted those names as shadowed.  The symbols are now
  constructed from name strings at run time and a fresh load no longer
  creates any `Global` twin of an on-path public symbol, enforced by a
  new regression test (`scripts/test_no_global_twin_mint.wl`).  For the
  optional FIESTA / ginsh / IterInt backends the corresponding twins
  (`l`, `p`, `mzv`) still appear at first backend use; this is inherent
  to their `Global`-context interfaces.
- **Library `MassScales` audit**: 11 entries carried `MassScales: 0`
  despite massive kinematics; corrected from their mass configurations.
- **`STFindSingularities`** now passes the full filtered candidate set
  to `FindLetters` (previously truncated, losing odd-letter candidates).
- **Collections UI**: member cards open the specific diagram (mass
  configuration) rather than the bare topology; computed-result stars
  require an actual computed result (family-closed-form seeds were
  demoted from `Results[]`, hence 228 -> 203 computed results); period
  badge takes precedence over MPL; wide member thumbnails keep the
  graph aspect ratio; two-parameter families display both ranges.

---

## [1.2.2] — 2026-06-05

### Added

- **Experimental: Doppio linear-reducibility engine** (`MethodLR ->
  "Doppio"`, dev preview — undocumented, interface may change).  A
  per-face LR backend that builds the integration-order table from
  genuine Landau loci (Euler-discriminant eliminations) instead of the
  sequential discriminant/resultant chain, with every letter
  chi-certified.  A corresponding scan ships inside HyperFLINT
  (`HF_EULER_FILTER`, default OFF).  Both engines use msolve for their
  Groebner bases.

- **`STToIterInt` and the IterInt symbolic backend.**  Translates
  SubTropica hyperlogarithm results into IterInt's iterated-integral
  representation and wires IterInt in as a symbolic evaluator for
  `STVerify` (via `$STSymbolicEvaluator`).

- **`"CheckDivergences"` option on `STIntegrate`** (divergence policy,
  2026-06-03). One policy source for the boundary-divergence scan in
  all three integrator backends (HyperIntica, Maple HyperInt,
  HyperFLINT). `Automatic` (default) arms the scan for the
  raw-integrand forms in *record-and-continue* mode — faces of the
  subtraction pipeline are individually log-divergent by construction,
  so detections are recorded in `$HyperInticaDivergences` (per kernel)
  and summarized once via `STIntegrate::divergencesRecorded` instead of
  aborting — and disables it for the diagram forms (tropical geometry
  guarantees face-level finiteness). Explicit `True`/`False` overrides
  on any form. The Maple preamble now sets both
  `_hyper_check_divergences` and `_hyper_abort_on_divergence` from the
  policy; every HyperFLINT request carries an explicit
  `"check_divergences"` field (request-side field; no response-schema
  bump — absent fields keep engine defaults). Standalone `STHyperFlint`
  is slated to default the scan ON but this is deferred pending
  HF-DIVCHECK-PARITY (HF's zero test false-positives on multi-pole
  convergent integrands; repro matrix and fix sketch in
  `notes/hf_divcheck_parity.md`). HyperFLINT additionally gained
  spectator-variable projection in its divergence check
  (`hyperflint_sym` `spectator_var_indices`).
- **Namespace privatization — Stage A (branch `namespace-privatization`).**
  The `Begin["`Private`"]` that had been commented out since early development
  is reactivated.  A generated public-API declaration block near the top of
  `SubTropica.wl` creates every public symbol in the `SubTropica`` context
  before `Begin["`Private`"]` opens, so all subsequent `Module` / helper
  definitions attach to the correct private context.  Public symbol surface
  shrinks from 5135 to 956 (Stage-A figure; the v1.2.2 regeneration against
  the merged tree declares 430 public names = the Stage-A/B1 surface plus the
  ten v1.2.2 API additions).  User-symbol shadowing (`General::shdw` warnings
  for `s`, `m`, `eps`, `l`, `t`, and similar single-letter names;
  `Parallel`Developer`` collisions on subkernels) is eliminated except for the
  documented reserved formal set: kinematic / formal symbols `eps`,
  `m`/`M`/`mm`/`MM`, `s`/`t`/`p`/`q`/`P`/`w`/`z`, `s12`/`s15`/`s23`/`s34`/`s45`,
  `zeta`, `G`, `ln`, `l`, `hlpI`/`hlpF`/`zz`, and the `SOFIASymanzik` option
  keys.  These remain intentionally in the public context because they appear
  in user-written integrand expressions.

- **Load-time namespace guard (`General::stnsleak`).** A `With` block before
  `End[]` scans `Names["SubTropica`Private`ST*"]` and
  `Names["SubTropica`Private`st*"]` for symbols that have definitions but were
  never declared public.  If any are found a loud warning is issued at load
  time.  The two intentionally private option-coercion helpers
  (`stHasNormalizableOpts`, `stNormalizeOptKeys`) and any generated-local
  names (containing `$`) are exempt.  Regeneration tooling lives at
  `notes/namespace_refactor/public_api/`
  (`build_public_list.wls`, `emit_declarations.wls`, `reinsert.py`).

- **Namespace privatization — B4 (HyperIntica leaf de-export).** 14 internal
  leaf helpers de-exported from `HyperIntica`` (evidence-gated per symbol:
  no SubTropica call sites, no saved-data strings, no runtime state, no live
  external callers; ledger at `notes/namespace_refactor/hyperintica_b4/`).
  22 candidates kept (live qualified calls in `HyperFLINT/test/cross/run_mma.wls`);
  the `DistributeDefinitions["HyperIntica`"]` overlay is unaffected (no
  de-exported symbol carries OwnValues). New gate G15. NOTE for gate authors:
  `BeginPackage` resolves the `HyperIntica`` dependency through `$Path`, which
  can pick a SIBLING clone — always pre-`Get` the worktree `HyperIntica.wl` by
  absolute path before loading `SubTropica.wl` in tests.
- **Namespace privatization — Stage B1 (demanded-only rule for ST*/st*).**
  The public surface is further pruned from 956 to 687 symbols by applying
  a strict demand-union rule: a name is retained as public only if it appears
  in at least one of (i) actual usage across `.wl`/`.nb`/`.wls` files,
  (ii) bare-name references in scripts, docs, or `Documentation/` notebooks,
  (iii) `DistributeDefinitions` call sites, (iv) the opt-coercion allow list,
  (v) the `public-api-inventory.md` P0/P1/P2 buckets, (vi) reach-in call
  sites from `HyperIntica.wl` or external packages, or (vii) option-key
  strings resolved at run time.  Names satisfying none of these criteria are
  moved to `SubTropica`Private``.  The complete ledger of the newly
  privatized symbols (287 at B1 time; 286 after the v1.2.2 regeneration, in
  which the IterInt driver family and the Doppio bridge became demanded
  public API) lives at
  `notes/namespace_refactor/public_api/b1_privatized_st.txt`; the 19
  pre-`Begin` bootstrap escapees are recorded in `b1_ledger_escapees.txt`.  The `$*` globals
  (package-level associations prefixed with `$`) retain the Stage-A blanket
  declaration.  The namespace guard was fire-tested against the B1 ledger
  and correctly raises `General::stnsleak` for any name outside the
  demand-union set.  Performance A/B on dbox-1m, 3l3pt, and STBenchmark-Long
  is neutral, with byte-identical output and identical peak memory.

- **`HF_USE_BASIS_CTX=1` opt-in slim-ctx path for HyperFLINT**
  (basis-ctx campaign, 2026-05-28; full record at
  `notes/hf_mzv_weight_cap_2026-05-28/`). When the env flag is set,
  HyperFLINT eliminates the 700 MZV reduction-rule LHS variables
  from its runtime `PolyCtx`. The slim ctx contains only the
  10-element basis (Log2 + 9 irreducible MZVs) plus user variables
  (Feynman params, Mandelstams, masses).

  Per-term FLINT primitive cost scales linearly in `num_vars`, so
  the 47.7× ctx-width shrink (715 → 15 vars on Smirnov tst2) yields
  a measured **−14.48% wall on tst2 default build** (paired N=3,
  OMP=13 pinned, CV<3%; pre-committed gate ≥8% cleared by ~1.9×
  margin). Lower-loop fixtures benefit disproportionately:
  tst0 −44.44%, tst1 −49.52%.

  Mechanism: at `MzvExpansionTable::load_mzv_expansion()` time, every
  reduction-rule LHS is eagerly pre-expanded into a basis-only
  `fmpq_mpoly` Rat using **Rat-level substitution** (not textual; an
  adversarial chained-rule test fixture locks the correct
  `-(mzv_2*Log2^2 - mzv_2^2)^2` expansion against the textual-
  substitution operator-precedence trap). At MZV mint time in
  `to_mzv_one_word`, a three-arm lookup dispatches: (1) basis name →
  `Poly::gen`; (2) expansion-table hit → `cross_ctx_transfer_rat`
  from `basis_ctx` into the integrator ctx; (3) legacy fallback →
  `Rat::parse` for callers without an active expansion.
  `apply_mzv_reductions` becomes a no-op on slim ctx via an
  early-return guard; the legacy code path is retained verbatim for
  the algebraic-letters fixture class (`introduce_al=true`), which
  intentionally keeps the wide ctx.

  Output is **byte-identical** to the wide-ctx baseline on tst0/1/2
  (after stripping the `vars` field, which records the 47.7× ctx
  shrink). TSan shows zero new races; the slim path actually has ~9×
  fewer races than baseline because the narrower ctx shrinks the
  shared-data surface that hosts pre-existing FLINT-internal +
  static-local-cache races.

  Currently scoped to the `op=hyperflint` bridge handler
  (`handlers.cpp::hyperflint_sym`); other op handlers
  (`evaluate_periods`, `fibration_basis`, …) still build the wide
  ctx. Default OFF; users opting in via `HF_USE_BASIS_CTX=1` are
  protected by a hard-asserting bridge input scanner that rejects
  any reducible-LHS or out-of-table MZV token in the request body.

  **HEAVY-INTEGRAND CARVE-OUT (added post-iter-22, 2026-05-28)**: the
  slim ctx **regresses by +77% wall on tst3** (single-shot reproduced;
  default 561 s → slim 987 s; math output byte-identical). The
  campaign was gated only on tst2-scale fixtures (gate 8). On heavier
  integrands like tst3, the per-mint downstream-multiply inflation
  (each mint now substitutes a 5.5×-mean-term basis Rat into the outer
  expression, instead of a 1-term `Poly::gen` placeholder) propagates
  through `transform_shuffle` / `integration_step` and dominates the
  per-term ctx-width savings. The legacy wide-ctx path implicitly
  exploits placeholder-level cancellation that slim ctx loses (see
  round-3.5 physics reviewer
  `notes/hf_mzv_weight_cap_2026-05-28/reviews/round35_physics_a75f28674fb6ad7f9.md`
  for the structural argument). The string-roundtrip
  `cross_ctx_transfer_rat` (design.md §5.3 deferred-work item) may
  also contribute; pending F-D profiling falsifier to discriminate.

  **DO NOT enable `HF_USE_BASIS_CTX=1` for heavy integrands.** The
  campaign delivers wins on tst0/1/2-scale (low-loop, few mints,
  modest intermediate expressions) and loses badly above that scale.
  Until either the F-A per-term FLINT repack (design §5.3 deferred)
  or the F-8 lazy-expansion redesign lands, users should treat this
  as opt-in for light integrands only. The
  `apply_mzv_reductions` / `parse_rhs_cached` / tolerance machinery
  scheduled for v1.1.13 deletion (FOLLOW_UP.md F4) is DEFERRED
  INDEFINITELY for the same reason.

- **`HF_PERIOD_TUPLES=1` opt-in period-tuple representation for
  HyperFLINT** (phases 1-2).  Keeps transcendental periods as opaque
  tuples with lazy boundary reduction instead of expanding them into the
  kinematic polynomial context.  First-ever HyperFLINT computation of
  the Smirnov tst4 fixture (42m54s wall / 194GB peak on a 32-thread
  Linux node, vs ~16h reported for Maple HyperInt).  Default OFF; the
  n=4 falsifier shows wall/RSS regressions on tst2/tst3-scale fixtures,
  so the default flip is deferred.

- **`HF_FR_MAT_PEEL` factor-peel for FactoredRat (default ON).**  Cures
  the 1m-tbox face-family slowdowns (7x to >25x on the affected faces,
  including a rescue from a double-timeout); opt out with
  `HF_FR_MAT_PEEL=0`.  Forwarded through the CLI subprocess environment
  together with `HF_PERIOD_TUPLES`/`HF_PROGRESS` (the request
  environment is REPLACED, not inherited; the flags were previously
  silently stripped in CLI transport).

- **One-click dependency installer: `STInstallDependencies[]` + a banner
  button.**  Automatable tools (polymake, ginsh/GiNaC, msolve, FORM,
  Singular, GNU make, pySecDec, IterInt -- the latter compiles the bundled
  `scripts/iterint_mpfr_driver.cpp` against brew GSL/Boost/MPFR/MPC) carry
  literal install-command lists (`$STInstallCommands`, executed via
  `RunProcess` with no shell); `STInstallDependency["name"]` runs them
  after a consent dialog (notebooks) or an explicit `"Confirm" -> True`
  (headless; `Automatic` prints the commands without executing,
  `False` is a dry run), then re-probes and reports the new status.
  Manual-only tools (Maple, Fermat, FIESTA, AMFlow, Kira, ...) print
  their install hints.  When the banner detects missing automatable
  tools in a notebook, it renders a small "Install packages (n missing)"
  button underneath (`Method -> "Queued"`).  brew's exit-1 on an
  already-installed formula is treated as continue (the re-probe then
  surfaces the real problem, e.g. a stale `ConfigureSubTropica` path).
  The core paclet now ships the Doppio runtime
  (`scripts/doppiofubini/doppio/`) and the IterInt driver source, and
  `stEnsureDoppioLoaded` resolves through `$SubTropicaInstallDir` (the
  old `FindFile` anchor pointed at `Kernel/` in paclet installs, so
  `MethodLR -> "Doppio"` only worked from a dev tree).

- **IterInt probe executes the driver (GSL/Boost dylib detection).**  The
  `iterint_mpfr` driver links GSL/Boost/MPFR/MPC; a build whose dylibs
  were since removed still path-resolves but dies at first use with a
  cryptic dyld error.  The dependency probe now runs the driver briefly:
  a dynamic-loader failure demotes the badge to an error whose
  `STCheckDependencies[]` message carries the fix
  (`brew install gsl boost mpfr libmpc`).  The libraries themselves are
  deliberately not badged (the registry lists invocable tools, not their
  build libraries).

- **Known issue (msolve >= 0.9.5):** internal research variants that drive
  msolve through FiniteFlow32's `FFAlgGroebner` fail against msolve 0.9.5
  (`FF::badgroebnercoeffnode`).  Nothing user-facing is affected.

- **msolve dependency badge + `MsolvePath` option.**  msolve joins the
  dependency registry as the Groebner-basis backend of the experimental
  linear-reducibility tooling: probed at load (`msolve -V`), shown in a
  new engines badge row (`HyperFLINT  IterInt  msolve`), configurable via
  `ConfigureSubTropica[MsolvePath -> ...]` (default: `msolve` resolved
  from `PATH`; `brew install msolve`).  The tools badge row no longer
  overflows the banner width (the old 7-badge row was clamped flush-left
  and spilled past the art's right edge).

- **Ecosystem badges + tool-path options.**  The welcome banner now
  probes and displays the loop-calculation ecosystem (pySecDec, FIESTA,
  AMFlow, feyntrop, FiniteFlow, SPQR, LiteRed, FIRE, HyperInt, ginsh,
  IterInt, Kira, FireFly, Fermat, NeatIBP, SpaSM, Singular, FORM,
  PolyLogTools, Libra, DiffExp, ...), and `ConfigureSubTropica` gains
  the matching path options (`KiraPath`, `FermatPath`, `FormPath`,
  `SingularPath`, `LibraPath`, `DiffExpPath`, `NeatIBPPath`,
  `PolyLogToolsPath`).

- **Documentation notebook wave.**  Reference pages under
  `Documentation/English/ReferencePages/Symbols/` for the public API
  (STIntegrate, STVerify, STBenchmark, FeynmanDraw/FeynmanPlot,
  HyperIntica entry points, configuration and library tooling), plus the
  SubTropica guide notebook.

### Changed

- **HyperFLINT is the default symbolic engine when available.**  The
  `"Integrator"` and `"LROrderBackend"` options of `STIntegrate` now
  default to `Automatic`-style dynamic resolution (a `RuleDelayed`
  default evaluated at each read): `"HyperFLINT"` when a usable
  HyperFLINT install is present (`$HyperFLINTAvailable`, which tracks
  `ConfigureSubTropica` overrides and add-on installs), `"HyperIntica"`
  otherwise.  Explicit option settings behave as before;
  `"Integrator" -> "HyperIntica"` reverts a call to the built-in engine.
  The same dynamic default applies to the `STLaunchHyperIntica*` layer.

- Dev-string convention: public releases are 3-part (this release
  collapses the 1.2.2.N dev strings); development continues on 4-part
  1.2.2.N until the next public cut.

### Fixed

- **CRITICAL (HyperFLINT parser): unary minus vs `^` precedence.**
  `-(F)^(-even)` lost its overall sign (`-x^2` parsed as `(-x)^2`).
  Counterterm-only surface in production use; tst0/1/2 and 1m-tbox are
  unaffected, the L=3 triangle ladder was invalid.  Fixed with a
  regression test (parse-tree anchored, not A/B byte-identity, which
  both arms shared through the same parser).

- **`FeynmanDraw` headless guard.**  The symbol carries an OwnValue that
  opens the interactive Graph Editor; any bare evaluation in a headless
  kernel (symbol sweeps, docs builds, harvest tooling) popped GUI
  windows.  Headless kernels now get `FeynmanDraw::nofe` + `$Failed`;
  notebook behavior is unchanged.

- **HyperFLINT discovery: repo `dist/` no longer shadowed by an installed
  add-on.**  On a repository checkout, the CLI search order placed the
  HyperFLINT add-on paclet BETWEEN the local build dir and the repo's
  LFS-shipped `dist/<arch>/`, so a stale installed add-on (e.g. v1.2.1)
  resolved first and the dylib version gate then silently forced the CLI
  transport.  Order is now: local build, repo `dist/`, add-on, static
  fallbacks (paclet-only installs are unaffected).  An explicit
  `ConfigureSubTropica[HyperFLINTPath -> ...]` pin still overrides
  discovery entirely.

- **`STToIterInt` dependency-check ordering.**  The tool registry's
  `getPath` no longer forward-references `stIterIntDriver` (the
  dependency check runs before the implementation definitions; the
  banner badge wrongly showed `[-]`), plus the adversarial-review fixes
  on the translator.

- **Bounded-domain endpoint poles** (carried from 1.1.11.2's class):
  `STIntegrate[integrand, {x, 0, 1}, ...]` dropped 1/eps poles on
  endpoint-regulated integrals; see [1.1.11.2].

---

## [1.2.1] — 2026-06-02

`HyperFLINT` add-on release: ships the **in-process LibraryLink dylib**
(macOS arm64 + Linux x86-64) alongside the CLI; the add-on paclet is
renamed `SubTropicaHyperFLINT` -> `HyperFLINT` (the loader falls back to
the old name for existing installs).  Linux GMP/MPFR/FLINT are built
`-fPIC` from source; per-arch dylibs ship via Git LFS.  The dylib embeds
`hf_version` and the loader version-gates it against
`$SubTropicaVersion` (mismatch falls back to the CLI transport).

## [1.2.0] — 2026-05-29

**HyperFLINT goes public** (MIT): the C++17 hyperlogarithm engine ships
as source plus a prebuilt CLI via the optional add-on paclet, built per
release by CI (macOS arm64 + x86-64).  Static FLINT/GMP/MPFR linking
(dynamic FLINT crashes the Wolfram kernel); runtime `chmod +x` on the
bundled binary (`PacletInstall` strips the execute bit).

---

## [1.1.11.2] — 2026-05-28

Bug fix: bounded-domain `STIntegrate[integrand, {x, 0, 1}, ...]` (and the
`{x, 1, Infinity}` variant) silently dropped 1/ε poles emerging from
endpoint-regulated integrals.  Beta-like integrands such as
`x^(-1+eps) (1-x)^eps` returned `O[eps]^1` instead of
`Gamma[eps] Gamma[1+eps] / Gamma[1+2 eps] = 1/eps + 0 - (Pi^2/6) eps + O(eps^2)`.

### Fixed

- **Bounded `STIntegrate[..., {x, 0, 1}, ...]` recovers endpoint poles.**
  The pre-fix path (`stIntegrateBoundedEps`) eps-expanded the integrand
  *before* integration and handed each non-negative ε-coefficient to
  `HyperIntica` with the user's bounds intact.  This loses the regulator
  on integrals where ε lives in an endpoint exponent: the ε⁰ coefficient
  of `x^(eps-1)(1-x)^eps` is `1/x`, and `HyperIntica[1/x, {x,0,1}]` silently
  collapses to 0 via `ZeroInfPeriod -> ZeroInfPeriodAsMpl // FullSimplify`,
  so the 1/ε pole that should have emerged from regulating ∫dx/x at x=0
  is invisible.  The new path applies a change of variables that maps
  each bounded interval to (0, ∞)

  ```
  {x, 0, 1}        ->  x = t/(1+t),  dx = dt/(1+t)^2
  {x, 1, Infinity} ->  x = 1 + t,    dx = dt
  ```

  and tail-recurses `STIntegrate` with all-(0, ∞) limits.  The standard
  projective pipeline (`STEvaluateEulerIntegral` -> `STExpandIntegral`)
  then sector-decomposes endpoint regulators and recovers the poles
  correctly.  Regression test: `scripts/test_bounded_cov_2026-05-28.wl`
  (the Beta integral plus two single-factor pole cases).

### Changed

- **`stIntegrateBoundedEps` removed; `stBoundedToInfinity` added.**  The
  ~80-line expand-then-integrate helper is replaced by a ~25-line CoV
  helper.  Its two diagnostic messages (`STIntegrate::boundedCoeffFailed`,
  `STIntegrate::boundedSeriesFailed`) are no longer reachable and have
  also been removed.
- **HyperFLINT prebuilt distribution rebuilt for 1.1.11.2** (`release-tuned`,
  `-mcpu=apple-m4`, static FLINT).

---

## [1.1.11.1] — 2026-05-27

Robustness fixes around `MethodLR` / pinned-gauge integration and the
HyperFLINT LR backend.  No user-facing API changes; existing scripts
keep working unchanged.

### Fixed

- **Pinned-gauge `Fast` -> `Standard` (+ `FindRoots` -> True) recovery.**
  In `STEvaluateGraph`'s non-automatic-gauge branch, the first
  `STfindLinearlyReducibleOrders2` call now traps the `STEspressoFubini::noorder`
  `Abort[]` and, when still on `MethodPolysAndPairs -> "Fast"`, rebuilds
  under `"Standard"` and retries with `FindRoots -> True` (the maximal
  permitted combo) before declaring NOLR.  Mirrors what the gauge-scan
  path already achieves via the scoring-time Fast -> Standard rerun.
  A genuine NOLR under `"Standard"` re-aborts as before.  The fix is
  also mirrored in `STEvaluateEulerIntegral`'s NO-SCAN branch.
  Previously, `STIntegrate[..., "Gauge" -> {x_i -> 1}, ...]` could
  `$Abort` on diagrams the scan path handles fine (e.g. the off-shell
  massless-leg hexagon under any pinned gauge).
- **`stDispatchFubini2` falls back to HyperIntica on a HyperFLINT NOLR
  verdict, not only on a hard `$Failed`.**  HF's step-strategy routing
  can NOLR a face that `STFasterFubini2` reduces (observed on
  pinned-gauge hexagon faces), so its NOLR is now cross-checked with
  HyperIntica before being trusted.  New helper `stLRResultNOLRQ`
  detects NOLR in both FindRoots-shape conventions
  (`{NOLR, Infinity}` and `{{NOLR, Infinity}, _}`).

### Changed

- **HyperFLINT prebuilt distribution rebuilt for 1.1.10.1.**  The
  previous `dist/macos-arm64/hyperflint` was staged for
  `SubTropica.wl 1.1.8.12` and emitted no `schema_version` /
  `hf_version` in its `eval-json` response, triggering
  `STFindLROrdersHF::schemamismatch` and `versionmismatch` warnings.
  Rebuilt with the `release-tuned` preset
  (`-mcpu=apple-m4`, static FLINT) at `HF_VERSION=1.1.10.1`, staged
  via `HyperFLINT/scripts/stage_dist.sh`.

### Documentation

- **`docs/antropica-usage.md`** — practical guide to the three
  `STIntegrate` options that drive AnTropica rationalization
  (`MethodLR -> "AnTropica"`, `"AutoRationalize" -> True`,
  `FindRoots -> "AnTropica"`): what each one does, when to use which,
  diagnostics, and current limitations.

---

## [1.1.9] — 2026-05-21

Library expansion and a new in-UI request-paper workflow.  No kernel
API changes; user-visible additions are concentrated in the library
browser and the submission pathway.

### Added

- **"Request paper analysis" in the library browser.**  An empty-state
  toast appended to the bottom of the library list (also shown when a
  search yields no matches) opens a modal that takes an arXiv ID plus
  an optional reason / name / email.  Submitting relays the request
  through a Cloudflare Worker (`/request-paper`) and a GitHub Actions
  workflow that files a public issue on the SubTropica repository
  with the `paper-request` label.  Repeated submissions of the same
  arXiv ID within 24 h are deduplicated.
- **Spiering, Wilhelm, Zhang (arXiv:2406.15549) ingest** — 3 new
  library entries from two-loop intersection-theory examples.
- **Bargiela et al. (arXiv:2512.13794) ingest** — 79 new library
  entries covering a parametric two-loop family `I_{a,b,c}` (with
  starred variants).
- **`function_class: "higher_genus"` schema extension** for integrals
  whose period structure is a Riemann surface of genus g > 1.  Two
  optional companion fields: `genus` (positive integer) and
  `hyperelliptic_confirmed` (boolean).  Existing elliptic entries
  carry `genus: 1` automatically.
- **Marquee `PrimaryName` curation** for 7 newly-introduced frontier
  topologies.

### Changed

- **Inline LaTeX renders correctly in library titles and
  descriptions.**  146 topology / configuration titles and 79
  record descriptions had their embedded math (e.g. `I_{4,3,3}`,
  `M^2 - s_{12} - s_{23}`) wrapped with `$...$` so the UI typesets
  them via KaTeX.  Previously the same fragments were shown as
  raw LaTeX source.  Affected fields: `Name`, `PrimaryName`,
  `CanonicalName`, `Names[]`, and `Records[].description`.
- **`PrimaryName` now reaches the UI.**  The library.json builder
  was silently dropping `PrimaryName` on rollup; 327 curated names
  authored across previous releases had never been visible.  The
  aggregator now emits both `name` and `primaryName` per topology.
- **110 duplicate paper records auto-removed** across 72 entries
  (same `texkey`, identical or near-identical descriptions; the
  highest-quality record is kept).
- **19 new paper thumbnails** added.
- **Community submissions**: 3 results from PRs #30 and #33 on the
  public repo (`e12|e2|e|` and `e12|e3|e3|e|` two-loop one-mass
  families).

### Fixed

- **Spurious n=1 "Sunrise tadpole" topology removed.**  The entry at
  `111|e|:000|0|` was physically impossible (with one external leg,
  momentum conservation forces $p \to 0$, contradicting the cited
  $k_1^2 = M^2$).  The record (Zhang, arXiv:1612.02249, Exercise
  3.1) was describing the n=2 self-energy `e111|e|:1000|1|`; it
  has been migrated to the canonical entry, which now carries 9
  references.
- **Machine-generated audit text scrubbed from descriptions**: 158
  entries had inlined correction blocks and internal classifier
  tags pasted into `Records[].description`; the audit trail now
  lives in `Records[].structural.corrections[]`.

---

## [1.1.8] — 2026-04-27

UI and numerical-verification stability release.  Closes a systematic
30-case regression campaign over the live UI → kernel → backend path.

### Added

- **Per-call FIESTA `DataPath` isolation.**  `STNIntegrate[..., Method ->
  "FIESTA"]` now writes each call into its own scratch directory; back-to-back
  FIESTA verifications no longer trip on stale workspace artefacts.
- **`STVerify[..., MaxTime -> N]`.**  Per-call wall-clock cap, propagated to
  every backend's own time controls and to the outer `TimeConstrained`
  boundary.
- **Notebook output is no longer flooded by UI activity.**  `Print` / `Echo`
  emitted by request handlers (and by third-party numerical backends) is
  redirected to a per-session `kernel.log`; the JSON response file
  remains the single user-visible channel.

### Changed

- **Library "Load to editor" pre-fills the diagram name** with the per-config
  `CanonicalName` (e.g. *"double box, 1 mass"*), falling back to the
  topology-level name.
- **UI default LR algorithm is `Lungo`** in the Advanced panel; the old
  `Espresso` selection in the HTML disagreed with the JS default and could
  silently flip the active method on first interaction.
- **Export tab no longer emits `MethodLR` / `FindRoots` options when they
  match the current defaults** — only non-default options surface in the
  emitted `STIntegrate` command.
- **Library thumbnails: shorter external legs.**  Force-layout shrink applied
  to leg vertices in thumbnails so the diagram body dominates small previews.
- **UI multi-slot leg masses now emit kernel-canonical `M[v]` form**, matching
  `STCNickelToGraph`.  Single-slot legs still emit the bare symbol `M`.

### Fixed

- **`handleIntegrate` / verify IPC handlers surface the real exception** from
  the inner `STIntegrate` / `STVerify` call instead of a generic
  *"STIntegrate crashed"* / *"STVerify crashed"* string.  Errors like
  `STEspressoFubini::noorder`, `Symbolic::ivar`, and `STSymanzik::nodim`
  now reach the UI banner and the friendly-error classifier.
- **AMFlow result-shape and shared/massless-leg handling.**  AMFlow's IBP/DE
  output was being parsed in one shape on physical inputs and a different
  shape on shared-mass / massless-leg edge cases; both are now normalized
  before comparison against the analytic series.
- **`STToGinsh` `N[]` fallback no longer produces silently-wrong numbers.**
  The fallback path (used when ginsh isn't on `$Path`) skipped the
  `Sqrt[...]` unwrapping step, returning numerically incorrect values
  without any error.  The fallback now asserts the same prerequisites
  ginsh does and refuses to run if they don't hold.
- **`ConfigureSubTropica[<partial>]` no longer clobbers globals.**  Partial
  calls (e.g. `ConfigureSubTropica[PythonPath -> "..."]`) were resetting
  every unspecified global to its package default; the setter now writes
  only the arguments the caller passed.
- **Several UI shared-mass topologies (1-mass triangles, boxes) no longer
  return empty `SeriesData`.**  Two independent bugs were fused: the UI
  was emitting `Subscript[M, slot]` for multi-slot leg masses (kernel
  expected `M[v]`), tripping `stFindEuclideanRegion`'s head-based check
  and selecting a degenerate kinematic point; and the kernel-side
  memoization cache key ignored `MassConfig`, so a stale hit from a
  prior different-mass run shadowed the recomputation.  Both ends fixed;
  the misleading reason string *"shared-mass on-shell — unsupported"*
  is replaced by *"no Euclidean kinematic point found."*
- **UI ×MPL false-negative on diagrams that need rationalization.**  The
  "Check if MPL" button reported ×MPL on topologies whose Symanzik
  polynomial requires fibered rationalization first, even though a route
  to MPLs exists once `FindRoots` is enabled; the Tier-2 estimate now
  consults `FindRoots` state before issuing the verdict.


## [1.1.4] — 2026-04-23

### Fixed

- **`STSubmitResult` from a notebook** no longer aborts with "no edges/nodes
  available." `stGateVerification` now reads the graph from
  `$integrationResult["uiResult"]` (populated by notebook `STIntegrate`) and
  falls back to `$integrationConfig` only for the UI/HTTP path.
- **`STSubmitResult` local dedup** now canonicalizes dedup-key fields before
  comparison. Previously `epsOrder` ("0" vs 0), `dimension` (`"4 - 2*eps"` vs
  `"4-2*eps"`), and `substitutions` (`""` vs `"{}"`) were compared with `===`
  and diverged on type or whitespace, causing spurious submissions of results
  already in `library-bundled/`.
- **`STNIntegrate[..., Method -> "FIESTA"]` with imaginary internal/external
  mass labels** no longer trips `Greater::nord` inside FIESTA's sector
  decomposition. Auto-detection of `ComplexMode` now uses
  `TrueQ[Positive[...]]`, which correctly returns `False` for
  `I*Sqrt[|Msq|]` entries coming from `stMakeVerificationPoint` in the
  Euclidean region.

## [1.1.0] — 2026-04-22

First public release of SubTropica — a Mathematica package for computing
Feynman integrals via tropical geometry.  The package automates the tropical
subtraction algorithm end-to-end: from a Feynman diagram (drawn in a GUI,
a graph topology, a propagator list, or a raw Euler integrand) to an analytic
expression in terms of hyperlogarithms, multiple polylogarithms, and MZVs.

Companion paper:
M. Giroux, S. Mizera, G. Salvatori, *SubTropica*,
[arXiv:2604.20954](https://arxiv.org/abs/2604.20954) [hep-th].

### Package at a glance

- **Core integrator.** `STIntegrate` is the single entry point for the
  full pipeline.  It accepts five input forms — interactive GUI, graph
  topology `{edges, nodes}`, propagator list, Mathematica-style `{x,a,b}`
  limits, and pre-built Euler quadruples `{pref, integrand, xvars, coeffs}`.
  Options cover dimension, ε-order, gauge fixing, heuristics, parallelism
  granularity, algebraic-letter handling, and post-processing.
- **Tropical subtraction engine.** Automatic Newton-polytope analysis,
  tropical subtraction scheme, singular subtractions, and ε-expansion for
  generic Euler integrals.  Handles logarithmic and power divergences;
  supports explicit and automatic Nilsson–Passare continuation for cases
  outside the geometric locus.
- **HyperIntica.** A native Mathematica reimplementation of
  [HyperInt](https://arxiv.org/abs/1401.4361): hyperlogarithm integration
  with linear reducibility analysis, gauge scoring heuristics, parallel
  face-by-face integration, and an internal MZV lookup table.
- **Numerical backends.**  `STNIntegrate` and `STVerify` route to four
  independent backends — [pySecDec](https://github.com/gudrunhe/secdec),
  [FIESTA](https://bitbucket.org/feynmanIntegrals/fiesta),
  [AMFlow](https://gitlab.com/multiloop-pku/amflow) (FiniteFlow+LiteRed or
  FIRE+LiteRed), and [feyntrop](https://github.com/michibo/feyntrop) —
  for independent numerical verification of analytic results.
- **Finite-field pipeline.**  Optional
  [FiniteFlow](https://github.com/peraro/finiteflow) +
  [SPQR](https://github.com/Giu989/SPQR) backend for finite-field
  arithmetic on partial fractions, avoiding intermediate expression swell.
- **Interactive GUI.**  Browser-backed diagram editor launched by calling
  `STIntegrate[]` with no arguments — draw the graph, assign masses, set
  options, integrate, and inspect timings, kernel logs, and symbol output
  in tabbed panels.  The Export panel emits ready-to-paste `STIntegrate`
  commands in three input forms (graph, propagator list, Euler quadruple)
  and is fully client-side, so it renders in real time as you edit.
- **Non-blocking UI.**  `STBrowser[]` starts the local server and opens the
  UI in your default browser without spawning the native viewer, parallel
  kernels, or the main polling loop.  The evaluation cell returns
  immediately, letting you use the library browser, Review tool, and
  Export panel in parallel with other notebook work.  Use `STIntegrate[]`
  when you need the UI to call back into Mathematica for integration;
  `STStop[]` shuts everything down.
- **Companion library.**  A curated library of Feynman integrals ships
  with the package under `library-bundled/` (one directory per Nickel
  canonical topology × mass configuration).  The web front-end at
  [subtropi.ca](https://subtropi.ca) provides real-time topology matching
  against this library.  Current inventory:
  - **314** canonical topologies
  - **731** mass configurations
  - **178** computed symbolic results (all numerically verified against
    pySecDec or FIESTA where applicable)
  - **1,283** arXiv papers scanned for references

### Notation and conventions

- **Measure:** `dx / x` internal convention with explicit flattening at
  the user-facing API surface; see `docs/README.md` §2 for the full
  convention flow-chart.
- **Symanzik polynomials:** `U > 0`, `F ≤ 0` in the Euclidean region
  (both sign conventions supported internally); see
  [`notes/normalization.tex`](notes/normalization.tex) for the audit.
- **Algebraic letters:** `Wm[i]` / `Wp[i]` pairs carried as atoms in the
  returned series; explicit root substitutions available via
  `GetAlgebraicBackSubRules[]`.
- **Mass scales:** internal mass > external mass > Mandelstam, with a
  canonicalized symbol alphabet (`W_i` labels, trivial-1 drop, no
  compound `W` expressions).
- **Nickel index:** Mathematica-canonical first-appearance digit
  assignment throughout the library.

### Library & web companion

- 1,283 arXiv papers scanned via the extraction pipeline
  (`process_arxiv_papers` → validator → `extracted_to_library.wl`).
- Per-topology canonical names via `data/topology_names.json` (Tier-1 +
  compound chains + fallback).
- Per-diagram canonical names computed via the library-audit pipeline.
- Unphysical topologies (disconnected graphs, valence-≤ 2) quarantined
  under `library-quarantined/`.
- Submissions of new results: either push a PR to the public repo or use
  the Cloudflare Worker endpoint behind the `Submit` button in the web UI
  (auto-opens a curated GitHub PR).

### Numerical-verification toolchain

- **STVerify** — evaluates symbolic result at an auto-generated Euclidean
  kinematic point and compares against a numerical backend.  Detects
  non-Euclidean regions, handles shared on-shell/internal masses per
  backend, resolves the iε sheet via the `conjugate-fallback` pass, and
  auto-resolves delta-sign algebraic-letter ambiguities introduced by
  `FindRoots`.
- **Backends:** pySecDec + FIESTA + AMFlow (FF+LR or FIRE+LR) + feyntrop.
  Each is routed through its own compilation / IBP / sector-decomposition
  pipeline; STVerify forwards only user-supplied options to preserve
  backend-specific defaults.

### Installation

```mathematica
PacletInstall["https://subtropi.ca/SubTropica.paclet"]
Needs["SubTropica`"]
```

`ConfigureSubTropica[…]` persists tool paths (polymake, ginsh, pySecDec,
FIESTA, AMFlow/LiteRed/FIRE, feyntrop, FiniteFlow/SPQR, Maple+HyperInt)
in `$UserBaseDirectory`.  The package auto-detects tools on `$Path`, so
most users only set `PolymakePath` once.

### Requirements

- Mathematica 13.1+ (tested through 14.2)
- polymake ≥ 4.0 (required for Newton-polytope computations)
- Python ≥ 3.8 (required for the GUI and pySecDec driver)
- Optional: FiniteFlow, SPQR, pySecDec, FIESTA, AMFlow, feyntrop, ginsh,
  Maple + HyperInt — each enables a specific backend or convenience
  feature.  `STBenchmark[]` reports which dependencies are live.

### License

- **Code:** MIT ([`LICENSE`](LICENSE))
- **Curated library data:** CC BY-NC-SA 4.0 ([`LICENSE-DATA`](LICENSE-DATA))

### Citation

If SubTropica contributes to work you publish, please cite the companion
paper above and (optionally) the paclet itself:

```
@software{SubTropica,
  author  = {Giroux, Mathieu and Mizera, Sebastian and Salvatori, Giulio},
  title   = {{SubTropica}: Feynman Integrals via Tropical Geometry},
  version = {1.1.0},
  year    = {2026},
  url     = {https://subtropi.ca}
}
```
