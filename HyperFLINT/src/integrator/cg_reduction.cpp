// cg_reduction.cpp
//
// The compatibility-graph reduction.  See cg_reduction.hpp for the conventions and for
// the correspondence with the functions stCG... of SubTropica.wl (commit 4b924bdcb).  The
// comments of CgSession::step quote the Mathematica statements that each block ports.

#include "hyperflint/integrator/cg_reduction.hpp"

#include <algorithm>
#include <cstdlib>
#include <cstring>
#include <functional>
#include <iterator>
#include <set>

#include <flint/fmpz_mpoly_factor.h>
#include <flint/fmpz_vec.h>

namespace hyperflint {
namespace cg {

namespace {

const std::uint64_t kP = (std::uint64_t(1) << 61) - 1;   // prime 2^61 - 1

inline std::uint64_t mulmod(std::uint64_t a, std::uint64_t b) {
    return static_cast<std::uint64_t>((static_cast<unsigned __int128>(a) * b) % kP);
}
inline std::uint64_t addmod(std::uint64_t a, std::uint64_t b) {
    std::uint64_t s = a + b;   // a, b < 2^61: no overflow
    return s >= kP ? s - kP : s;
}

template <class T>
void sort_unique(std::vector<T>& v) {
    std::sort(v.begin(), v.end());
    v.erase(std::unique(v.begin(), v.end()), v.end());
}

template <class T>
std::vector<T> set_and(const std::vector<T>& a, const std::vector<T>& b) {
    std::vector<T> out;
    std::set_intersection(a.begin(), a.end(), b.begin(), b.end(), std::back_inserter(out));
    return out;
}

template <class T>
std::vector<T> set_or(const std::vector<T>& a, const std::vector<T>& b) {
    std::vector<T> out;
    std::set_union(a.begin(), a.end(), b.begin(), b.end(), std::back_inserter(out));
    return out;
}

inline double seconds_since(std::chrono::steady_clock::time_point t0) {
    return std::chrono::duration<double>(std::chrono::steady_clock::now() - t0).count();
}

// codes of all two-element subsets of the sorted list A
template <class Out>
void add_within(const std::vector<Id>& A, Out& out) {
    for (std::size_t i = 0; i < A.size(); ++i)
        for (std::size_t j = i + 1; j < A.size(); ++j) out.push_back(edge_code(A[i], A[j]));
}

// codes of the edges {a, b}, a in A, b in B, a != b
template <class Out>
void add_cart(const std::vector<Id>& A, const std::vector<Id>& B, Out& out) {
    for (Id a : A)
        for (Id b : B)
            if (a != b) out.push_back(edge_code(a, b));
}

// The list of the new edges of a step.  The clauses of a step produce the same edge many
// times and make no FLINT call, so this list is where a step can take time and memory
// without a limit test.  It tests the limits of the session every 2^16 edges, removes
// duplicates whenever it has doubled, and counts its memory.
class EdgeSink {
public:
    // base: transient bytes of the step beside this list
    explicit EdgeSink(CgSession& s, std::size_t base = 0) : s_(s), base_(base) {}
    ~EdgeSink() { s_.set_transient_bytes(0); }
    EdgeSink(const EdgeSink&) = delete;
    EdgeSink& operator=(const EdgeSink&) = delete;
    void push_back(Edge e) {
        v_.push_back(e);
        if ((++n_ & 0xFFFF) == 0) {
            if (v_.size() >= next_) {
                sort_unique(v_);
                next_ = std::max<std::size_t>(std::size_t(1) << 20, 2 * v_.size());
            }
            s_.set_transient_bytes(base_ + v_.capacity() * sizeof(Edge));
            s_.check_limits();
        }
    }
    std::vector<Edge> take() {
        sort_unique(v_);
        s_.set_transient_bytes(0);
        return std::move(v_);
    }

private:
    CgSession& s_;
    std::size_t base_;
    std::vector<Edge> v_;
    std::uint64_t n_ = 0;
    std::size_t next_ = std::size_t(1) << 20;
};

// a letter, then letters, digits and underscores, then optionally an index such as [1] or [1,2]
bool plain_name(const std::string& n) {
    auto letter = [](char c) { return (c >= 'a' && c <= 'z') || (c >= 'A' && c <= 'Z'); };
    auto digit = [](char c) { return c >= '0' && c <= '9'; };
    if (n.empty() || !letter(n[0])) return false;
    std::size_t i = 1;
    while (i < n.size() && (letter(n[i]) || digit(n[i]) || n[i] == '_')) ++i;
    if (i == n.size()) return true;
    if (n[i] != '[' || n.back() != ']') return false;
    bool need = true;
    for (++i; i + 1 < n.size(); ++i) {
        if (digit(n[i])) need = false;
        else if (n[i] == ',' && !need) need = true;
        else return false;
    }
    return !need;
}

// the beginning of a text for an error message, in ASCII (a cut inside a longer character
// would make the message invalid)
std::string quoted(const std::string& text) {
    std::string out = text.substr(0, 200);
    for (char& c : out)
        if (static_cast<unsigned char>(c) > 0x7e) c = '?';
    return out;
}

std::uint64_t parse_u64_mod(const std::string& text) {
    fmpz_t z;
    fmpz_init(z);
    if (text.empty() || fmpz_set_str(z, text.c_str(), 10) != 0) {
        fmpz_clear(z);
        throw CgError("input", "a point is not a decimal integer: " + text);
    }
    std::uint64_t r = fmpz_fdiv_ui(z, kP);
    fmpz_clear(z);
    return r;
}

}  // namespace

// ---------------------------------------------------------------------------------------
// Session
// ---------------------------------------------------------------------------------------

CgSession::CgSession(const std::vector<std::string>& xvars, const std::vector<std::string>& coeff_vars)
    : ids_(PolyLess{nullptr}) {
    names_ = xvars;
    names_.insert(names_.end(), coeff_vars.begin(), coeff_vars.end());
    n_x_ = static_cast<int>(xvars.size());
    if (xvars.empty()) throw CgError("input", "no integration variables");
    if (names_.size() > 255) throw CgError("input", "more than 255 variables");
    {
        std::set<std::string> seen;
        for (const auto& n : names_) {
            if (n.empty()) throw CgError("input", "an empty variable name");
            // FLINT's parser takes the longest name that matches at each position, so a name
            // such as "x-1" or "2" would change the meaning of a polynomial
            if (!plain_name(n)) throw CgError("input", "a variable name is not a letter followed by letters, digits, underscores and an integer index");
            if (!seen.insert(n).second) throw CgError("input", "the variable " + n + " is named twice");
        }
    }
    for (const auto& n : names_) cnames_.push_back(n.c_str());
    fmpq_mpoly_ctx_init(qctx_, static_cast<slong>(names_.size()), ORD_LEX);
    ids_ = std::map<const fmpz_mpoly_struct*, Id, PolyLess>(PolyLess{qctx_->zctx});
    polys_.push_back(nullptr);        // ids start at 1
    irreducible_.push_back(0);
}

CgSession::~CgSession() {
    for (auto* p : polys_)
        if (p) free_poly(p);
    for (auto& kv : coef_cache_) {
        if (kv.second.lead) free_poly(kv.second.lead);
        if (kv.second.cons) free_poly(kv.second.cons);
    }
    for (auto& kv : det_cache_)
        if (kv.second) free_poly(kv.second);
    if (a1_) _fmpz_vec_clear(a1_, static_cast<slong>(names_.size()));
    if (a2_) _fmpz_vec_clear(a2_, static_cast<slong>(names_.size()));
    fmpq_mpoly_ctx_clear(qctx_);
}

fmpz_mpoly_struct* CgSession::new_poly() {
    auto* p = static_cast<fmpz_mpoly_struct*>(flint_malloc(sizeof(fmpz_mpoly_struct)));
    fmpz_mpoly_init(p, zc());
    return p;
}

void CgSession::free_poly(fmpz_mpoly_struct* p) {
    fmpz_mpoly_clear(p, zc());
    flint_free(p);
}

void CgSession::set_deadline_seconds(double seconds_from_now) {
    // more than about 30 years is no limit (and would overflow the clock)
    if (seconds_from_now <= 0 || seconds_from_now > 1e9) {
        have_deadline_ = false;
        return;
    }
    have_deadline_ = true;
    deadline_ = std::chrono::steady_clock::now() +
                std::chrono::duration_cast<std::chrono::steady_clock::duration>(
                    std::chrono::duration<double>(seconds_from_now));
}

void CgSession::clear_deadline() { have_deadline_ = false; }

void CgSession::set_memory_limit_mb(double mb) {
    // a positive limit is never rounded to "none", and more than 2^40 MB is no limit
    memory_limit_ = (mb > 0 && mb < 1099511627776.0)
                        ? std::max<std::size_t>(1, static_cast<std::size_t>(mb * 1024.0 * 1024.0)) : 0;
}

void CgSession::check_limits() {
    if (have_deadline_ && std::chrono::steady_clock::now() >= deadline_) throw CgCapped("time");
    if (memory_limit_ && bytes_ + transient_bytes_ + live_bytes_ > memory_limit_) throw CgCapped("memory");
}

void CgSession::set_skip_clauses(const std::vector<std::string>& names) {
    skip_within_ = skip_zero_inf_ = skip_zero_zero_ = skip_inf_inf_ = false;
    skip_res_coef_ = skip_triangle_ = skip_const_res_ = false;
    for (const auto& n : names) {
        if (n == "within") skip_within_ = true;
        else if (n == "zeroInf") skip_zero_inf_ = true;
        else if (n == "zeroZero") skip_zero_zero_ = true;
        else if (n == "infInf") skip_inf_inf_ = true;
        else if (n == "resCoef") skip_res_coef_ = true;
        else if (n == "triangle") skip_triangle_ = true;
        else if (n == "constRes") skip_const_res_ = true;
        else throw CgError("input", "unknown clause " + n);
    }
    skip_names_ = names;
}

void CgSession::set_points(const std::vector<std::string>& names, const std::vector<std::string>& a1,
                           const std::vector<std::string>& a2, const std::vector<std::string>& r) {
    if (names.size() != a1.size() || names.size() != a2.size() || r.size() != 4)
        throw CgError("input", "the points are malformed");
    const slong n = static_cast<slong>(names_.size());
    if (!a1_) a1_ = _fmpz_vec_init(n);
    if (!a2_) a2_ = _fmpz_vec_init(n);
    std::vector<char> have(names_.size(), 0);
    for (std::size_t k = 0; k < names.size(); ++k) {
        int v = var_index(names[k]);
        if (v < 0) continue;   // a point of a symbol that this request does not have
        if (fmpz_set_str(a1_ + v, a1[k].c_str(), 10) != 0 || fmpz_set_str(a2_ + v, a2[k].c_str(), 10) != 0)
            throw CgError("input", "a point of " + names[k] + " is not a decimal integer");
        have[static_cast<std::size_t>(v)] = 1;
    }
    for (std::size_t v = 0; v < names_.size(); ++v)
        if (!have[v]) throw CgError("input", "the symbol " + names_[v] + " has no point");
    for (int k = 0; k < 4; ++k) r_[k] = parse_u64_mod(r[static_cast<std::size_t>(k)]);
    have_points_ = true;
    code_cache_.clear();
}

int CgSession::var_index(const std::string& name) const {
    for (std::size_t i = 0; i < names_.size(); ++i)
        if (names_[i] == name) return static_cast<int>(i);
    return -1;
}

std::string CgSession::poly_string(Id id) const {
    char* s = fmpz_mpoly_get_str_pretty(polys_.at(id), const_cast<const char**>(cnames_.data()), zc());
    std::string out(s);
    flint_free(s);
    return out;
}

std::size_t CgSession::n_terms(Id id) const {
    return static_cast<std::size_t>(fmpz_mpoly_length(polys_.at(id), zc()));
}

std::size_t CgSession::max_terms(const std::vector<Id>& S) const {
    std::size_t m = 0;
    for (Id f : S) m = std::max(m, n_terms(f));
    return m;
}

long CgSession::degree(Id id, int var) { return coef(id, var).deg; }

long CgSession::max_degree(const std::vector<Id>& S, int var) {
    long m = -1;
    for (Id f : S) m = std::max(m, coef(f, var).deg);
    return m;
}

std::size_t CgSession::count_dependent(const std::vector<Id>& S, int var) {
    std::size_t c = 0;
    for (Id f : S)
        if (coef(f, var).deg > 0) ++c;
    return c;
}

std::size_t CgSession::count_nonlinear(const std::vector<Id>& S, int var) {
    std::size_t c = 0;
    for (Id f : S)
        if (coef(f, var).deg > 1) ++c;
    return c;
}

// Primitive part with a positive leading coefficient (stCGNormalize: the classes of
// proportional polynomials are the same; the representative differs at most by a sign).
void CgSession::normalize(fmpz_mpoly_struct* p) {
    if (fmpz_mpoly_is_zero(p, zc())) return;
    fmpz_t g;
    fmpz_init(g);
    _fmpz_vec_content(g, p->coeffs, p->length);
    if (!fmpz_is_one(g)) fmpz_mpoly_scalar_divexact_fmpz(p, p, g, zc());
    fmpz_clear(g);
    if (fmpz_sgn(p->coeffs + 0) < 0) fmpz_mpoly_neg(p, p, zc());
}

// Takes ownership of p, which must be in normal form.
Id CgSession::register_normal(fmpz_mpoly_struct* p, bool irreducible) {
    // the three checks at registration (plan, "Polynomials")
    bool bad = fmpz_mpoly_is_zero(p, zc()) || fmpz_mpoly_is_fmpz(p, zc()) || fmpz_mpoly_is_gen(p, -1, zc());
    if (!bad) {
        fmpz_t g;
        fmpz_init(g);
        _fmpz_vec_content(g, p->coeffs, p->length);
        bad = !fmpz_is_one(g) || fmpz_sgn(p->coeffs + 0) <= 0;
        fmpz_clear(g);
    }
    if (bad) {
        free_poly(p);
        throw CgError("input", "a polynomial to register is a constant, a single generator, or not primitive");
    }
    auto it = ids_.find(p);
    if (it != ids_.end()) {
        free_poly(p);
        if (irreducible) irreducible_[it->second] = 1;
        return it->second;
    }
    if (polys_.size() >= static_cast<std::size_t>(id_limit_)) {
        free_poly(p);
        throw CgError("id_limit", "more than 2^26 polynomials");
    }
    Id id = static_cast<Id>(polys_.size());
    polys_.push_back(p);
    irreducible_.push_back(irreducible ? 1 : 0);
    ids_.emplace(p, id);
    bytes_ += static_cast<std::size_t>(p->length) * 32 + 96;
    return id;
}

void CgSession::parse(const std::string& text, fmpz_mpoly_struct* out) {
    // FLINT ends the process on a division by zero.  A division is accepted only by a
    // decimal integer that is not zero, which is the form of a rational coefficient.
    for (std::size_t i = 0; i < text.size(); ++i) {
        if (text[i] != '/') continue;
        std::size_t k = i + 1;
        while (k < text.size() && text[k] == ' ') ++k;
        bool digit = false, nonzero = false;
        while (k < text.size() && text[k] >= '0' && text[k] <= '9') {
            digit = true;
            nonzero = nonzero || text[k] != '0';
            ++k;
        }
        while (k < text.size() && text[k] == ' ') ++k;
        if (!digit || !nonzero || (k < text.size() && text[k] == '^'))
            throw CgError("parse", "a division by something other than a nonzero integer in " + quoted(text));
    }
    fmpq_mpoly_t q;
    fmpq_mpoly_init(q, qctx_);
    int rc = fmpq_mpoly_set_str_pretty(q, text.c_str(), const_cast<const char**>(cnames_.data()), qctx_);
    if (rc != 0) {
        fmpq_mpoly_clear(q, qctx_);
        throw CgError("parse", "cannot parse the polynomial " + quoted(text));
    }
    fmpq_mpoly_reduce(q, qctx_);
    fmpz_mpoly_set(out, q->zpoly, zc());   // the primitive integer part
    fmpq_mpoly_clear(q, qctx_);
}

// stCGFactorIDs: ids of the irreducible factors, without numeric factors and without
// single generators.  Zero gives the empty list.
std::vector<Id> CgSession::factor_ids(const fmpz_mpoly_struct* expr) {
    std::vector<Id> ids;
    if (fmpz_mpoly_is_zero(expr, zc()) || fmpz_mpoly_is_fmpz(expr, zc())) return ids;
    check_limits();
    ++stats_.factor_calls;

    fmpz_mpoly_factor_t fac;
    fmpz_mpoly_factor_init(fac, zc());
    if (!fmpz_mpoly_factor(fac, expr, zc())) {
        fmpz_mpoly_factor_clear(fac, zc());
        throw CgError("factor", "FLINT could not factor a polynomial");
    }
    fmpz_mpoly_struct* prod = new_poly();
    fmpz_mpoly_struct* tmp = new_poly();
    fmpz_mpoly_one(prod, zc());
    const slong len = fmpz_mpoly_factor_length(fac, zc());
    try {
        for (slong i = 0; i < len; ++i) {
            fmpz_mpoly_struct* base = new_poly();
            fmpz_mpoly_factor_get_base(base, fac, i, zc());
            const slong e = fmpz_mpoly_factor_get_exp_si(fac, i, zc());
            normalize(base);
            if (fmpz_mpoly_is_zero(base, zc()) || fmpz_mpoly_is_fmpz(base, zc())) {   // numeric base
                free_poly(base);
                continue;
            }
            if (e <= 0) {
                free_poly(base);
                throw CgError("factor", "a factor with a non-positive exponent");
            }
            if (fmpz_mpoly_is_gen(base, -1, zc())) {     // a single generator: dropped
                fmpz_mpoly_pow_ui(tmp, base, static_cast<ulong>(e), zc());
                fmpz_mpoly_mul(prod, prod, tmp, zc());
                free_poly(base);
                continue;
            }
            if (plant_drop_factor_) {                    // unit tests: a lost factor
                plant_drop_factor_ = false;
                free_poly(base);
                continue;
            }
            Id id = register_normal(base, true);         // takes base
            ids.push_back(id);
            // the identity is checked on the stored polynomial, not on FLINT's base
            fmpz_mpoly_pow_ui(tmp, polys_[id], static_cast<ulong>(e), zc());
            fmpz_mpoly_mul(prod, prod, tmp, zc());
        }
        // factor identity: expr = (nonzero integer) * prod
        bool ok = fmpz_mpoly_divides(tmp, expr, prod, zc()) != 0 && fmpz_mpoly_is_fmpz(tmp, zc()) &&
                  !fmpz_mpoly_is_zero(tmp, zc());
        if (!ok) throw CgError("factor_identity", "the factors of a polynomial do not multiply back to it");
    } catch (...) {
        free_poly(prod);
        free_poly(tmp);
        fmpz_mpoly_factor_clear(fac, zc());
        throw;
    }
    free_poly(prod);
    free_poly(tmp);
    fmpz_mpoly_factor_clear(fac, zc());
    sort_unique(ids);
    return ids;
}

// stCGCoef: {degree in the pivot, leading coefficient, constant coefficient}
const CgSession::Coef& CgSession::coef(Id id, int var) {
    const std::uint64_t key = key2(id, var);
    auto it = coef_cache_.find(key);
    if (it != coef_cache_.end()) return it->second;
    const fmpz_mpoly_struct* p = polys_.at(id);
    Coef c;
    c.deg = static_cast<long>(fmpz_mpoly_degree_si(p, static_cast<slong>(var), zc()));
    c.lead = new_poly();
    c.cons = new_poly();
    slong vars[1] = {static_cast<slong>(var)};
    ulong exps[1] = {static_cast<ulong>(c.deg)};
    fmpz_mpoly_get_coeff_vars_ui(c.lead, p, vars, exps, 1, zc());
    exps[0] = 0;
    fmpz_mpoly_get_coeff_vars_ui(c.cons, p, vars, exps, 1, zc());
    bytes_ += static_cast<std::size_t>(c.lead->length + c.cons->length) * 32 + 64;
    return coef_cache_.emplace(key, c).first->second;
}

// stCGCoefFac: the factor sets of the leading and of the constant coefficient.  A
// polynomial without the pivot is its own leading and constant coefficient: {id} for a
// vertex known to be irreducible, and its factors for a vertex handed in unfactored.
const std::pair<std::vector<Id>, std::vector<Id>>& CgSession::coef_fac(Id id, int var) {
    const std::uint64_t key = key2(id, var);
    auto it = coef_fac_cache_.find(key);
    if (it != coef_fac_cache_.end()) return it->second;
    const Coef& c = coef(id, var);
    std::pair<std::vector<Id>, std::vector<Id>> out;
    if (c.deg == 0) {
        if (irreducible_[id]) {
            out.first = {id};
            out.second = {id};
        } else {
            out.first = factor_ids(polys_[id]);
            out.second = out.first;
        }
    } else {
        // (a reference into an unordered_map survives an insertion; the copies are for the reader)
        const fmpz_mpoly_struct* lead = c.lead;
        const fmpz_mpoly_struct* cons = c.cons;
        out.first = factor_ids(lead);
        out.second = factor_ids(cons);
    }
    bytes_ += (out.first.size() + out.second.size()) * sizeof(Id) + 48;
    return coef_fac_cache_.emplace(key, std::move(out)).first->second;
}

// stCGResExpr: the resultant in the pivot of two polynomials a x + b, c x + d of degree 1,
// a d - b c.  Fact S1: no other case occurs, and the value is not zero.
const fmpz_mpoly_struct* CgSession::determinant(Id i, Id j, int var) {
    if (i > j) std::swap(i, j);
    const std::uint64_t key = key3(i, j, var);
    auto it = det_cache_.find(key);
    if (it != det_cache_.end()) return it->second;
    check_limits();
    const Coef ci = coef(i, var);
    const Coef cj = coef(j, var);
    if (ci.deg != 1 || cj.deg != 1)
        throw CgError("s1", "a resultant of polynomials that are not both linear in the pivot");
    fmpz_mpoly_struct* d = new_poly();
    fmpz_mpoly_struct* t = new_poly();
    fmpz_mpoly_mul(d, ci.lead, cj.cons, zc());
    fmpz_mpoly_mul(t, ci.cons, cj.lead, zc());
    fmpz_mpoly_sub(d, d, t, zc());
    free_poly(t);
    if (fmpz_mpoly_is_zero(d, zc())) {
        free_poly(d);
        throw CgError("s1", "a vanishing resultant of two distinct polynomials");
    }
    bytes_ += static_cast<std::size_t>(d->length) * 32 + 64;
    det_cache_.emplace(key, d);
    return d;
}

// stCGResFac: the factors of the resultant, full factorization.
const std::vector<Id>& CgSession::res_fac(Id i, Id j, int var) {
    if (i > j) std::swap(i, j);
    const std::uint64_t key = key3(i, j, var);
    auto it = res_fac_cache_.find(key);
    if (it != res_fac_cache_.end()) return it->second;
    std::vector<Id> f = factor_ids(determinant(i, j, var));
    bytes_ += f.size() * sizeof(Id) + 48;
    return res_fac_cache_.emplace(key, std::move(f)).first->second;
}

// stCGDivisorIDs: the members of cand (sorted) that divide the resultant.  The cached full
// factorization is used when there is one.  The test is an exact division.
std::vector<Id> CgSession::divisor_ids(Id i, Id j, int var, const std::vector<Id>& cand) {
    if (i > j) std::swap(i, j);
    const std::uint64_t key = key3(i, j, var);
    auto full = res_fac_cache_.find(key);
    if (full != res_fac_cache_.end()) return set_and(full->second, cand);
    std::vector<Id> out;
    if (cand.empty()) return out;
    const fmpz_mpoly_struct* det = determinant(i, j, var);
    fmpz_mpoly_struct* q = new_poly();
    try {
        for (Id c : cand) {
            const Key4 k4{key, std::uint64_t(c)};
            auto hit = div_cache_.find(k4);
            bool divides;
            if (hit != div_cache_.end()) {
                divides = hit->second;
            } else {
                check_limits();
                ++stats_.divide_calls;
                // the candidate divides the determinant
                divides = fmpz_mpoly_divides(q, det, polys_.at(c), zc()) != 0;
                div_cache_.emplace(k4, divides);
                bytes_ += 48;
            }
            if (divides) out.push_back(c);
        }
    } catch (...) {
        free_poly(q);
        throw;
    }
    free_poly(q);
    return out;
}

Id CgSession::register_scaled_for_test(const std::string& text, long scale) {
    fmpz_mpoly_struct* p = new_poly();
    try {
        parse(text, p);
    } catch (...) {
        free_poly(p);
        throw;
    }
    fmpz_mpoly_scalar_mul_si(p, p, scale, zc());
    return register_normal(p, false);   // takes p
}

void CgSession::plant_for_test(const std::string& what) {
    if (what.empty()) plant_drop_factor_ = false;
    else if (what == "drop_factor") plant_drop_factor_ = true;
    else throw CgError("input", "unknown plant " + what);
}

Graph CgSession::initial_graph(const std::vector<std::string>& polys) {
    Graph g;
    fmpz_mpoly_struct* p = new_poly();
    try {
        for (const auto& text : polys) {
            parse(text, p);
            if (fmpz_mpoly_is_zero(p, zc())) throw CgError("input", "a zero polynomial");
            std::vector<Id> f = factor_ids(p);
            g.S.insert(g.S.end(), f.begin(), f.end());
        }
    } catch (...) {
        free_poly(p);
        throw;
    }
    free_poly(p);
    sort_unique(g.S);
    EdgeSink all(*this);
    add_within(g.S, all);
    g.C = all.take();
    bytes_ += g.S.size() * sizeof(Id) + g.C.size() * sizeof(Edge);
    return g;
}

std::vector<Id> CgSession::raw_ids(const std::vector<std::string>& polys) {
    std::vector<Id> ids;
    for (const auto& text : polys) {
        fmpz_mpoly_struct* p = new_poly();
        try {
            parse(text, p);
            normalize(p);
        } catch (...) {
            free_poly(p);
            throw;
        }
        ids.push_back(register_normal(p, false));   // takes p
    }
    return ids;
}

Graph CgSession::raw_graph(const std::vector<std::string>& polys,
                           const std::vector<std::pair<int, int>>& compat) {
    std::vector<Id> ids = raw_ids(polys);
    Graph g;
    g.S = ids;
    sort_unique(g.S);
    for (const auto& pr : compat) {
        if (pr.first < 0 || pr.second < 0 || static_cast<std::size_t>(pr.first) >= ids.size() ||
            static_cast<std::size_t>(pr.second) >= ids.size())
            throw CgError("input", "a compatible pair names a polynomial that is not in the list");
        Id a = ids[static_cast<std::size_t>(pr.first)], b = ids[static_cast<std::size_t>(pr.second)];
        if (a != b) g.C.push_back(edge_code(a, b));
    }
    sort_unique(g.C);
    return g;
}

// stCGStepID[{S, C}, x, rule, bound]
bool CgSession::step(const Graph& g, int x, Rule rule, const std::vector<Id>* bound, Graph& out,
                     std::vector<Id>* nonlinear) {
    check_limits();
    ++stats_.steps;
    const std::vector<Id>& S = g.S;
    const std::vector<Edge>& C = g.C;

    // deg = AssociationMap[stCGCoef[#, x][[1]] &, S]; nonlin = Select[S, deg[#] > 1 &];
    // If[nonlin =!= {}, Return[stCGFail["nonlinear", ...]]]
    std::unordered_map<Id, long> deg;
    std::vector<Id> nl;
    for (Id f : S) {
        long d = coef(f, x).deg;
        deg[f] = d;
        if (d > 1) nl.push_back(f);
    }
    if (!nl.empty()) {
        if (nonlinear) *nonlinear = nl;
        return false;
    }
    auto deg_of = [&](Id f) -> long {
        auto it = deg.find(f);
        if (it == deg.end()) throw CgError("input", "an edge with an end that is not a vertex of the graph");
        return it->second;
    };
    // restrict = If[bound === None, Identity, Intersection[#, bound] &]
    auto restrict = [&](const std::vector<Id>& v) { return bound ? set_and(v, *bound) : v; };

    // s[{infinity,f}] := irreducibles({lcoeff(f,var)},{},bound); s[{0,f}] := irreducibles({coeff(f,var,0)},{},bound)
    std::unordered_map<Id, std::vector<Id>> sInf, s0;
    for (Id f : S) {
        const std::pair<std::vector<Id>, std::vector<Id>> cf = coef_fac(f, x);
        sInf[f] = restrict(cf.first);
        s0[f] = restrict(cf.second);
    }

    // a limit test every 2^16 units of work: these loops make no FLINT call.  A visit of an
    // edge or a triangle is one unit, and the intersection of two lists as many as it reads.
    std::uint64_t work = 0;
    auto tick = [&](std::size_t units = 1) {
        work += units;
        if (work >= 0x10000) {
            work = 0;
            check_limits();
        }
    };

    // for e in C: s[e] := irreducibles({resultant(e[1],e[2],var)},{},bound) if both depend on var, else {}
    // An empty set is not stored: res_of gives the empty list for an edge without an entry.
    std::unordered_map<Edge, std::vector<Id>> sRes;
    std::size_t map_bytes = 0;
    static const std::vector<Id> kEmpty;
    auto res_of = [&](Edge e) -> const std::vector<Id>& {
        auto it = sRes.find(e);
        return it == sRes.end() ? kEmpty : it->second;
    };
    auto keep_res = [&](Edge e, std::vector<Id> v) {
        if (v.empty()) return;
        map_bytes += v.size() * sizeof(Id) + 80;
        set_transient_bytes(map_bytes);
        sRes[e] = std::move(v);
    };
    for (Edge e : C) {
        tick();
        const auto ends = edge_ends(e);
        if (deg_of(ends.first) > 0 && deg_of(ends.second) > 0)
            keep_res(e, bound ? divisor_ids(ends.first, ends.second, x, *bound)
                              : std::vector<Id>(res_fac(ends.first, ends.second, x)));
    }

    // Snew := union of all s[e]
    std::vector<Id> Snew;
    for (Id f : S) {
        Snew.insert(Snew.end(), sInf[f].begin(), sInf[f].end());
        Snew.insert(Snew.end(), s0[f].begin(), s0[f].end());
    }
    for (const auto& kv : sRes) Snew.insert(Snew.end(), kv.second.begin(), kv.second.end());
    sort_unique(Snew);

    std::vector<Edge> allP;       // all pairs of S; the rule Clique does not use them
    std::vector<Edge> notC;
    if (rule == Rule::Francis) {
        EdgeSink pairs(*this);
        add_within(S, pairs);
        allP = pairs.take();
        // for e in choose(S,2) minus C: s[e] := irreducibles({resultant},{},Snew)
        std::set_difference(allP.begin(), allP.end(), C.begin(), C.end(), std::back_inserter(notC));
        for (Edge e : notC) {
            tick();
            const auto ends = edge_ends(e);
            if (deg_of(ends.first) > 0 && deg_of(ends.second) > 0)
                keep_res(e, divisor_ids(ends.first, ends.second, x, Snew));
        }
    }
    const std::vector<Edge>& P = (rule == Rule::Francis) ? allP : C;
    std::vector<Id> zero;
    for (Id f : S)
        if (deg[f] == 0) zero.push_back(f);

    EdgeSink cnew(*this, map_bytes);
    // c := union(seq(choose(s[e],2), e in indices(s)))
    if (!skip_within_) {
        for (Id f : S) add_within(sInf[f], cnew);
        for (Id f : S) add_within(s0[f], cnew);
        for (const auto& kv : sRes) add_within(kv.second, cnew);
    }
    // c := c union seq(cartProd(s[{0,f}], s[{infinity,f}]), f in S)
    if (!skip_zero_inf_)
        for (Id f : S) add_cart(s0[f], sInf[f], cnew);
    // over e in C (Clique) or e in choose(S,2) (Francis):
    //   cartProd(s[{0,e1}], s[{0,e2}]); cartProd(s[{inf,e1}], s[{inf,e2}]);
    //   cartProd(s[e], s[{0,e1}] union s[{0,e2}] union s[{inf,e1}] union s[{inf,e2}])
    for (Edge e : P) {
        tick();
        const auto ends = edge_ends(e);
        const Id e1 = ends.first, e2 = ends.second;
        deg_of(e1);
        deg_of(e2);
        if (!skip_zero_zero_) add_cart(s0[e1], s0[e2], cnew);
        if (!skip_inf_inf_) add_cart(sInf[e1], sInf[e2], cnew);
        const std::vector<Id>& re = res_of(e);
        if (!skip_res_coef_ && !re.empty()) {
            std::vector<Id> u = set_or(set_or(s0[e1], s0[e2]), set_or(sInf[e1], sInf[e2]));
            add_cart(re, u, cnew);
        }
    }
    // triples u: cartProd(s[{u1,u2}], s[{u1,u3}]) union cartProd(s[{u2,u1}], s[{u2,u3}])
    //   union cartProd(s[{u3,u1}], s[{u3,u2}]); Clique: only triangles of C; Francis: all triples
    if (!skip_triangle_) {
        if (rule == Rule::Francis) {
            // the same edges: with the pairs inside each s[{f,g}], the complete graph on U_f
            for (Id f : S) {
                std::vector<Id> U;
                for (Id h : S) {
                    if (h == f) continue;
                    const std::vector<Id>& r = res_of(edge_code(f, h));
                    U.insert(U.end(), r.begin(), r.end());
                }
                sort_unique(U);
                add_within(U, cnew);
            }
        } else {
            // Clique: triangles i < j < k of C
            std::unordered_map<Id, std::vector<Id>> adjUp;   // first end -> second ends, sorted
            for (Edge e : C) {
                const auto ends = edge_ends(e);
                adjUp[ends.first].push_back(ends.second);
            }
            static const std::vector<Id> none;
            for (Edge e : C) {
                const auto ends = edge_ends(e);
                auto u1 = adjUp.find(ends.first), u2 = adjUp.find(ends.second);
                const std::vector<Id>& n1 = u1 == adjUp.end() ? none : u1->second;
                const std::vector<Id>& n2 = u2 == adjUp.end() ? none : u2->second;
                tick(1 + n1.size() + n2.size());   // also on a graph without triangles
                for (Id k : set_and(n1, n2)) {
                    tick();
                    const std::vector<Id>& a = res_of(e);
                    const std::vector<Id>& b = res_of(edge_code(ends.first, k));
                    const std::vector<Id>& c = res_of(edge_code(ends.second, k));
                    add_cart(a, b, cnew);
                    add_cart(a, c, cnew);
                    add_cart(b, c, cnew);
                }
            }
        }
    }
    // Correction: compatibilities between resultants and var-independent polynomials
    if (!skip_const_res_) {
        if (rule == Rule::Francis) {
            // e := union(seq(s[f], f in C)); u := var-independent members of S; cartProd(e, u)
            std::vector<Id> cres;
            for (Edge e : C) {
                const std::vector<Id>& re = res_of(e);
                cres.insert(cres.end(), re.begin(), re.end());
            }
            sort_unique(cres);
            add_cart(cres, zero, cnew);
        } else {
            // cartProd(s[e], select(f -> degree(f,var)=0 and {f,e1} in C and {f,e2} in C, S)), e in C
            for (Edge e : C) {
                const std::vector<Id>& re = res_of(e);
                if (re.empty()) continue;
                const auto ends = edge_ends(e);
                std::vector<Id> sel;
                for (Id z : zero) {
                    tick();
                    if (std::binary_search(C.begin(), C.end(), edge_code(z, ends.first)) &&
                        std::binary_search(C.begin(), C.end(), edge_code(z, ends.second)))
                        sel.push_back(z);
                }
                add_cart(re, sel, cnew);
            }
        }
    }
    out.S = std::move(Snew);
    out.C = cnew.take();
    // the drivers count the graphs that they keep
    return true;
}

// c(p) of the fingerprint: v = (p(a1) mod P, p(a2) mod P), replaced by -v mod P if that
// pair is the smaller one in lexicographic order; c = v1 + r0 v2 mod P.
std::uint64_t CgSession::poly_code(Id id) {
    auto it = code_cache_.find(id);
    if (it != code_cache_.end()) return it->second;
    if (!have_points_) throw CgError("input", "a fingerprint was requested without points");
    const slong n = static_cast<slong>(names_.size());
    std::vector<fmpz*> p1(static_cast<std::size_t>(n)), p2(static_cast<std::size_t>(n));
    for (slong i = 0; i < n; ++i) {
        p1[static_cast<std::size_t>(i)] = a1_ + i;
        p2[static_cast<std::size_t>(i)] = a2_ + i;
    }
    fmpz_t ev;
    fmpz_init(ev);
    if (!fmpz_mpoly_evaluate_all_fmpz(ev, polys_.at(id), p1.data(), zc())) {
        fmpz_clear(ev);
        throw CgError("input", "a polynomial could not be evaluated at its point");
    }
    std::uint64_t v1 = fmpz_fdiv_ui(ev, kP);
    if (!fmpz_mpoly_evaluate_all_fmpz(ev, polys_.at(id), p2.data(), zc())) {
        fmpz_clear(ev);
        throw CgError("input", "a polynomial could not be evaluated at its point");
    }
    std::uint64_t v2 = fmpz_fdiv_ui(ev, kP);
    fmpz_clear(ev);
    const std::uint64_t n1 = v1 == 0 ? 0 : kP - v1, n2 = v2 == 0 ? 0 : kP - v2;
    if (n1 < v1 || (n1 == v1 && n2 < v2)) {
        v1 = n1;
        v2 = n2;
    }
    const std::uint64_t c = addmod(v1, mulmod(r_[0], v2));
    code_cache_.emplace(id, c);
    return c;
}

Fingerprint CgSession::fingerprint(const Graph& g) {
    Fingerprint f;
    f.nv = g.S.size();
    f.ne = g.C.size();
    f.V = 1;
    f.E = 1;
    for (Id p : g.S) f.V = mulmod(f.V, addmod(r_[1], poly_code(p)));
    for (Edge e : g.C) {
        const auto ends = edge_ends(e);
        const std::uint64_t cp = poly_code(ends.first), cq = poly_code(ends.second);
        const std::uint64_t term = addmod(addmod(r_[2], addmod(cp, cq)), mulmod(r_[3], mulmod(cp, cq)));
        f.E = mulmod(f.E, term);
    }
    return f;
}

// ---------------------------------------------------------------------------------------
// The single path (stCGPathDriver with the step of stCGPath)
// ---------------------------------------------------------------------------------------

PathResult run_path(CgSession& s, const std::vector<std::string>& polys, const std::vector<int>& order,
                    Rule rule, bool fingerprints) {
    PathResult r;
    const auto t0 = std::chrono::steady_clock::now();
    const int n = static_cast<int>(order.size());
    Graph G;
    try {
        G = s.initial_graph(polys);
    } catch (const CgCapped& c) {
        r.status = "capped";
        r.cap_cause = c.cause;
        r.stop_step = 0;
        r.seconds = seconds_since(t0);
        return r;
    }
    auto make_row = [&](int k, int var, double sec) {
        PathRow row;
        row.step = k;
        row.var = var;
        row.polys = G.S.size();
        row.pairs = G.C.size();
        row.max_terms = s.max_terms(G.S);
        row.seconds = sec;
        row.linear_next = k < n ? (s.max_degree(G.S, order[static_cast<std::size_t>(k)]) <= 1 ? 1 : 0) : -1;
        if (fingerprints) {
            row.fp = s.fingerprint(G);
            row.has_fp = true;
        }
        return row;
    };
    r.rows.push_back(make_row(0, -1, seconds_since(t0)));
    r.status = "complete";
    for (int k = 1; k <= n; ++k) {
        const int x = order[static_cast<std::size_t>(k - 1)];
        if (s.max_degree(G.S, x) > 1) {
            r.status = "nonlinear";
            r.stop_step = k;
            r.stop_var = x;
            r.n_nonlinear = s.count_nonlinear(G.S, x);
            r.n_polys = G.S.size();
            break;
        }
        const auto t1 = std::chrono::steady_clock::now();
        Graph H;
        try {
            // the module tests the remaining time before the step
            try {
                s.check_limits();
            } catch (const CgCapped& c) {
                r.status = "capped";
                r.cap_cause = c.cause;
                r.cap_in_step = false;
                r.stop_step = k;
                r.stop_var = x;
                break;
            }
            if (!s.step(G, x, rule, nullptr, H))
                throw CgError("s1", "a step failed on a graph that is linear in the pivot");
        } catch (const CgCapped& c) {
            r.status = "capped";
            r.cap_cause = c.cause;
            r.cap_in_step = true;
            r.cap_step_seconds = seconds_since(t1);
            r.stop_step = k;
            r.stop_var = x;
            break;
        }
        G = std::move(H);
        s.set_live_bytes(G.S.size() * sizeof(Id) + G.C.size() * sizeof(Edge));   // the one graph that a path keeps
        r.rows.push_back(make_row(k, x, seconds_since(t1)));
    }
    r.complete = (r.status == "complete");
    if (r.complete)
        for (int k = 0; k < n; ++k) r.score += r.rows[static_cast<std::size_t>(k)].polys;
    r.graph = G;
    r.seconds = seconds_since(t0);
    return r;
}

// ---------------------------------------------------------------------------------------
// The table over subsets (stCGSubsetTable)
// ---------------------------------------------------------------------------------------

namespace {

inline int popcount32(std::uint32_t m) { return __builtin_popcount(m); }

// the entry of dad exists and is linear in the variable of position e (stCGStepLinearQ)
bool step_linear(CgSession& s, const Table& t, std::uint32_t dad, int e) {
    auto it = t.L.find(dad);
    return it != t.L.end() && s.max_degree(it->second.S, t.vars[static_cast<std::size_t>(e)]) <= 1;
}

}  // namespace

Table run_table(CgSession& s, const std::vector<std::string>& polys, const std::vector<int>& vars, Rule rule) {
    Table t;
    t.vars = vars;
    t.rule = rule;
    const int n = static_cast<int>(vars.size());
    if (n > 20) throw CgError("input", "a table over more than 20 variables");
    const auto t0 = std::chrono::steady_clock::now();
    try {
        t.L[0] = s.initial_graph(polys);
    } catch (const CgCapped& c) {
        t.cap_cause = c.cause;
        t.seconds = seconds_since(t0);
        return t;
    }
    // masks by level
    std::vector<std::vector<std::uint32_t>> level(static_cast<std::size_t>(n) + 1);
    for (std::uint32_t m = 1; m < (std::uint32_t(1) << n); ++m) level[static_cast<std::size_t>(popcount32(m))].push_back(m);
    try {
        for (int k = 1; k <= n; ++k) {
            for (std::uint32_t mask : level[static_cast<std::size_t>(k)]) {
                s.check_limits();
                // dads: pivots e with an entry for sub minus {e} that is linear in e; lowest
                // maximal degree first (-Infinity, 0, 1), as in the Maple code
                std::vector<std::pair<long, int>> dads;
                for (int e = 0; e < n; ++e) {
                    if (!(mask & (std::uint32_t(1) << e))) continue;
                    auto it = t.L.find(mask ^ (std::uint32_t(1) << e));
                    if (it == t.L.end()) continue;
                    long d = s.max_degree(it->second.S, vars[static_cast<std::size_t>(e)]);
                    if (d <= 1) dads.emplace_back(d, e);
                }
                std::stable_sort(dads.begin(), dads.end(),
                                 [](const std::pair<long, int>& a, const std::pair<long, int>& b) { return a.first < b.first; });
                Graph G;
                bool have = false;
                for (const auto& de : dads) {
                    const int e = de.second;
                    const Graph& dad = t.L.at(mask ^ (std::uint32_t(1) << e));
                    // H := _hyper_reduction_algorithm(L[vars minus {e}], e, `if`(G=0, false, G[1]))
                    Graph H;
                    const std::vector<Id> boundS = G.S;   // a copy: the bound of this step
                    if (!s.step(dad, vars[static_cast<std::size_t>(e)], rule, have ? &boundS : nullptr, H))
                        throw CgError("s1", "a step failed on a parent that is linear in the pivot");
                    // G := [G[1] intersect H[1], G[2] intersect H[2]]
                    if (have) {
                        G.S = set_and(G.S, H.S);
                        G.C = set_and(G.C, H.C);
                    } else {
                        G = std::move(H);
                        have = true;
                    }
                }
                // leave the entry unassigned if no information is available
                if (have) {
                    s.add_bytes(G.S.size() * sizeof(Id) + G.C.size() * sizeof(Edge) + 64);
                    t.L[mask] = std::move(G);
                }
            }
            t.levels_done = k;
        }
        t.complete = true;
    } catch (const CgCapped& c) {
        t.complete = false;
        t.cap_cause = c.cause;
    }
    t.seconds = seconds_since(t0);
    return t;
}

int check_order(CgSession& s, const Table& t, const std::vector<int>& order, std::string* reason) {
    const int n = static_cast<int>(t.vars.size());
    std::unordered_map<int, int> pos;
    for (int k = 0; k < n; ++k) pos[t.vars[static_cast<std::size_t>(k)]] = k;
    std::uint32_t mask = 0;
    for (std::size_t k = 0; k < order.size(); ++k) {
        auto it = t.L.find(mask);
        if (it == t.L.end()) {
            if (reason) *reason = "no_entry";
            return static_cast<int>(k) + 1;
        }
        if (s.max_degree(it->second.S, order[k]) > 1) {
            if (reason) *reason = "nonlinear";
            return static_cast<int>(k) + 1;
        }
        auto p = pos.find(order[k]);
        if (p == pos.end()) throw CgError("input", "an order with a variable that the table does not have");
        mask |= (std::uint32_t(1) << p->second);
    }
    return 0;
}

std::uint64_t order_count(CgSession& s, const Table& t) {
    const int n = static_cast<int>(t.vars.size());
    const std::uint32_t full = (n == 0) ? 0 : ((std::uint32_t(1) << n) - 1);
    std::unordered_map<std::uint32_t, std::uint64_t> memo;
    std::function<std::uint64_t(std::uint32_t)> cnt = [&](std::uint32_t mask) -> std::uint64_t {
        if (mask == 0) return 1;
        auto it = memo.find(mask);
        if (it != memo.end()) return it->second;
        std::uint64_t c = 0;
        for (int e = 0; e < n; ++e) {
            if (!(mask & (std::uint32_t(1) << e))) continue;
            const std::uint32_t dad = mask ^ (std::uint32_t(1) << e);
            if (step_linear(s, t, dad, e)) c += cnt(dad);
        }
        memo[mask] = c;
        return c;
    };
    return cnt(full);
}

std::vector<std::pair<std::uint64_t, std::vector<int>>> best_orders(CgSession& s, const Table& t, std::size_t m) {
    const int n = static_cast<int>(t.vars.size());
    const std::uint32_t full = (n == 0) ? 0 : ((std::uint32_t(1) << n) - 1);
    using Cand = std::pair<std::uint64_t, std::vector<int>>;   // {score, positions}
    std::unordered_map<std::uint32_t, std::vector<Cand>> memo;
    std::function<const std::vector<Cand>&(std::uint32_t)> best = [&](std::uint32_t mask) -> const std::vector<Cand>& {
        auto it = memo.find(mask);
        if (it != memo.end()) return it->second;
        std::vector<Cand> cands;
        if (mask == 0) {
            cands.push_back({0, {}});
        } else {
            for (int e = 0; e < n; ++e) {
                if (!(mask & (std::uint32_t(1) << e))) continue;
                const std::uint32_t dad = mask ^ (std::uint32_t(1) << e);
                if (!step_linear(s, t, dad, e)) continue;
                const std::uint64_t add = t.L.at(dad).S.size();
                const std::vector<Cand> sub = best(dad);   // a copy: the recursion can rehash memo
                for (const Cand& c : sub) {
                    Cand x = c;
                    x.first += add;
                    x.second.push_back(e);
                    cands.push_back(std::move(x));
                }
            }
            // SortBy[cands, {First, positions}]: a total order, since the position lists differ
            std::sort(cands.begin(), cands.end());
            if (cands.size() > m) cands.resize(m);
        }
        return memo.emplace(mask, std::move(cands)).first->second;
    };
    std::vector<Cand> out = best(full);
    for (Cand& c : out)
        for (int& p : c.second) p = t.vars[static_cast<std::size_t>(p)];
    return out;
}

// ---------------------------------------------------------------------------------------
// Depth-first search (stCGSearch)
// ---------------------------------------------------------------------------------------

namespace {

struct StopSearch {};

struct VisitedSet {
    // (subset, graph) with exact comparison of the graph
    std::unordered_map<std::uint64_t, std::vector<std::pair<std::uint32_t, Graph>>> buckets;
    std::uint64_t count = 0;

