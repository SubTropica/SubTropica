// cg_reduction.hpp
//
// The compatibility-graph reduction of the Mathematica package (the functions stCG... of
// SubTropica.wl at commit 4b924bdcb), which is a port of the polynomial reduction with
// compatibility graphs of E. Panzer's HyperInt (Maple):
//
//   stCGStepID        ->  CgSession::step          one reduction step, rules Clique, Francis
//   stCGPathDriver    ->  run_path                 the single path along an order
//   stCGSubsetTable   ->  run_table                the table over subsets of variables
//   stCGCheckOrder    ->  check_order
//   stCGOrderCount    ->  order_count
//   stCGBestOrders    ->  best_orders
//   stCGSearch        ->  run_search               depth-first search over (subset, graph)
//
// The rule "Clique" is Definition 3.6.12 of E. Panzer's thesis (arXiv:1506.07243), the
// rule "Francis" Definition 73 of F. Brown (arXiv:0910.0114).
//
// Conventions of this module (plan: subtropica-flint-stage9-plan, draft 3):
//   - Every polynomial is an fmpz_mpoly, primitive, with a positive leading coefficient
//     in the lexicographic order of the session's variable list.  It gets an integer id at
//     its first appearance.  Registration refuses a constant, a polynomial with a content
//     and a single generator.
//   - A graph is a sorted list of ids and a sorted list of edge codes i * 2^26 + j, i < j.
//   - A reduction step fails before any resultant if a vertex has degree above 1 in the
//     pivot, and a resultant is formed only for two vertices of positive degree.  Every
//     resultant is therefore the determinant a d - b c of two linear polynomials
//     a x + b, c x + d.  For two distinct irreducible polynomials it does not vanish.
//     Both statements are checked at run time (CgError).
//   - After every factorization the module checks, on what it stored, that the input
//     equals a constant times the removed generators times the registered factors with
//     their exponents (the factor identity).  A lost factor would certify more.
//   - The divisor test under a bound is an exact division.  No prefilter at integer
//     points.
//   - All state is in the session.  The module is serial and has no process global.
//   - A limit (deadline, memory) ends the work in progress with CgCapped.  The drivers
//     return what they completed before it.

#pragma once

#include <chrono>
#include <cstdint>
#include <map>
#include <stdexcept>
#include <string>
#include <unordered_map>
#include <utility>
#include <vector>

#include <flint/flint.h>
#include <flint/fmpz.h>
#include <flint/fmpq_mpoly.h>
#include <flint/fmpz_mpoly.h>

namespace hyperflint {
namespace cg {

// A defect or an input that the module refuses: the request ends with an error.
struct CgError : std::runtime_error {
    std::string kind;   // "parse", "input", "factor", "factor_identity", "id_limit", "s1"
    CgError(const std::string& k, const std::string& msg) : std::runtime_error(msg), kind(k) {}
};

// A limit was reached: the request ends with what it completed.
struct CgCapped : std::runtime_error {
    std::string cause;  // "time", "memory"
    explicit CgCapped(const std::string& c) : std::runtime_error("capped: " + c), cause(c) {}
};

enum class Rule { Clique, Francis };

using Id = std::uint32_t;
using Edge = std::uint64_t;

constexpr int kIdBits = 26;
constexpr Id kIdLimit = (Id(1) << kIdBits);

inline Edge edge_code(Id a, Id b) {
    return a < b ? (Edge(a) << kIdBits) | Edge(b) : (Edge(b) << kIdBits) | Edge(a);
}
inline std::pair<Id, Id> edge_ends(Edge e) {
    return {Id(e >> kIdBits), Id(e & (Edge(kIdLimit) - 1))};
}

struct Graph {
    std::vector<Id> S;     // sorted, unique
    std::vector<Edge> C;   // sorted, unique
    bool operator==(const Graph& o) const { return S == o.S && C == o.C; }
};

// The four numbers by which two implementations compare a graph (plan, "What is
// compared"): numbers of vertices and edges, and two products modulo P = 2^61 - 1.
struct Fingerprint {
    std::uint64_t nv = 0, ne = 0, V = 0, E = 0;
};

class CgSession {
public:
    CgSession(const std::vector<std::string>& xvars, const std::vector<std::string>& coeff_vars);
    ~CgSession();
    CgSession(const CgSession&) = delete;
    CgSession& operator=(const CgSession&) = delete;

