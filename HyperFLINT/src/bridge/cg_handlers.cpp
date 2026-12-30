// cg_handlers.cpp -- bridge operations of the compatibility-graph reduction.
//
// Request (all operations):
//   "op"            "cg_path" | "cg_table" | "cg_search" | "cg_step"
//   "id"            a string of the caller, repeated in the response
//   "xvars"         integration variables (they fix the order of the context)
//   "coeff_vars"    every other symbol of the polynomials (not detected automatically)
//   "polys"         polynomials as text; a request without them, or with none, is refused
//   "rule"          "Clique" (default) | "Francis"
//   "time_cap_s"    deadline of the request in seconds (absent or 0: none; negative: refused)
//   "memory_mb"     limit on the bytes that the session holds (absent or 0: none; negative: refused)
//   "skip_clauses"  test hook, refused unless the environment has HF_CG_TEST_HOOKS=1
//   "point_names", "point_a1", "point_a2", "point_r"   integer points for fingerprints
// cg_path:    "order" (a permutation of xvars), "fingerprints" (bool)
// cg_table:   "vars" (a permutation of xvars, default xvars; it fixes the positions),
//             "order_count" (bool), "best" (m), "check_orders" ([[...], ...]),
//             "entries" ("" | "fingerprints" | "polys")
// cg_search:  "vars" as for cg_table, "max_orders" (0: all)
// cg_step:    "compat" ([[i, j], ...], positions in polys; absent: all pairs), "pivot",
//             "bound" (polynomials; absent: none).  The polynomials are taken as they
//             are, not factored.
//
// Response: "op", "id", "schema", "hf_version", "n_xvars", "n_polys" (the numbers that
// the engine read), "skip_clauses" (the active list), "seconds", and the fields of the
// operation.  Polynomials leave as text and never as ids.  Numbers of the fingerprints
// are strings.

#include "hyperflint/bridge/cg_handlers.hpp"

#include <algorithm>
#include <atomic>
#include <chrono>
#include <cmath>
#include <cstdlib>
#include <limits>
#include <mutex>
#include <sstream>
#include <thread>
#include <unistd.h>

#include "hyperflint/bridge/json_min.hpp"
#include "hyperflint/integrator/cg_reduction.hpp"

#ifndef HF_VERSION_STRING
#define HF_VERSION_STRING "unknown"
#endif

