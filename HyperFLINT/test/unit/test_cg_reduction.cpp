// test_cg_reduction.cpp -- unit tests of the compatibility-graph reduction (test U1 of the
// stage 9 plan).
//
//   1. one id for p, -p and 3p/2
//   2. x, 2x, x^2 and a kinematic symbol alone are dropped by the factorization
//   3. registration refuses a constant, a single generator and a content
//   4. the determinant of two linear polynomials is a vertex of the step
//   5. the divisor test under a bound: (2a x + 3b, 4c x + d) with the true divisor
//      a d - 6 b c, and 200 random determinants q h with coefficients up to 10^6
//   6. a factor removed after the factorization stops at the factor identity
//   7. the id limit ends the request
//   8. the three-edge graph of (1 + a)(1 + b) z + c + 1, and its two edges without the
//      clause "within"
//   9. the same output for two runs and for permuted input (path, table, search)
//  10. a deadline in the past caps a path, a table and a search without a verdict
//  11. the search on x1 + x2 returns one order (the state of the last level)
//
// Exit 0 iff all checks pass.

#include <algorithm>
#include <cstdio>
#include <random>
#include <string>
#include <vector>

#include "hyperflint/bridge/cg_handlers.hpp"
#include "hyperflint/integrator/cg_reduction.hpp"

using namespace hyperflint;

namespace {

int g_failed = 0, g_passed = 0;

void check(const std::string& label, bool ok) {
    std::printf("%s  %s\n", ok ? "PASS" : "FAIL", label.c_str());
    if (ok) ++g_passed; else ++g_failed;
}

template <class F>
std::string error_kind(F&& f) {
    try {
        f();
    } catch (const cg::CgError& e) {
        return e.kind;
    } catch (const cg::CgCapped& e) {
        return "capped:" + e.cause;
    } catch (...) {
        return "other";
    }
    return "";
}

std::vector<std::string> strings(const cg::CgSession& s, const std::vector<cg::Id>& ids) {
    std::vector<std::string> v;
    for (cg::Id i : ids) v.push_back(s.poly_string(i));
    std::sort(v.begin(), v.end());
    return v;
}

std::string random_poly(std::mt19937_64& rng, const std::vector<std::string>& vars, int terms, long cmax) {
    std::uniform_int_distribution<long> coef(1, cmax);
    std::uniform_int_distribution<int> expo(0, 2), sign(0, 1);
    std::string out;
    for (int t = 0; t < terms; ++t) {
        std::string mono = std::to_string(coef(rng));
        for (const auto& v : vars) {
            const int e = expo(rng);
            if (e == 1) mono += "*" + v;
            if (e == 2) mono += "*" + v + "^2";
        }
        out += (t == 0 ? (sign(rng) ? "-" : "") : (sign(rng) ? " - " : " + ")) + mono;
    }
    return out + " + " + std::to_string(coef(rng));   // a constant term: not a multiple of a generator
}

}  // namespace