    static std::uint64_t hash(std::uint32_t mask, const Graph& g) {
        std::uint64_t h = 0x9E3779B97F4A7C15ULL ^ mask;
        auto mix = [&](std::uint64_t v) {
            h ^= v + 0x9E3779B97F4A7C15ULL + (h << 6) + (h >> 2);
        };
        mix(g.S.size());
        for (Id i : g.S) mix(i);
        mix(g.C.size());
        for (Edge e : g.C) mix(e);
        return h;
    }
    // true if the state was new
    bool insert(std::uint32_t mask, const Graph& g, CgSession& s) {
        auto& b = buckets[hash(mask, g)];
        for (const auto& st : b)
            if (st.first == mask && st.second == g) return false;
        b.emplace_back(mask, g);
        ++count;
        s.add_bytes(g.S.size() * sizeof(Id) + g.C.size() * sizeof(Edge) + 96);
        return true;
    }
};

}  // namespace

SearchResult run_search(CgSession& s, const std::vector<std::string>& polys, const std::vector<int>& vars,
                        Rule rule, std::size_t max_orders) {
    SearchResult r;
    const auto t0 = std::chrono::steady_clock::now();
    const int n = static_cast<int>(vars.size());
    if (n > 31) throw CgError("input", "a search over more than 31 variables");
    VisitedSet visited;
    std::vector<int> prefix;   // positions
    // rec[prefix, G]: G is the single-path graph after integrating prefix
    std::function<void(std::uint32_t, const Graph&, std::uint64_t)> rec =
        [&](std::uint32_t mask, const Graph& G, std::uint64_t score) {
            if (static_cast<int>(prefix.size()) == n) {
                SearchOrder o;
                for (int p : prefix) o.order.push_back(vars[static_cast<std::size_t>(p)]);
                o.seconds = seconds_since(t0);
                o.score = score;
                r.orders.push_back(std::move(o));
                if (max_orders && r.orders.size() >= max_orders) throw StopSearch{};
                return;
            }
            // cands = Select[Complement[vars, prefix], stCGLinearQ[G[[1]], #] &]
            std::vector<std::pair<std::size_t, int>> cands;   // {dependent polynomials, position}
            for (int e = 0; e < n; ++e) {
                if (mask & (std::uint32_t(1) << e)) continue;
                const int x = vars[static_cast<std::size_t>(e)];
                if (s.max_degree(G.S, x) <= 1) cands.emplace_back(s.count_dependent(G.S, x), e);
            }
            if (cands.empty()) {
                ++r.dead_ends;
                return;
            }
            // fewest dependent polynomials first, then the position
            std::sort(cands.begin(), cands.end());
            for (const auto& ce : cands) {
                const int e = ce.second;
                const std::uint32_t sub = mask | (std::uint32_t(1) << e);
                Graph H;
                // no reduction for the last variable: the state is keyed on the previous graph
                if (static_cast<int>(prefix.size()) == n - 1) {
                    H = G;
                } else {
                    ++r.steps;
                    if (!s.step(G, vars[static_cast<std::size_t>(e)], rule, nullptr, H))
                        throw CgError("s1", "a step failed on a graph that is linear in the pivot");
                }
                // the same graph on the same subset has the same subtree
                if (!visited.insert(sub, H, s)) continue;
                prefix.push_back(e);
                rec(sub, H, score + G.S.size());
                prefix.pop_back();
            }
        };
    try {
        Graph G0 = s.initial_graph(polys);
        rec(0, G0, 0);
        r.exhausted = true;
    } catch (const StopSearch&) {
        r.exhausted = false;
    } catch (const CgCapped& c) {
        r.exhausted = false;
        r.capped = true;
        r.cap_cause = c.cause;
    }
    r.states_visited = visited.count;
    r.seconds = seconds_since(t0);
    return r;
}

}  // namespace cg
}  // namespace hyperflint
