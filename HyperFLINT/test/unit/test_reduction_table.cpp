// find_lr_orders "table_only" mode / lr_search::reduction_table -- regression
// battery (2026-09-30; SubTropica's STCGTable reads this table).
//
// The table is the order search's own Step A (build_lr_set_table): for every
// subset S of the integration variables, the letters left after integrating
// out S, intersected over all single-pivot paths into S.  Fixture: the
// massless box in the gauge x4 = 1, U = 1+x1+x2+x3, F = s*x1*x3 + t*x2, with
// the integration variables appended to the letter list (the find_lr_orders
// contract).  Expected sets come from an independent Mathematica
// implementation of the same reduction (Resultant / Discriminant /
// FactorList, intersection over pivots; scripts/test_stcgtable.wl):
//   {x1}         -> {s, t, x2, x3, 1+x2+x3, t*x2 - s*x3*(1+x2+x3)}
//   {x1,x3}      -> {s, t, x2, 1+x2, s + 2*s*x2 + 4*t*x2 + s*x2^2}
//   {x1,x2,x3}   -> {s, t, s+t}            (the box alphabet)
// {x1,x3} carries a letter quadratic in x2, so the table covers subsets that
// no linear order reaches.
//
// Gates:
//   (1) C++ API: all 8 subsets present, no skipped paths, the three subsets
//       above equal the reference up to proportionality, and every entry is
//       free of the variables it integrated out.
//   (2) JSON: table_only returns table_polys / table with 8 rows ordered by
//       size, an inert search envelope (best_order [], score null, nolr
//       false), and no error.
//   (3) JSON: multi-group requests keep one id list per group in every row.
//   (4) JSON: conflicting or malformed mode fields are refused (table_only
//       with verify_order or emit_sings, table_complete alone, a string
//       "true"), and a table_only nested in another object selects nothing.
//   (5) No appended variables: the constant term f|_{x=0} is formed directly,
//       so {x + a} reduced in x leaves {a}.
//   (6) Fuse property (pentagon, a range of HF_LR_MAX_STEP_COST caps): a row
//       not marked loosened equals the complete (fuse-off) entry, a loosened
//       row contains it, the absent rows are counted, and some cap produces
//       loosened rows.

#include "hyperflint/bridge/handlers.hpp"
#include "hyperflint/core/poly.hpp"
#include "hyperflint/integrator/lr_search.hpp"

#include <cstdlib>
#include <iostream>
#include <regex>
#include <set>
#include <string>
#include <vector>

namespace {

int g_failures = 0;

void expect(bool cond, const std::string& msg) {
    if (!cond) { std::cerr << "  FAIL: " << msg << "\n"; ++g_failures; }
    else std::cout << "  ok: " << msg << "\n";
}

using hyperflint::Poly;
using hyperflint::PolyCtx;

std::set<std::string> canon_set(const std::vector<Poly>& polys) {
    std::set<std::string> out;
    for (const auto& p : polys) {
        const auto* c = p.ctx().raw();
        if (fmpq_mpoly_is_zero(p.raw(), c) || fmpq_mpoly_is_fmpq(p.raw(), c))
            continue;
        out.insert(p.canonical_prop_form().to_string());
    }
    return out;
}

std::set<std::string> canon_set(const PolyCtx& ctx,
                                const std::vector<std::string>& strs) {
    std::vector<Poly> ps;
    for (const auto& s : strs) ps.emplace_back(ctx, s);
    return canon_set(ps);
}

size_t count_occurrences(const std::string& hay, const std::string& needle) {
    size_t n = 0;
    for (size_t pos = hay.find(needle); pos != std::string::npos;
         pos = hay.find(needle, pos + needle.size()))
        ++n;
    return n;
}

bool resp_has_error(const std::string& resp) {
    return resp.find("\"error\"") != std::string::npos;
}

const char* kBoxGroup =
    R"~(["1+x1+x2+x3","s*x1*x3+t*x2","x1","x2","x3"])~";

std::string box_request(const std::string& extra) {
    return std::string(R"~({"op":"find_lr_orders","schema_version_min":1,"groups":[)~")
        + kBoxGroup
        + R"~(],"xvars":["x1","x2","x3"],"coeff_vars":["s","t"])~"
        + extra + "}";
}

}  // namespace

