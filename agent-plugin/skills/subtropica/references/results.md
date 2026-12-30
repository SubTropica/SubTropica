# Reading a result

`result` (tool `integrate_result`) returns

- `state`: the final state of the job;
- `summary`: what was computed (below);
- `value`: the series as Mathematica InputForm text, cut at `max_chars`;
- `value_file`: the file with the whole value, and `value_truncated`.

## The summary

| field | content |
|---|---|
| `call` | the `STIntegrate[...]` call that ran, as text |
| `source` | `integrated`, or `stored` if the package returned a stored value |
| `dimension`, `order` | as used |
| `normalization`, `prefactor`, `integrand`, `variables` | the integral that the value is: for a graph, the prefactor times the integral of the integrand over positive `x_i` with the measure `dx_1/x_1 ... dx_n/x_n` and one variable set to 1; for an Euler request, the integral of the integrand with the measure `dx_1 ... dx_n` |
| `symbols` | each free symbol of the result with its meaning |
| `names` | internal names `prm1, ...` of the names that the request introduced |
| `series_from`, `series_through` | lowest and highest power of `eps` |
| `leaves` | size of the expression |
| `contour_symbols` | number of symbols `delta[...]` in the value |
| `square_root_letters` | number of letters `Wm[i]`, `Wp[i]` |
| `euclidean_test` | whether `evaluate` can test a point for this job, and how many coefficients it tests |
| `route` | which subtraction route ran, with gauge, integration order and number of terms |
| `integrator`, `version`, `versions`, `wolfram` | what computed it |
| `messages` | messages of the package during the run |
| `integrate_seconds` | time of the `STIntegrate` call |

## The value

`SeriesData[eps, 0, {c0, c1, ...}, nmin, nmax, 1]` stands for
`c0 eps^nmin + c1 eps^(nmin+1) + ...` up to `eps^(nmax-1)`.

The coefficients contain

- rational functions and logarithms of the kinematic symbols;
- `Hlog[z, {a1, ..., an}]`: the hyperlogarithm, the iterated integral
  `Integrate[dt1/(t1 - a1) Integrate[dt2/(t2 - a2) ...]]` from 0 to `z`;
- `mzv[n1, ...]` and `zeta[n]`: multiple zeta values, `mzv[2] = Pi^2/6`;
- `PolyGamma[n, 1]`: constants, `PolyGamma[2, 1] = -2 Zeta[3]`;
- `delta[...]`: a contour symbol, +1 or -1;
- `Wm[i]`, `Wp[i]`: the two roots, in an integration variable, of a quadratic polynomial
  whose coefficients are kinematic symbols.

Example, the massless box through `eps^0` (`s12`, `s23` negative):

```
SeriesData[eps, 0, {4/(s12*s23), (-4*Log[-s23] + 2*Log[s23/s12])/(s12*s23), (...)/(3*s12*s23)}, -2, 1, 1]
```

with the prefactor `E^(eps*EulerGamma)*Gamma[2 + eps]` and the integrand
`x1*x2*x3*x4*(x1 + x2 + x3 + x4)^(2*eps)*(-(s23*x1*x3) - s12*x2*x4)^(-2 - eps)`.

## Numbers

`evaluate` takes one rational number for each free symbol and returns `coefficients`, one
row for each power of `eps` with real and imaginary part. With contour symbols in the value
it also returns `other_signs`. A value that depends on the signs is not a valid value at
that point.

The test for a Euclidean point is sufficient and not necessary. Every polynomial of the
integrand that is not raised to a positive integer power must have positive coefficients at
the point, and so must every factor without integration variables that is raised to a power
other than an integer. For the massless box the coefficients are `-s12` and `-s23`. A
refusal says "not shown to be Euclidean". Where the integrand is not a product of powers of
polynomials, the job has no test, and `evaluate` refuses every point for it.

The expression is a function of the kinematics at Euclidean points. At a physical point its
logarithms and hyperlogarithms need a continuation that the plugin does not perform.