namespace hyperflint {
namespace handlers {

namespace {

using jsonmin::json_array_interior;
using jsonmin::json_bool_member;
using jsonmin::json_member_present;
using jsonmin::json_nested_str_arrays;
using jsonmin::json_number_member;
using jsonmin::json_str_array;
using jsonmin::json_str_field;
using jsonmin::json_subvalues;

std::string esc(const std::string& s) {
    std::string out;
    out.reserve(s.size());
    for (char c : s) {
        switch (c) {
            case '"': out += "\\\""; break;
            case '\\': out += "\\\\"; break;
            case '\n': out += "\\n"; break;
            case '\r': out += "\\r"; break;
            case '\t': out += "\\t"; break;
            default:
                if (static_cast<unsigned char>(c) < 0x20) {
                    char buf[8];
                    std::snprintf(buf, sizeof buf, "\\u%04x", static_cast<unsigned>(static_cast<unsigned char>(c)));
                    out += buf;
                } else {
                    out += c;
                }
        }
    }
    return out;
}

std::string q(const std::string& s) { return "\"" + esc(s) + "\""; }

std::string str_list(const std::vector<std::string>& v) {
    std::string out = "[";
    for (std::size_t i = 0; i < v.size(); ++i) out += (i ? "," : "") + q(v[i]);
    return out + "]";
}

std::string num(double x) {
    std::ostringstream o;
    o.precision(6);
    o << std::fixed << x;
    return o.str();
}

std::string fp_json(const cg::Fingerprint& f) {
    return "[" + q(std::to_string(f.nv)) + "," + q(std::to_string(f.ne)) + "," + q(std::to_string(f.V)) + "," +
           q(std::to_string(f.E)) + "]";
}

struct Common {
    std::string op, id;
    std::vector<std::string> xvars, coeff_vars, polys;
    cg::Rule rule = cg::Rule::Clique;
    std::string rule_name = "Clique";
    double time_cap = 0, memory_mb = 0;
    std::vector<std::string> skip;
};

std::string head(const Common& c, const cg::CgSession* s, double seconds) {
    std::string out = "{\"op\":" + q(c.op) + ",\"id\":" + q(c.id) + ",\"schema\":" + std::to_string(kCgSchema) +
                      ",\"hf_version\":" + q(HF_VERSION_STRING) + ",\"rule\":" + q(c.rule_name) +
                      ",\"n_xvars\":" + std::to_string(c.xvars.size()) + ",\"n_polys\":" + std::to_string(c.polys.size()) +
                      ",\"skip_clauses\":" + str_list(s ? s->skip_clauses() : std::vector<std::string>{}) +
                      ",\"seconds\":" + num(seconds);
    if (s)
        out += ",\"stats\":{\"factor_calls\":" + std::to_string(s->stats().factor_calls) +
               ",\"divide_calls\":" + std::to_string(s->stats().divide_calls) +
               ",\"steps\":" + std::to_string(s->stats().steps) +
               ",\"polynomials\":" + std::to_string(s->n_polys() - 1) +
               ",\"bytes\":" + std::to_string(s->bytes()) + "}";
    return out;
}

std::string error_line(const std::string& op, const std::string& id, const std::string& kind, const std::string& msg) {
    return "{\"op\":" + q(op) + ",\"id\":" + q(id) + ",\"schema\":" + std::to_string(kCgSchema) +
           ",\"hf_version\":" + q(HF_VERSION_STRING) + ",\"error\":" + q(msg) + ",\"error_kind\":" + q(kind) + "}";
}

// the indices of the names, which must be a permutation of the xvars
std::vector<int> permutation_of_xvars(const cg::CgSession& s, const std::vector<std::string>& names,
                                      const std::string& what) {
    std::vector<int> idx;
    std::vector<char> seen(static_cast<std::size_t>(s.n_xvars()), 0);
    for (const auto& n : names) {
        const int v = s.var_index(n);
        if (v < 0 || v >= s.n_xvars()) throw cg::CgError("input", what + " names " + n + ", which is not an integration variable");
        if (seen[static_cast<std::size_t>(v)]) throw cg::CgError("input", what + " names " + n + " twice");
        seen[static_cast<std::size_t>(v)] = 1;
        idx.push_back(v);
    }
    if (static_cast<int>(idx.size()) != s.n_xvars())
        throw cg::CgError("input", what + " is not a permutation of the integration variables");
    return idx;
}

std::vector<std::string> names_of(const cg::CgSession& s, const std::vector<int>& idx) {
    std::vector<std::string> out;
    for (int v : idx) out.push_back(s.var_name(v));
    return out;
}

std::string var_or_null(const cg::CgSession& s, int v) { return v < 0 ? "null" : q(s.var_name(v)); }

std::string sorted_poly_list(const cg::CgSession& s, const std::vector<cg::Id>& ids) {
    std::vector<std::string> v;
    for (cg::Id i : ids) v.push_back(s.poly_string(i));
    std::sort(v.begin(), v.end());
    return str_list(v);
}

std::string sorted_pair_list(const cg::CgSession& s, const std::vector<cg::Edge>& edges) {
    std::vector<std::pair<std::string, std::string>> v;
    for (cg::Edge e : edges) {
        const auto ends = cg::edge_ends(e);
        std::string a = s.poly_string(ends.first), b = s.poly_string(ends.second);
        if (b < a) std::swap(a, b);
        v.emplace_back(a, b);
    }
    std::sort(v.begin(), v.end());
    std::string out = "[";
    for (std::size_t i = 0; i < v.size(); ++i) out += std::string(i ? "," : "") + "[" + q(v[i].first) + "," + q(v[i].second) + "]";
    return out + "]";
}

std::vector<std::pair<int, int>> int_pairs(const std::string& body, const std::string& key) {
    std::vector<std::pair<int, int>> out;
    for (const auto& sub : json_subvalues(json_array_interior(body, key))) {
        const auto two = json_subvalues(json_array_interior("{\"p\":" + sub + "}", "p"));
        if (two.size() != 2) throw cg::CgError("input", "a compatible pair is not a pair");
        try {
            out.emplace_back(std::stoi(two[0]), std::stoi(two[1]));
        } catch (const std::logic_error&) {
            throw cg::CgError("input", "a compatible pair is not a pair of positions");
        }
    }
    return out;
}

Common read_common(const std::string& body) {
    Common c;
    c.op = json_str_field(body, "op");
    c.id = json_str_field(body, "id");
    c.xvars = json_str_array(body, "xvars");
    c.coeff_vars = json_str_array(body, "coeff_vars");
    if (!json_member_present(body, "polys")) throw cg::CgError("input", "the request has no polynomials");
    c.polys = json_str_array(body, "polys");
    if (c.polys.empty()) throw cg::CgError("input", "the request has an empty list of polynomials");
    if (c.xvars.empty()) throw cg::CgError("input", "the request has no integration variables");
    const std::string rule = json_str_field(body, "rule");
    if (rule.empty() || rule == "Clique") {
        c.rule = cg::Rule::Clique;
        c.rule_name = "Clique";
    } else if (rule == "Francis") {
        c.rule = cg::Rule::Francis;
        c.rule_name = "Francis";
    } else {
        throw cg::CgError("input", "unknown rule " + rule);
    }
    c.time_cap = json_number_member(body, "time_cap_s", 0);
    c.memory_mb = json_number_member(body, "memory_mb", 0);
    // a caller that computes "the time that is left" must not get an unlimited run
    if (c.time_cap < 0 || c.memory_mb < 0) throw cg::CgError("input", "a limit is negative");
    c.skip = json_str_array(body, "skip_clauses");
    if (!c.skip.empty()) {
        const char* hooks = std::getenv("HF_CG_TEST_HOOKS");
        if (!hooks || std::string(hooks) != "1")
            throw cg::CgError("input", "skip_clauses is a test hook and needs HF_CG_TEST_HOOKS=1");
    }
    return c;
}

void configure(cg::CgSession& s, const Common& c, const std::string& body, double cap_override) {
    s.set_skip_clauses(c.skip);
    if (json_member_present(body, "point_names"))
        s.set_points(json_str_array(body, "point_names"), json_str_array(body, "point_a1"),
                     json_str_array(body, "point_a2"), json_str_array(body, "point_r"));
    double cap = c.time_cap;
    if (cap_override > 0 && (cap <= 0 || cap_override < cap)) cap = cap_override;
    s.set_deadline_seconds(cap);
    s.set_memory_limit_mb(c.memory_mb);
}

std::string do_path(const Common& c, const std::string& body, double cap_override) {
    cg::CgSession s(c.xvars, c.coeff_vars);
    configure(s, c, body, cap_override);
    const std::vector<std::string> order_names = json_str_array(body, "order");
    const std::vector<int> order = permutation_of_xvars(s, order_names, "the order");
    const bool fps = json_bool_member(body, "fingerprints", false);
    if (fps && !s.has_points()) throw cg::CgError("input", "fingerprints were requested without points");
    const cg::PathResult r = cg::run_path(s, c.polys, order, c.rule, fps);
    std::string out = head(c, &s, r.seconds);
    out += ",\"order\":" + str_list(order_names) + ",\"n_steps\":" + std::to_string(order.size());
    out += ",\"status\":" + q(r.status) + ",\"complete\":" + (r.complete ? "true" : "false");
    out += ",\"rows\":[";
    for (std::size_t i = 0; i < r.rows.size(); ++i) {
        const cg::PathRow& w = r.rows[i];
        out += std::string(i ? "," : "") + "{\"step\":" + std::to_string(w.step) + ",\"var\":" + var_or_null(s, w.var) +
               ",\"polys\":" + std::to_string(w.polys) + ",\"pairs\":" + std::to_string(w.pairs) +
               ",\"max_terms\":" + std::to_string(w.max_terms) + ",\"seconds\":" + num(w.seconds) +
               ",\"linear_next\":" + (w.linear_next < 0 ? "null" : (w.linear_next ? "true" : "false"));
        if (w.has_fp) out += ",\"fp\":" + fp_json(w.fp);
        out += "}";
    }
    out += "]";
    if (r.complete) {
        out += ",\"score\":" + std::to_string(r.score);
    } else {
        out += ",\"stop_step\":" + std::to_string(r.stop_step) + ",\"stop_var\":" + var_or_null(s, r.stop_var);
        if (r.status == "nonlinear")
            out += ",\"n_nonlinear\":" + std::to_string(r.n_nonlinear) + ",\"n_polys_at_stop\":" + std::to_string(r.n_polys);
        if (r.status == "capped")
            out += ",\"capped\":true,\"cap_cause\":" + q(r.cap_cause) + ",\"cap_in_step\":" + (r.cap_in_step ? "true" : "false") +
                   ",\"cap_step_seconds\":" + num(r.cap_step_seconds);
    }
    if (json_bool_member(body, "final_polys", false)) out += ",\"final_polys\":" + sorted_poly_list(s, r.graph.S);
    return out + "}";
}

std::vector<int> read_vars(const cg::CgSession& s, const Common& c, const std::string& body) {
    const std::vector<std::string> names = json_member_present(body, "vars") ? json_str_array(body, "vars") : c.xvars;
    return permutation_of_xvars(s, names, "the list of variables");
}

std::string do_table(const Common& c, const std::string& body, double cap_override) {
    cg::CgSession s(c.xvars, c.coeff_vars);
    configure(s, c, body, cap_override);
    const std::vector<int> vars = read_vars(s, c, body);
    const std::string entries = json_str_field(body, "entries");
    if (!entries.empty() && entries != "fingerprints" && entries != "polys")
        throw cg::CgError("input", "entries is \"fingerprints\" or \"polys\"");
    if (entries == "fingerprints" && !s.has_points()) throw cg::CgError("input", "fingerprints were requested without points");
    std::vector<std::vector<int>> checks;
    std::vector<std::vector<std::string>> check_names = json_nested_str_arrays(body, "check_orders");
    for (const auto& names : check_names) checks.push_back(permutation_of_xvars(s, names, "an order to check"));

    const cg::Table t = cg::run_table(s, c.polys, vars, c.rule);
    // what follows only reads the table: no deadline applies to it
    s.clear_deadline();
    std::string out = head(c, &s, t.seconds);
    out += ",\"vars\":" + str_list(names_of(s, vars)) + ",\"complete\":" + (t.complete ? "true" : "false") +
           ",\"levels_done\":" + std::to_string(t.levels_done) + ",\"n_entries\":" + std::to_string(t.L.size());
    if (!t.complete) out += ",\"capped\":true,\"cap_cause\":" + q(t.cap_cause);
    if (t.complete) {
        if (json_bool_member(body, "order_count", false)) out += ",\"order_count\":" + std::to_string(cg::order_count(s, t));
        const double m = json_number_member(body, "best", 0);
        if (!(m >= 0 && m <= 1e4) || m != std::floor(m)) throw cg::CgError("input", "best is not a count");
        if (m > 0) {
            const auto best = cg::best_orders(s, t, static_cast<std::size_t>(m));
            out += ",\"best\":[";
            for (std::size_t i = 0; i < best.size(); ++i)
                out += std::string(i ? "," : "") + "{\"score\":" + std::to_string(best[i].first) + ",\"order\":" +
                       str_list(names_of(s, best[i].second)) + "}";
            out += "]";
        }
        if (!checks.empty()) {
            out += ",\"check_orders\":[";
            for (std::size_t i = 0; i < checks.size(); ++i) {
                std::string reason;
                const int k = cg::check_order(s, t, checks[i], &reason);
                out += std::string(i ? "," : "") + "{\"order\":" + str_list(check_names[i]) + ",\"ok\":" + (k == 0 ? "true" : "false");
                if (k != 0) out += ",\"fail_step\":" + std::to_string(k) + ",\"reason\":" + q(reason);
                out += "}";
            }
            out += "]";
        }
    }
    if (!entries.empty()) {
        // the entries that exist, complete table or not, in the order of their masks
        std::vector<std::uint32_t> masks;
        for (const auto& kv : t.L) masks.push_back(kv.first);
        std::sort(masks.begin(), masks.end());
        out += ",\"entries\":[";
        bool first = true;
        for (std::uint32_t mask : masks) {
            const cg::Graph& g = t.L.at(mask);
            std::vector<std::string> sub;
            for (std::size_t k = 0; k < vars.size(); ++k)
                if (mask & (std::uint32_t(1) << k)) sub.push_back(s.var_name(vars[k]));
            out += std::string(first ? "" : ",") + "{\"subset\":" + str_list(sub);
            first = false;
            if (entries == "fingerprints") out += ",\"fp\":" + fp_json(s.fingerprint(g));
            else out += ",\"polys\":" + sorted_poly_list(s, g.S) + ",\"n_pairs\":" + std::to_string(g.C.size());
            out += "}";
        }
        out += "]";
    }
    return out + "}";
}

std::string do_search(const Common& c, const std::string& body, double cap_override) {
    cg::CgSession s(c.xvars, c.coeff_vars);
    configure(s, c, body, cap_override);
    const std::vector<int> vars = read_vars(s, c, body);
    const double mo = json_number_member(body, "max_orders", 1);
    if (!(mo >= 0 && mo <= 1e9) || mo != std::floor(mo)) throw cg::CgError("input", "max_orders is not a count");
    const cg::SearchResult r = cg::run_search(s, c.polys, vars, c.rule, static_cast<std::size_t>(mo));
    std::string out = head(c, &s, r.seconds);
    out += ",\"vars\":" + str_list(names_of(s, vars)) + ",\"max_orders\":" + std::to_string(static_cast<std::size_t>(mo));
    out += ",\"orders\":[";
    for (std::size_t i = 0; i < r.orders.size(); ++i)
        out += std::string(i ? "," : "") + "{\"order\":" + str_list(names_of(s, r.orders[i].order)) + ",\"seconds\":" +
               num(r.orders[i].seconds) + ",\"score\":" + std::to_string(r.orders[i].score) + "}";
    out += "],\"steps\":" + std::to_string(r.steps) + ",\"dead_ends\":" + std::to_string(r.dead_ends) +
           ",\"states_visited\":" + std::to_string(r.states_visited) + ",\"exhausted\":" + (r.exhausted ? "true" : "false") +
           ",\"capped\":" + (r.capped ? "true" : "false");
    if (r.capped) out += ",\"cap_cause\":" + q(r.cap_cause);
    return out + "}";
}

std::string do_step(const Common& c, const std::string& body, double cap_override) {
    cg::CgSession s(c.xvars, c.coeff_vars);
    configure(s, c, body, cap_override);
    cg::Graph g;
    if (json_member_present(body, "compat")) {
        g = s.raw_graph(c.polys, int_pairs(body, "compat"));
    } else {
        const std::vector<cg::Id> ids = s.raw_ids(c.polys);
        std::vector<std::pair<int, int>> all;
        for (std::size_t i = 0; i < ids.size(); ++i)
            for (std::size_t j = i + 1; j < ids.size(); ++j) all.emplace_back(static_cast<int>(i), static_cast<int>(j));
        g = s.raw_graph(c.polys, all);
    }
    const std::string pivot_name = json_str_field(body, "pivot");
    const int pivot = s.var_index(pivot_name);
    if (pivot < 0) throw cg::CgError("input", "the pivot " + pivot_name + " is not a variable of the request");
    std::vector<cg::Id> bound;
    const bool have_bound = json_member_present(body, "bound");
    if (have_bound) {
        bound = s.raw_ids(json_str_array(body, "bound"));
        std::sort(bound.begin(), bound.end());
        bound.erase(std::unique(bound.begin(), bound.end()), bound.end());
    }
    const auto t0 = std::chrono::steady_clock::now();
    cg::Graph out_g;
    std::vector<cg::Id> nonlinear;
    bool ok = false, capped = false;
    std::string cause;
    try {
        ok = s.step(g, pivot, c.rule, have_bound ? &bound : nullptr, out_g, &nonlinear);
    } catch (const cg::CgCapped& cap) {
        capped = true;
        cause = cap.cause;
    }
    const double sec = std::chrono::duration<double>(std::chrono::steady_clock::now() - t0).count();
    std::string out = head(c, &s, sec);
    out += ",\"pivot\":" + q(pivot_name);
    if (capped) return out + ",\"status\":\"capped\",\"capped\":true,\"cap_cause\":" + q(cause) + "}";
    if (!ok) return out + ",\"status\":\"nonlinear\",\"nonlinear\":" + sorted_poly_list(s, nonlinear) + "}";
    out += ",\"status\":\"ok\",\"vertices\":" + sorted_poly_list(s, out_g.S) + ",\"pairs\":" + sorted_pair_list(s, out_g.C);
    if (s.has_points()) out += ",\"fp\":" + fp_json(s.fingerprint(out_g));
    return out + "}";
}

// cg_canon: the normal forms of the polynomials, in the order of the input (for tests that
// compare with polynomials from another program).
std::string do_canon(const Common& c) {
    cg::CgSession s(c.xvars, c.coeff_vars);
    const std::vector<cg::Id> ids = s.raw_ids(c.polys);
    std::vector<std::string> v;
    for (cg::Id i : ids) v.push_back(s.poly_string(i));
    return head(c, &s, 0) + ",\"polys\":" + str_list(v) + "}";
}

// cap_override: the time that is left of a batch (<= 0: none)
std::string run_one(const std::string& body, double cap_override) {
    std::string op, id;
    try {
        op = json_str_field(body, "op");
        id = json_str_field(body, "id");
    } catch (const std::exception& e) {
        return error_line(op, id, "parse", e.what());
    }
    try {
        const Common c = read_common(body);
        if (op == "cg_path") return do_path(c, body, cap_override);
        if (op == "cg_table") return do_table(c, body, cap_override);
        if (op == "cg_search") return do_search(c, body, cap_override);
        if (op == "cg_step") return do_step(c, body, cap_override);
        if (op == "cg_canon") return do_canon(c);
        return error_line(op, id, "input", "unknown operation " + op);
    } catch (const cg::CgError& e) {
        return error_line(op, id, e.kind, e.what());
    } catch (const cg::CgCapped& e) {
        // a cap outside the drivers (while the request was set up)
        return error_line(op, id, "capped", e.what());
    } catch (const std::exception& e) {
        return error_line(op, id, "failed", e.what());
    } catch (...) {
        return error_line(op, id, "failed", "unknown failure");
    }
}

}  // namespace

std::string cg_request(const std::string& body) { return run_one(body, 0); }

namespace {

// The watchdog of a batch.  The module tests its limits between FLINT calls, and one call
// cannot be interrupted.  A request that is still running `margin` seconds after its limit
// is therefore ended with the process: the watchdog writes a line for it, with the
// error_kind "overrun", and calls _exit(98).  The caller has the lines of the finished
// requests, knows which request overran, and can send the others again.
class Watchdog {
public:
    Watchdog(std::FILE* out, double margin) : out_(out), margin_(margin > 0 ? margin : 0) {}