    // ---- limits and hooks ----
    void set_deadline_seconds(double seconds_from_now);   // <= 0 or not called: none
    void clear_deadline();
    void set_memory_limit_mb(double mb);                  // <= 0 or not called: none
    // Test hook: names of edge clauses to leave out ("within", "zeroInf", "zeroZero",
    // "infInf", "resCoef", "triangle", "constRes").  Throws CgError on an unknown name.
    void set_skip_clauses(const std::vector<std::string>& names);
    const std::vector<std::string>& skip_clauses() const { return skip_names_; }
    // Integer points for the fingerprints: for every variable of the session two points
    // (decimal strings), and four constants r0..r3.  Throws CgError if a variable has no
    // point.
    void set_points(const std::vector<std::string>& names, const std::vector<std::string>& a1,
                    const std::vector<std::string>& a2, const std::vector<std::string>& r);
    bool has_points() const { return have_points_; }

    // ---- variables ----
    int n_vars() const { return static_cast<int>(names_.size()); }
    int n_xvars() const { return n_x_; }
    int var_index(const std::string& name) const;         // -1 if unknown
    const std::string& var_name(int v) const { return names_[static_cast<size_t>(v)]; }

    // ---- polynomials ----
    std::size_t n_polys() const { return polys_.size(); }
    std::string poly_string(Id id) const;
    std::size_t n_terms(Id id) const;
    std::size_t max_terms(const std::vector<Id>& S) const;
    long degree(Id id, int var);
    // Largest degree in var over S; -1 for an empty S (the -Infinity of the module).
    long max_degree(const std::vector<Id>& S, int var);
    // Number of members of S that depend on var, and number of degree above 1.
    std::size_t count_dependent(const std::vector<Id>& S, int var);
    std::size_t count_nonlinear(const std::vector<Id>& S, int var);

    // ---- graphs ----
    // The irreducible factors of the input polynomials (numeric factors and single
    // generators dropped) with the complete graph.
    Graph initial_graph(const std::vector<std::string>& polys);
    // The input polynomials as they are (normal form, not factored) with the given pairs
    // of positions.  For tests of a single step (the module's stCGStep).
    Graph raw_graph(const std::vector<std::string>& polys,
                    const std::vector<std::pair<int, int>>& compat);
    std::vector<Id> raw_ids(const std::vector<std::string>& polys);

    // One reduction step in the variable pivot.  bound: nullptr, or a sorted list of ids
    // (an upper bound on the new vertex set).  Returns false if a vertex has degree above
    // 1 in the pivot; out is then untouched and nonlinear (if given) lists those vertices.
    bool step(const Graph& g, int pivot, Rule rule, const std::vector<Id>* bound, Graph& out,
              std::vector<Id>* nonlinear = nullptr);

    Fingerprint fingerprint(const Graph& g);

    // ---- for the unit tests only ----
    // Registers the polynomial of text multiplied by scale, without the normal form.
    // With a scale other than 1 the registration must refuse it (a content).
    Id register_scaled_for_test(const std::string& text, long scale);
    // "drop_factor": the first factor of the next factorization is left out before the
    // factor identity is checked, which must then stop the request.  "" clears it.
    void plant_for_test(const std::string& what);
    // Lowers the largest id (the limit of 2^26 cannot be reached in a test).
    void set_id_limit_for_test(Id limit) { id_limit_ = limit; }