int main() {
    const std::vector<std::string> X = {"x", "y", "z"};
    const std::vector<std::string> K = {"a", "b", "c", "d", "s"};

    // 1. one id for p, -p and 3p/2
    {
        cg::CgSession s(X, K);
        const auto ids = s.raw_ids({"x + y + 1", "-x - y - 1", "3/2*x + 3/2*y + 3/2", "x + y + 2"});
        check("1. p, -p and 3p/2 have one id, and p + 1 another", ids[0] == ids[1] && ids[1] == ids[2] && ids[3] != ids[0]);
    }

    // 2. generators and numbers are dropped by the factorization
    {
        cg::CgSession s(X, K);
        const cg::Graph g = s.initial_graph({"x", "2*x", "x^2", "s", "7", "3*x*(1 + y)", "s*(x + y)^2", "-2*(1+y)"});
        check("2. the factors of x, 2x, x^2, s, 7, 3x(1+y), s(x+y)^2, -2(1+y) are 1+y and x+y",
              strings(s, g.S) == std::vector<std::string>({"x+y", "y+1"}) && g.C.size() == 1);
    }

    // 3. registration refuses a constant, a single generator and a content
    {
        cg::CgSession s(X, K);
        check("3. a constant is refused", error_kind([&] { s.raw_ids({"5"}); }) == "input");
        check("3. a single generator is refused", error_kind([&] { s.raw_ids({"3*y"}); }) == "input");
        check("3. a polynomial with the content 2 is refused",
              error_kind([&] { s.register_scaled_for_test("x + y + 1", 2); }) == "input");
        check("3. a polynomial with a negative leading coefficient is refused",
              error_kind([&] { s.register_scaled_for_test("x + y + 1", -1); }) == "input");
        check("3. the same polynomial with the scale 1 is accepted",
              error_kind([&] { s.register_scaled_for_test("x + y + 1", 1); }).empty());
    }

    // 4. the determinant
    {
        cg::CgSession s(X, K);
        const cg::Graph g = s.raw_graph({"(1+a)*x + (1+b)", "(1+c)*x + (1+d)"}, {{0, 1}});
        cg::Graph out;
        const bool ok = s.step(g, s.var_index("x"), cg::Rule::Clique, nullptr, out);
        const auto want = s.raw_ids({"(1+a)*(1+d) - (1+b)*(1+c)", "1+a", "1+b", "1+c", "1+d"});
        std::vector<cg::Id> w = want;
        std::sort(w.begin(), w.end());
        check("4. the vertices of the step are the four coefficients and a d - b c", ok && out.S == w);
        // edges: zero-inf of each polynomial (2), zero-zero and inf-inf of the pair (2), the
        // determinant with the four coefficients (4)
        check("4. with 8 edges", out.C.size() == 8);
    }

    // 5. the divisor test under a bound
    {
        cg::CgSession s(X, K);
        const cg::Graph g = s.raw_graph({"2*a*x + 3*b", "4*c*x + d"}, {{0, 1}});
        std::vector<cg::Id> bound = s.raw_ids({"a*d - 6*b*c", "a*d + 6*b*c"});
        const cg::Id qid = bound[0];
        std::sort(bound.begin(), bound.end());
        cg::Graph out;
        const bool ok = s.step(g, s.var_index("x"), cg::Rule::Clique, &bound, out);
        check("5. (2a x + 3b, 4c x + d): the bound member a d - 6 b c divides the determinant, a d + 6 b c does not",
              ok && out.S == std::vector<cg::Id>({qid}));
    }
    {
        std::mt19937_64 rng(20261228);
        int good = 0;
        const int N = 200;
        for (int t = 0; t < N; ++t) {
            cg::CgSession s(X, K);
            const std::vector<std::string> kv = {"a", "b", "c"};
            const std::string P = random_poly(rng, kv, 3, 1000000), qp = random_poly(rng, kv, 2, 1000000),
                              h = random_poly(rng, kv, 2, 1000000), other = random_poly(rng, kv, 2, 1000000);
            // f = x + P, g = x + P + q h: the determinant is q h
            const cg::Graph g = s.raw_graph({"x + (" + P + ")", "x + (" + P + ") + (" + qp + ")*(" + h + ")"}, {{0, 1}});
            std::vector<cg::Id> bound = s.raw_ids({qp, other});
            const cg::Id qid = bound[0], oid = bound[1];
            std::sort(bound.begin(), bound.end());
            cg::Graph out;
            const bool ok = s.step(g, s.var_index("x"), cg::Rule::Clique, &bound, out);
            const bool hasq = std::binary_search(out.S.begin(), out.S.end(), qid);
            const bool haso = qid != oid && std::binary_search(out.S.begin(), out.S.end(), oid);
            if (ok && hasq && !haso) ++good;
        }
        check("5. 200 random determinants q h: the bounded test returns q and not a random other polynomial (" +
                  std::to_string(good) + " of 200)",
              good == N);
    }

    // 6. the factor identity
    {
        cg::CgSession s(X, K);
        s.plant_for_test("drop_factor");
        check("6. a factor removed after the factorization stops at the factor identity",
              error_kind([&] { s.initial_graph({"(1 + x)*(1 + y)*(x + y + s)"}); }) == "factor_identity");
        check("6. and the next factorization is complete again",
              error_kind([&] { check("6. three factors", s.initial_graph({"(1 + x)*(1 + y)*(x + y + s)"}).S.size() == 3); }).empty());
    }

    // 7. the id limit
    {
        cg::CgSession s(X, K);
        s.set_id_limit_for_test(3);   // ids 1 and 2 are allowed
        check("7. a third polynomial beyond the id limit ends the request",
              error_kind([&] { s.raw_ids({"x + 1", "x + 2", "x + 3"}); }) == "id_limit");
    }

    // 8. the fixture for the clause "within"
    {
        cg::CgSession s(X, K);
        const cg::Graph g = s.raw_graph({"(1 + a)*(1 + b)*z + c + 1"}, {});
        cg::Graph out;
        s.step(g, s.var_index("z"), cg::Rule::Clique, nullptr, out);
        check("8. (1 + a)(1 + b) z + c + 1: three vertices and three edges", out.S.size() == 3 && out.C.size() == 3);
        cg::CgSession s2(X, K);
        s2.set_skip_clauses({"within"});
        const cg::Graph g2 = s2.raw_graph({"(1 + a)*(1 + b)*z + c + 1"}, {});
        cg::Graph out2;
        s2.step(g2, s2.var_index("z"), cg::Rule::Clique, nullptr, out2);
        check("8. two edges without the clause \"within\"", out2.S.size() == 3 && out2.C.size() == 2);
        check("8. an unknown clause is refused", error_kind([&] { s2.set_skip_clauses({"withn"}); }) == "input");
    }

    // 9. the same output for two runs and for permuted input (through the bridge)
    {
        const std::string head = "\"xvars\":[\"x1\",\"x2\",\"x3\"],\"coeff_vars\":[\"s\",\"t\"],";
        const std::string p1 = "\"polys\":[\"1+x1+x2+x3\",\"s*x1*x3+t*x2\"]", p2 = "\"polys\":[\"s*x1*x3+t*x2\",\"1+x1+x2+x3\"]";
        auto strip = [](std::string r) {   // drop the times and the counters, which may differ
            for (const char* key : {"\"seconds\":", "\"stats\":"}) {
                std::size_t at;
                while ((at = r.find(key)) != std::string::npos) {
                    std::size_t end = at + std::string(key).size();
                    int depth = 0;
                    while (end < r.size() && (depth > 0 || (r[end] != ',' && r[end] != '}'))) {
                        if (r[end] == '{') ++depth;
                        if (r[end] == '}') --depth;
                        ++end;
                    }
                    r.erase(at, end - at + (end < r.size() && r[end] == ',' ? 1 : 0));
                }
            }
            return r;
        };
        const std::string tab = "{\"op\":\"cg_table\",\"id\":\"u\"," + head;
        const std::string tail = ",\"order_count\":true,\"best\":4,\"entries\":\"polys\"}";
        const std::string a = strip(handlers::cg_request(tab + p1 + tail)), b = strip(handlers::cg_request(tab + p1 + tail)),
                          c = strip(handlers::cg_request(tab + p2 + tail));
        check("9. a table: two runs give the same output", a == b && a.find("\"order_count\":") != std::string::npos);
        check("9. a table: permuted input gives the same output", a == c);
        const std::string pth = "{\"op\":\"cg_path\",\"id\":\"u\"," + head;
        const std::string ptail = ",\"order\":[\"x2\",\"x1\",\"x3\"],\"final_polys\":true}";
        check("9. a path: permuted input gives the same output",
              strip(handlers::cg_request(pth + p1 + ptail)) == strip(handlers::cg_request(pth + p2 + ptail)));
        const std::string sr = "{\"op\":\"cg_search\",\"id\":\"u\"," + head;
        check("9. a search: permuted input gives the same output",
              strip(handlers::cg_request(sr + p1 + ",\"max_orders\":0}")) == strip(handlers::cg_request(sr + p2 + ",\"max_orders\":0}")));
    }

    // 10. limits: what is capped has no verdict
    {
        const std::vector<std::string> polys = {"1+x+y+z", "s*x*z+a*y"};
        cg::CgSession s(X, K);
        s.set_deadline_seconds(1e-9);
        const cg::PathResult r = cg::run_path(s, polys, {0, 1, 2}, cg::Rule::Clique, false);
        check("10. a path with a deadline in the past is capped, not complete, and has no score",
              r.status == "capped" && !r.complete && r.score == 0 && r.cap_cause == "time");
        cg::CgSession s2(X, K);
        s2.set_deadline_seconds(1e-9);
        const cg::Table t = cg::run_table(s2, polys, {0, 1, 2}, cg::Rule::Clique);
        check("10. a table with a deadline in the past is not complete", !t.complete && t.cap_cause == "time");
        cg::CgSession s3(X, K);
        s3.set_deadline_seconds(1e-9);
        const cg::SearchResult sr = cg::run_search(s3, polys, {0, 1, 2}, cg::Rule::Clique, 1);
        check("10. a search with a deadline in the past is capped and not exhausted",
              sr.capped && !sr.exhausted && sr.orders.empty());
        cg::CgSession s4(X, K);
        s4.set_memory_limit_mb(1e-6);
        const cg::SearchResult sm = cg::run_search(s4, polys, {0, 1, 2}, cg::Rule::Clique, 1);
        check("10. a search above its memory limit is capped by memory", sm.capped && sm.cap_cause == "memory");
    }

    // 11. the state of the last level
    {
        cg::CgSession s({"x1", "x2"}, {});
        const cg::SearchResult r = cg::run_search(s, {"x1 + x2"}, {0, 1}, cg::Rule::Clique, 0);
        check("11. the search on x1 + x2 returns one order and is exhausted (two orders share the last state)",
              r.orders.size() == 1 && r.exhausted && r.orders[0].order == std::vector<int>({0, 1}) && r.states_visited == 3);
        cg::CgSession s2({"x1", "x2"}, {});
        const cg::Table t = cg::run_table(s2, {"x1 + x2"}, {0, 1}, cg::Rule::Clique);
        check("11. the table of the same input has two orders", t.complete && cg::order_count(s2, t) == 2);
    }

    // 12. a path that is not linear in its last variable stops there, and says so
    {
        cg::CgSession s({"x", "y"}, {});
        const cg::PathResult r = cg::run_path(s, {"x + y^2 + 1"}, {0, 1}, cg::Rule::Clique, false);
        check("12. x + y^2 + 1 along (x, y) stops at the last step: not complete, no score",
              r.status == "nonlinear" && !r.complete && r.stop_step == 2 && r.stop_var == 1 && r.score == 0 && r.rows.size() == 2 &&
                  r.rows[0].linear_next == 1 && r.rows[1].linear_next == 0);
        cg::CgSession s2({"x", "y"}, {});
        const cg::SearchResult q = cg::run_search(s2, {"x + y^2 + 1"}, {0, 1}, cg::Rule::Clique, 0);
        check("12. and the search on it is exhausted without an order", q.orders.empty() && q.exhausted && q.dead_ends > 0);
    }

    // 13. the bound restricts the coefficient factors as well as the resultants, and a
    //     vertex that is not linear in the pivot makes the step fail
    {
        cg::CgSession s(X, K);
        const cg::Graph g = s.raw_graph({"(1+a)*x + (1+b)", "(1+c)*x + (1+d)"}, {{0, 1}});
        std::vector<cg::Id> bound = s.raw_ids({"1+a", "1+d", "1+s"});
        std::sort(bound.begin(), bound.end());
        std::vector<cg::Id> want = s.raw_ids({"1+a", "1+d"});
        std::sort(want.begin(), want.end());
        cg::Graph out;
        const bool ok = s.step(g, s.var_index("x"), cg::Rule::Clique, &bound, out);
        check("13. a step under the bound {1+a, 1+d, 1+s} keeps 1+a and 1+d alone", ok && out.S == want);
        const cg::Graph q = s.raw_graph({"x^2 + y", "x + 1"}, {{0, 1}});
        cg::Graph untouched;
        std::vector<cg::Id> nl;
        check("13. a vertex of degree 2 in the pivot makes the step fail and is named",
              !s.step(q, s.var_index("x"), cg::Rule::Clique, nullptr, untouched, &nl) && nl.size() == 1 && untouched.S.empty());
    }

    // 14. a subset without an entry: every parent is nonlinear in the pivot
    {
        cg::CgSession s({"x", "y", "z"}, {});
        const cg::Table t = cg::run_table(s, {"x^2 + y^2 + z + 1"}, {0, 1, 2}, cg::Rule::Clique);
        std::string reason;
        const int first = cg::check_order(s, t, {0, 1, 2}, &reason);
        check("14. an order whose first variable is nonlinear fails at step 1", t.complete && first == 1 && reason == "nonlinear");
        // {x, y} has no entry, since neither x nor y can be integrated first
        check("14. {x, y} has no entry, and the table has no order", t.L.count(3) == 0 && cg::order_count(s, t) == 0 && cg::best_orders(s, t, 4).empty());
        cg::Table cut = t;
        cut.L.erase(1u << 2);   // the entry of {z}
        check("14. an order through a subset without an entry fails there, with the reason no_entry",
              cg::check_order(s, cut, {2, 0, 1}, &reason) == 2 && reason == "no_entry");
    }

    // 15. the run-time check on the resultants: a reducible vertex beside its own factor
    {
        cg::CgSession s(X, K);
        const cg::Graph g = s.raw_graph({"z + a + 1", "(1+a)*(z + a + 1)"}, {{0, 1}});
        cg::Graph out;
        check("15. a vanishing resultant stops the step with the kind s1",
              error_kind([&] { s.step(g, s.var_index("z"), cg::Rule::Clique, nullptr, out); }) == "s1");
    }

    // 16. names of variables
    {
        for (const char* bad : {"x-1", "2", "", "x y", "x^2", "(x)", "x[a]", "x[1", "x[]", "1x"})
            check(std::string("16. the name \"") + bad + "\" is refused", error_kind([&] { cg::CgSession s({bad}, {}); }) == "input");
        for (const char* good : {"x", "x12", "mm[1]", "a_b", "p[1,2]"})
            check(std::string("16. the name \"") + good + "\" is accepted", error_kind([&] { cg::CgSession s({good}, {}); }).empty());
    }

    std::printf("%d PASS, %d FAIL\n", g_passed, g_failed);
    return g_failed == 0 ? 0 : 1;
}