    // limit: seconds of the request that starts now (<= 0: none)
    void begin(const std::string& op, const std::string& id, double limit) {
        std::lock_guard<std::mutex> hold(mutex_);
        op_ = op;
        id_ = id;
        const bool arm = limit > 0 && limit < 1e9;
        end_ms_ = arm ? now_ms() + static_cast<long long>((limit + margin_) * 1000.0) : kNever;
        if (arm && !started_) {
            started_ = true;
            std::thread([this]() { watch(); }).detach();
        }
    }
    // Writes the line of the current request, unless the watchdog has taken over (then the
    // process ends while this thread waits for the lock).
    void finish(const std::string& line) {
        std::lock_guard<std::mutex> hold(mutex_);
        std::fprintf(out_, "%s\n", line.c_str());
        std::fflush(out_);
        end_ms_ = kNever;   // after the line is out: a write that blocks is ended as well
    }

private:
    void watch() {
        for (;;) {
            std::this_thread::sleep_for(std::chrono::milliseconds(50));
            if (now_ms() < end_ms_) continue;
            // The main thread holds the lock only while it writes a line.  If it still holds
            // it after a second, nobody reads the output, and there is no line to write.
            for (int k = 0; k < 20; ++k) {
                if (mutex_.try_lock()) {
                    if (now_ms() >= end_ms_) {
                        std::fprintf(out_, "%s\n", error_line(op_, id_, "overrun", "the request ran past its time limit inside one computation").c_str());
                        std::fflush(out_);
                        _exit(98);
                    }
                    mutex_.unlock();   // the request finished in the meantime
                    break;
                }
                if (k == 19) _exit(98);
                std::this_thread::sleep_for(std::chrono::milliseconds(50));
            }
        }
    }
    std::FILE* out_;
    double margin_;
    std::mutex mutex_;
    std::string op_, id_;
    bool started_ = false;
    static constexpr long long kNever = std::numeric_limits<long long>::max();
    std::atomic<long long> end_ms_{kNever};
    static long long now_ms() {
        return std::chrono::duration_cast<std::chrono::milliseconds>(std::chrono::steady_clock::now().time_since_epoch()).count();
    }
};

}  // namespace

int cg_batch(const std::string& body, std::FILE* out) {
    std::vector<std::string> requests;
    double total = 0, margin = 5;
    try {
        if (!json_member_present(body, "requests")) throw std::runtime_error("the batch has no requests");
        requests = json_subvalues(json_array_interior(body, "requests"));
        total = json_number_member(body, "total_cap_s", 0);
        margin = json_number_member(body, "kill_margin_s", 5);
        if (total < 0 || margin < 0) throw std::runtime_error("a limit of the batch is negative");
        margin = std::min(margin, 1e6);
    } catch (const std::exception& e) {
        std::fprintf(out, "%s\n", error_line("cg_batch", "", "parse", e.what()).c_str());
        std::fflush(out);
        return 2;
    }
    const auto t0 = std::chrono::steady_clock::now();
    // never destroyed: its thread may still sleep when this function returns
    Watchdog& dog = *new Watchdog(out, margin);
    for (const auto& req : requests) {
        std::string op, id;
        double own = 0;
        try {
            op = json_str_field(req, "op");
            id = json_str_field(req, "id");
            own = json_number_member(req, "time_cap_s", 0);
        } catch (const std::exception&) {
            // run_one reports it
        }
        double left = 0;
        if (total > 0) {
            left = total - std::chrono::duration<double>(std::chrono::steady_clock::now() - t0).count();
            // no time is left: the request still gets its line, with a deadline that has
            // passed, so that its response is a capped one in the form of its operation
            if (left <= 0) left = 1e-9;
        }
        double limit = own > 0 ? own : 0;
        if (left > 0 && (limit <= 0 || left < limit)) limit = left;
        dog.begin(op, id, limit);
        dog.finish(run_one(req, left));
    }
    std::fprintf(out, "{\"done\":%zu,\"of\":%zu,\"schema\":%d,\"hf_version\":\"%s\"}\n", requests.size(), requests.size(), kCgSchema,
                 HF_VERSION_STRING);
    std::fflush(out);
    return 0;
}

}  // namespace handlers
}  // namespace hyperflint
