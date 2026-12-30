// cg_handlers.hpp -- bridge operations of the compatibility-graph reduction
// (include/hyperflint/integrator/cg_reduction.hpp).
//
//   cg_path    the single path along an order
//   cg_table   the table over subsets: count of orders, best orders, checks of orders
//   cg_search  the depth-first search for orders
//   cg_step    one reduction step on a given graph (for tests)
//   cg_batch   a list of such requests, one response line each
//
// Contract: docs/op-contracts.md, section "cg_* (compatibility-graph reduction)".
#pragma once

#include <cstdio>
#include <string>

namespace hyperflint {
namespace handlers {

// Schema number of the cg_* operations, stated in every response.
constexpr int kCgSchema = 1;

// One request (op cg_path, cg_table, cg_search or cg_step): its response as one line of
// JSON.  Never throws.  A failed request gives {"op", "id", "schema", "error", "error_kind"}.
std::string cg_request(const std::string& body);

// {"op": "cg_batch", "requests": [...], "total_cap_s": t, "kill_margin_s": k}.
// For the command-line binary only: its watchdog ends the process.
// Writes one line for each request to out as it finishes, flushed, then {"done": n, ...}.
// Each request gets a new session and the time that is left of total_cap_s.  A request that
// is still running kill_margin_s (default 5) after its limit gets a line with the
// error_kind "overrun", and the process ends with exit code 98: the requests after it have
// no line, and the caller sends them again.  Returns the exit code of the process (0, or 2
// for a malformed batch).
int cg_batch(const std::string& body, std::FILE* out);

}  // namespace handlers
}  // namespace hyperflint
