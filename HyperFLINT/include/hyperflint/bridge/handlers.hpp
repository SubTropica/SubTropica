// Phase γ.1: transport-neutral JSON handlers.
//
// Both the CLI (`hyperflint eval-json`) and the LibraryLink shared
// library route through these pure string-in / string-out functions.
// The CLI prints the returned string to stdout with a trailing newline;
// the LibraryLink entry point passes it back to Mma via
// MArgument_setUTF8String.  Neither touches stderr or the process exit
// code — all errors are encoded as JSON-shaped responses with an
// `"error"` field so both transports can surface them uniformly.
//
// Currently migrated:
//   - find_lr_orders (Phase γ.1 scope)
//   - partial_fractions (Track 8.1b chunk-2b iter-48)
//   - linear_factors (Track 8.1b chunk-3 iter-50)
//   - hyperflint_sym
// Remaining CLI handlers still print to stdout directly; they migrate
// to this module as they're exposed through LibraryLink.

#pragma once

#include <string>

namespace hyperflint {
namespace handlers {

// Takes the full JSON request body (the usual {"op": "find_lr_orders",
// "xvars": [...], "groups": [[...]], ...} shape).  Returns the JSON
// response body (no newline, no leading/trailing whitespace).  Never
// throws — all exceptions are caught and converted to
// {"op":"find_lr_orders","error":"<msg>"} responses.  Caller chooses
// whether to append a newline / push to stdout.
std::string find_lr_orders(const std::string& body);

// MPL program, item 5: {"op":"merge_dumps","dumps":[<path>, ...],
// "minus":[<path>, ...], "partial": bool, "write": <path>} (all but "dumps"
// optional) sums the states or results of step dumps, less those under
// "minus" (integrator/step_dump.hpp), and returns them as a hyperflint
// result, with the kind and step of the dumps. Shards must cover their
// source exactly unless "partial" is true; "write" also writes the sum.
std::string merge_dumps(const std::string& body);

// Doppio-port phase 3 bridge op (2026-06-06): the projective Cheng-Wu
// GAUGE SCAN with Doppio keep rules (lr_scan::find_lr_orders_scan).
// Request shape:
//   {"op":"find_lr_orders_scan", "groups":[[...]], "xvars":[...],
//    "coeff_vars":[...], "exps":[[[a,b],...],...] (REQUIRED),
//    "keep_rule":"Strict"|"FindRoots", "euler_filter":bool,
//    "max_orders":N}
// Response: envelope + {"projective":bool,"truncated":bool,
//    "orders":[{order, gauge, score, carried_sqrts, kin_sqrts,
//               terminal_quads}, ...]}  (score-ascending).
// Never throws; errors as {"op":"find_lr_orders_scan","error":...}.
std::string find_lr_orders_scan(const std::string& body);

// Factor-prediction table (spec docs/superpowers/specs/
// 2026-06-11-stfactorpredictor-design.md): single-chain replay along
// the supplied LR order, tabulating monic pair differences (deg-1) and
// per-letter coefficient/disc factor lists.  Request shape:
//   {"op":"factor_table", "groups":[[...]] | "polys":[...],
//    "xvars":[...], "coeff_vars":[...], "order":[...],
//    "algebraic_letters":<bool>?, "max_pairs":N?, "max_singletons":N?,
//    "max_response_mb":N?}
// Response: spec section 4.4 (envelope + interned polys + stages +
// pairs + singletons + stats).  Never throws; errors as
// {"op":"factor_table","error":"<msg>"} with the envelope stamped.
// Guards (max_pairs / max_singletons / max_response_mb) are loud
// errors naming the count reached, never truncation.
std::string factor_table(const std::string& body);

// Track 8.1b chunk-2b (iter-48): transport-neutral partial_fractions
// handler.  Request shape:
//   {"op":"partial_fractions", "f":<str>, "var":<str>,
//    "vars":[...], "algebraic_letters":<bool>}
// Returns the CLI-form response body (no envelope, no newline):
//   {"op":"partial_fractions","var":"X","polynomial_part":"...",
//    "poles":[...], "vars":[...]}
// Never throws; errors travel as {"op":"partial_fractions",
// "error":"<msg>"} (or envelope-stamped via error_json_op for
// internal exceptions).  CLI appends '\n' and writes to stdout; the
// C ABI wrapper in src/bridge/c_abi.cpp produces a parallel envelope-
// stamped form for external consumers.
std::string partial_fractions(const std::string& body);

// Track 8.1b chunk-3 (iter-50): transport-neutral linear_factors
// handler.  Request shape:
//   {"op":"linear_factors", "poly":<str>, "var":<str>,
//    "vars":[...], "introduce_algebraic_letters":<bool>}
// Returns the CLI-form response body (no envelope, no newline):
//   {"op":"linear_factors","constant":"...",
//    "linear":[[mult, pole_num, pole_den], ...],
//    "nonlinear":[[mult, factor_str, deg], ...],
//    "vars":[...]}
// Never throws; errors travel as
// {"op":"linear_factors","error":"<msg>"} (or envelope-stamped via
// error_json_op for internal exceptions).  CLI appends '\n' and writes
// to stdout; the C ABI wrapper in src/bridge/c_abi.cpp produces a
// parallel envelope-stamped form for external consumers.
std::string linear_factors(const std::string& body);

// Integrator handler.  JSON request / response shape identical to the
// CLI `hyperflint` op (see bridge/cli/main.cpp handle_hyperflint for
// the full schema).  Never throws; JSON-encodes divergence / failure /
// internal errors in the response.
std::string hyperflint_sym(const std::string& body);

}  // namespace handlers
}  // namespace hyperflint