int main() {
    // Gate (1): C++ API against the independent reference.
    {
        std::cout << "[gate 1] reduction_table on the massless box\n";
        PolyCtx ctx({"x1", "x2", "x3", "s", "t"});
        std::vector<std::vector<Poly>> groups(1);
        for (const char* s : {"1+x1+x2+x3", "s*x1*x3+t*x2", "x1", "x2", "x3"})
            groups[0].emplace_back(ctx, s);
        const std::vector<size_t> xv = {ctx.index_of("x1"), ctx.index_of("x2"),
                                        ctx.index_of("x3")};
        const auto t = hyperflint::lr_search::reduction_table(groups, xv,
                                                              /*complete=*/true);
        expect(t.sets.size() == 8, "all 2^3 subsets present");
        expect(t.skipped_paths == 0, "no reduction path skipped");

        const uint64_t b1 = 1, b2 = 2, b3 = 4;
        expect(t.sets.count(b1) && canon_set(t.sets.at(b1)[0]) ==
                   canon_set(ctx, {"s", "t", "x2", "x3", "1+x2+x3",
                                   "t*x2-s*x3-s*x2*x3-s*x3^2"}),
               "{x1} matches the reference");
        expect(t.sets.count(b1 | b3) && canon_set(t.sets.at(b1 | b3)[0]) ==
                   canon_set(ctx, {"s", "t", "x2", "1+x2",
                                   "s+2*s*x2+4*t*x2+s*x2^2"}),
               "{x1,x3} matches the reference (quadratic letter in x2)");
        expect(t.sets.count(b1 | b2 | b3) &&
                   canon_set(t.sets.at(b1 | b2 | b3)[0]) ==
                   canon_set(ctx, {"s", "t", "s+t"}),
               "{x1,x2,x3} is the box alphabet {s, t, s+t}");

        bool free_of_integrated = true;
        for (const auto& kv : t.sets) {
            for (size_t b = 0; b < xv.size(); ++b) {
                if (!(kv.first & (uint64_t{1} << b))) continue;
                for (const auto& p : kv.second[0])
                    if (p.degree_in_var(xv[b]) > 0) free_of_integrated = false;
            }
        }
        expect(free_of_integrated,
               "every entry is free of the variables it integrated out");
    }

    // Gate (2): JSON shape of the table_only response.
    {
        std::cout << "[gate 2] table_only JSON response\n";
        const std::string resp = hyperflint::handlers::find_lr_orders(
            box_request(R"~(,"table_only":true)~"));
        expect(!resp_has_error(resp), "no handler error");
        expect(resp.find("\"table_polys\":[") != std::string::npos,
               "table_polys present");
        expect(resp.find("\"table_subsets\":8") != std::string::npos,
               "table_subsets == 8");
        expect(resp.find("\"table_missing\":0") != std::string::npos,
               "table_missing == 0");
        expect(resp.find("\"table_skipped_paths\":0") != std::string::npos,
               "table_skipped_paths == 0");
        expect(count_occurrences(resp, "{\"vars\":[") == 8, "8 table rows");
        expect(resp.find("{\"vars\":[],") != std::string::npos &&
                   resp.find("{\"vars\":[],") <
                       resp.find("{\"vars\":[\"x1\",\"x2\",\"x3\"]"),
               "rows ordered by size: {} before {x1,x2,x3}");
        expect(resp.find("\"best_order\":[]") != std::string::npos &&
                   resp.find("\"score\":null") != std::string::npos &&
                   resp.find("\"nolr\":false") != std::string::npos,
               "search envelope inert (best_order [], score null, nolr false)");
    }

    // Gate (3): multi-group keeps one id list per group in every row.
    {
        std::cout << "[gate 3] table_only with two groups\n";
        const std::string req =
            R"~({"op":"find_lr_orders","groups":[["x+y+1","x","y"],["x+2*y+3","x","y"]],)~"
            R"~("xvars":["x","y"],"coeff_vars":[],"table_only":true})~";
        const std::string resp = hyperflint::handlers::find_lr_orders(req);
        expect(!resp_has_error(resp), "no handler error");
        std::regex row(R"~(\{"vars":\[[^\]]*\],"groups":\[\[[0-9,]*\],\[[0-9,]*\]\]\})~");
        size_t rows = 0;
        for (auto it = std::sregex_iterator(resp.begin(), resp.end(), row);
             it != std::sregex_iterator(); ++it)
            ++rows;
        expect(rows == 4, "4 rows, each with exactly two group id lists");
    }

    // Gate (4): conflicting mode fields are refused, not silently ignored.
    {
        std::cout << "[gate 4] conflicting fields refused\n";
        expect(resp_has_error(hyperflint::handlers::find_lr_orders(box_request(
                   R"~(,"table_only":true,"verify_order":["x1","x2","x3"])~"))),
               "table_only + verify_order -> error");
        expect(resp_has_error(hyperflint::handlers::find_lr_orders(box_request(
                   R"~(,"table_only":true,"emit_sings":true)~"))),
               "table_only + emit_sings -> error");
        expect(resp_has_error(hyperflint::handlers::find_lr_orders(box_request(
                   R"~(,"table_complete":true)~"))),
               "table_complete without table_only -> error");
        expect(resp_has_error(hyperflint::handlers::find_lr_orders(box_request(
                   R"~(,"table_only":"true")~"))),
               "table_only as a string -> error");
        const std::string nested = hyperflint::handlers::find_lr_orders(box_request(
            R"~(,"metadata":{"table_only":true},"table_only":false)~"));
        expect(!resp_has_error(nested) &&
                   nested.find("\"table_polys\"") == std::string::npos &&
                   nested.find("\"best_order\":[\"") != std::string::npos,
               "nested table_only selects nothing (a search runs)");
    }

    // Gate (5): the constant term is formed without the variable letter.
    {
        std::cout << "[gate 5] {x + a} reduced in x, no variable letter\n";
        PolyCtx ctx({"x", "a"});
        std::vector<std::vector<Poly>> groups(1);
        groups[0].emplace_back(ctx, "x+a");
        const auto t = hyperflint::lr_search::reduction_table(
            groups, {ctx.index_of("x")}, /*complete=*/true);
        expect(t.sets.count(1) && canon_set(t.sets.at(1)[0]) == canon_set(ctx, {"a"}),
               "{x} -> {a}");
    }

    // Gate (6): fuse property on the pentagon.
    {
        std::cout << "[gate 6] predicted-cost fuse: loosened rows contain the complete entries\n";
        PolyCtx ctx({"y1", "y2", "y3", "y4", "s12", "s23", "s34", "s45", "s51"});
        std::vector<std::vector<Poly>> groups(1);
        for (const char* s : {"1+y1+y2+y3+y4",
                              "s12*y1*y3+s23*y2*y4+s34*y3+s45*y4*y1+s51*y2",
                              "y1", "y2", "y3", "y4"})
            groups[0].emplace_back(ctx, s);
        const std::vector<size_t> xv = {ctx.index_of("y1"), ctx.index_of("y2"),
                                        ctx.index_of("y3"), ctx.index_of("y4")};
        const auto full = hyperflint::lr_search::reduction_table(groups, xv, true);
        expect(full.sets.size() == 16 && full.skipped_paths == 0 &&
                   full.loosened.empty(),
               "complete table: 16 subsets, nothing skipped or loosened");
        bool property = true, any_loosened = false;
        for (const char* cap : {"3", "10", "30", "100", "300", "1000", "3000",
                                "10000", "100000"}) {
            setenv("HF_LR_MAX_STEP_COST", cap, 1);
            const auto t = hyperflint::lr_search::reduction_table(groups, xv, false);
            unsetenv("HF_LR_MAX_STEP_COST");
            if (!t.loosened.empty()) any_loosened = true;
            for (const auto& kv : t.sets) {
                const auto got = canon_set(kv.second[0]);
                const auto ref = canon_set(full.sets.at(kv.first)[0]);
                bool ok;
                if (t.loosened.count(kv.first)) {
                    ok = true;
                    for (const auto& r : ref) if (!got.count(r)) ok = false;
                } else {
                    ok = (got == ref);
                }
                if (!ok) {
                    property = false;
                    std::cerr << "    cap " << cap << " bits " << kv.first
                              << (t.loosened.count(kv.first) ? " (loosened)" : "")
                              << " violates the property\n";
                }
            }
            if ((t.skipped_paths == 0) != (t.sets.size() == 16 && t.loosened.empty()))
                property = false;
        }
        expect(property, "every row equals (or, if loosened, contains) the complete entry");
        expect(any_loosened, "some cap produces loosened rows (the gate exercises them)");
    }

    if (g_failures) {
        std::cerr << "\nREDUCTION-TABLE REGRESSION: " << g_failures
                  << " failure(s)\n";
        return 1;
    }
    std::cout << "\nREDUCTION-TABLE REGRESSION: all gates passed\n";
    return 0;
}