    // ---- accounting ----
    void check_limits();                       // throws CgCapped
    void add_bytes(std::size_t n) { bytes_ += n; }
    // Bytes of a buffer that lives only during a step (the list of new edges).
    void set_transient_bytes(std::size_t n) { transient_bytes_ = n; }
    // Bytes of the one graph that a path keeps (the table and the search count with add_bytes).
    void set_live_bytes(std::size_t n) { live_bytes_ = n; }
    std::size_t bytes() const { return bytes_; }
    struct Stats {
        std::uint64_t factor_calls = 0, divide_calls = 0, steps = 0;
    };
    const Stats& stats() const { return stats_; }

private:
    struct PolyLess {
        const fmpz_mpoly_ctx_struct* ctx;
        bool operator()(const fmpz_mpoly_struct* a, const fmpz_mpoly_struct* b) const {
            return fmpz_mpoly_cmp(a, b, ctx) < 0;
        }
    };
    struct Coef {
        long deg = 0;
        fmpz_mpoly_struct* lead = nullptr;   // coefficient of pivot^deg
        fmpz_mpoly_struct* cons = nullptr;   // coefficient of pivot^0
    };
    struct Key4 {
        std::uint64_t a, b;
        bool operator==(const Key4& o) const { return a == o.a && b == o.b; }
    };
    struct Key4Hash {
        std::size_t operator()(const Key4& k) const {
            return std::hash<std::uint64_t>()(k.a) ^ (std::hash<std::uint64_t>()(k.b) * 0x9E3779B97F4A7C15ULL);
        }
    };

    fmpz_mpoly_struct* new_poly();
    void normalize(fmpz_mpoly_struct* p);              // primitive part, positive leading coefficient
    Id register_normal(fmpz_mpoly_struct* p, bool irreducible);   // takes ownership of p
    void parse(const std::string& text, fmpz_mpoly_struct* out);
    // Ids of the irreducible factors of expr, numeric factors and single generators
    // dropped.  Zero gives the empty list.  Checks the factor identity.
    std::vector<Id> factor_ids(const fmpz_mpoly_struct* expr);
    const Coef& coef(Id id, int var);
    // {factors of the leading coefficient, factors of the constant coefficient}
    const std::pair<std::vector<Id>, std::vector<Id>>& coef_fac(Id id, int var);
    const fmpz_mpoly_struct* determinant(Id i, Id j, int var);   // i < j, both of degree 1
    const std::vector<Id>& res_fac(Id i, Id j, int var);         // full factorization
    std::vector<Id> divisor_ids(Id i, Id j, int var, const std::vector<Id>& cand);
    std::uint64_t poly_code(Id id);                              // c(p) of the fingerprint

    static std::uint64_t key2(Id id, int var) { return (std::uint64_t(id) << 8) | std::uint64_t(var); }
    static std::uint64_t key3(Id i, Id j, int var) { return (edge_code(i, j) << 8) | std::uint64_t(var); }

    // The integer context is the one inside the rational context, so that a polynomial
    // parsed with rational coefficients hands over its primitive integer part.
    fmpq_mpoly_ctx_t qctx_;
    const fmpz_mpoly_ctx_struct* zc() const { return qctx_->zctx; }
    void free_poly(fmpz_mpoly_struct* p);
    std::vector<std::string> names_;
    std::vector<const char*> cnames_;
    int n_x_ = 0;

    std::vector<fmpz_mpoly_struct*> polys_;            // id -> polynomial; ids start at 1
    std::vector<char> irreducible_;                    // id -> made by a factorization
    std::map<const fmpz_mpoly_struct*, Id, PolyLess> ids_;

    std::unordered_map<std::uint64_t, Coef> coef_cache_;
    std::unordered_map<std::uint64_t, std::pair<std::vector<Id>, std::vector<Id>>> coef_fac_cache_;
    std::unordered_map<std::uint64_t, fmpz_mpoly_struct*> det_cache_;
    std::unordered_map<std::uint64_t, std::vector<Id>> res_fac_cache_;
    std::unordered_map<Key4, bool, Key4Hash> div_cache_;
    std::unordered_map<Id, std::uint64_t> code_cache_;

    bool skip_within_ = false, skip_zero_inf_ = false, skip_zero_zero_ = false, skip_inf_inf_ = false,
         skip_res_coef_ = false, skip_triangle_ = false, skip_const_res_ = false;
    std::vector<std::string> skip_names_;

    bool have_points_ = false;
    fmpz* a1_ = nullptr;
    fmpz* a2_ = nullptr;
    std::uint64_t r_[4] = {0, 0, 0, 0};

    bool plant_drop_factor_ = false;
    Id id_limit_ = kIdLimit;

    bool have_deadline_ = false;
    std::chrono::steady_clock::time_point deadline_;
    std::size_t memory_limit_ = 0;   // bytes; 0: none
    std::size_t bytes_ = 0;
    std::size_t transient_bytes_ = 0;
    std::size_t live_bytes_ = 0;
    Stats stats_;
};

// ---------------------------------------------------------------------------------------
// Drivers
// ---------------------------------------------------------------------------------------

struct PathRow {
    int step = 0;                 // 0: the graph of the inputs
    int var = -1;                 // -1 for row 0
    std::size_t polys = 0, pairs = 0, max_terms = 0;
    double seconds = 0.0;
    int linear_next = -1;         // -1: no next variable, 0: False, 1: True
    bool has_fp = false;
    Fingerprint fp;
};

struct PathResult {
    std::vector<PathRow> rows;
    std::string status;           // "complete", "nonlinear", "capped"
    bool complete = false;
    int stop_step = 0;            // the step that did not happen (nonlinear, capped)
    int stop_var = -1;
    std::size_t n_nonlinear = 0, n_polys = 0;   // at a nonlinear stop
    std::string cap_cause;
    bool cap_in_step = false;     // capped inside the step stop_step (else before it)
    double cap_step_seconds = 0.0;
    std::uint64_t score = 0;      // sum over the steps of the number of polynomials before the step
    double seconds = 0.0;
    Graph graph;                  // the last graph that was computed
};

// The single path along order (indices of variables), from the complete graph on the
// factors of polys.
PathResult run_path(CgSession& s, const std::vector<std::string>& polys, const std::vector<int>& order,
                    Rule rule, bool fingerprints);

struct Table {
    std::vector<int> vars;                              // positions: bit k <-> vars[k]
    std::unordered_map<std::uint32_t, Graph> L;         // subset mask -> entry
    Rule rule = Rule::Clique;
    bool complete = false;
    int levels_done = 0;
    std::string cap_cause;
    double seconds = 0.0;
};

// The table over the subsets of vars (at most 20 variables).
Table run_table(CgSession& s, const std::vector<std::string>& polys, const std::vector<int>& vars, Rule rule);

// stCGCheckOrder: 0 if for every k the entry of the first k - 1 variables of order exists
// and is linear in the k-th; otherwise the failing k (1-based) with reason "no_entry" or
// "nonlinear".
int check_order(CgSession& s, const Table& t, const std::vector<int>& order, std::string* reason);

// stCGOrderCount: number of orders of all variables that pass check_order.
std::uint64_t order_count(CgSession& s, const Table& t);

// stCGBestOrders: the m orders of lowest score, ties by the list of positions.
std::vector<std::pair<std::uint64_t, std::vector<int>>> best_orders(CgSession& s, const Table& t, std::size_t m);

struct SearchOrder {
    std::vector<int> order;
    double seconds = 0.0;
    std::uint64_t score = 0;
};

struct SearchResult {
    std::vector<SearchOrder> orders;    // in discovery order
    std::uint64_t steps = 0, dead_ends = 0, states_visited = 0;
    bool exhausted = false, capped = false;
    std::string cap_cause;
    double seconds = 0.0;
};

// stCGSearch.  max_orders = 0: all orders.
SearchResult run_search(CgSession& s, const std::vector<std::string>& polys, const std::vector<int>& vars,
                        Rule rule, std::size_t max_orders);

}  // namespace cg
}  // namespace hyperflint
