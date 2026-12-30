#include "hyperflint/reduce/period_scratch.hpp"

#include "hyperflint/core/period_table.hpp"
#include "hyperflint/core/poly.hpp"
#include "hyperflint/core/rat.hpp"
#include "hyperflint/reduce/periods.hpp"
#include "hyperflint/runtime/env_flags.hpp"  // HF_FLAG_STEP_TRACE

#include <flint/fmpq.h>
#include <flint/fmpq_mpoly.h>

#include <atomic>
#include <cstdint>
#include <cstdio>
#include <cstdlib>
#include <map>
#include <memory>
#include <mutex>
#include <stdexcept>
#include <string>
#include <unordered_map>
#include <utility>
#include <vector>

namespace hyperflint {

bool period_tuples_enabled() {
    static const bool on = [] {
        const char* e = std::getenv("HF_PERIOD_TUPLES");
        const bool v = !e || e[0] != '0';
        if (v) {
            const char* sr = std::getenv("HF_USE_SCALAR_REP");
            const char* bc = std::getenv("HF_USE_BASIS_CTX");
            if ((sr && sr[0] == '1') || (bc && bc[0] == '1')) {
                std::fprintf(stderr,
                    "HF_PERIOD_TUPLES is incompatible with "
                    "HF_USE_SCALAR_REP / HF_USE_BASIS_CTX (three "
                    "representations of the mzv atoms cannot coexist); "
                    "aborting.\n");
                std::abort();
            }
        }
        return v;
    }();
    return on;
}

namespace {

// Immortal atoms-only scratch ring. Built once from the same atom list
// the wide-ctx handler would append (build_mzv_var_list with no user
// vars), so atom NAMES and reduction behavior match production exactly.
// The atom list is built and checked once per table object; the fast
// path, every later call with the same table, takes no lock (MPL program
// Q1: rebuilding the 774-name list under the mutex on every mint was a
// large share of minting and serialized the OpenMP workers).
const PolyCtx& scratch_ctx(const MzvReductionTable& table) {
    static std::mutex mu;
    static std::unique_ptr<PolyCtx> ctx;
    static std::size_t atoms_n = 0;
    static std::atomic<const MzvReductionTable*> checked{nullptr};
    if (checked.load(std::memory_order_acquire) == &table) return *ctx;
    std::lock_guard<std::mutex> lk(mu);
    if (checked.load(std::memory_order_relaxed) != &table) {
        std::vector<std::string> atoms =
            build_mzv_var_list(table, /*user_vars=*/{});
        if (!ctx) {
            atoms_n = atoms.size();
            ctx = std::make_unique<PolyCtx>(atoms);
        } else if (atoms.size() != atoms_n) {
            // Review fold A3: the singleton is keyed to the first table
            // seen; a different table would mint in a stale ring. Fail
            // loud rather than silently mis-mint.
            throw std::runtime_error(
                "period_scratch: MzvReductionTable changed after scratch "
                "ctx construction (multi-table processes unsupported)");
        }
        checked.store(&table, std::memory_order_release);
    }
    // Thread-safety note (review fold A5): concurrent mints are safe --
    // PolyCtx is immutable post-construction and concurrent-read-safe;
    // the Words reaching mint sites are per-thread deep copies, so the
    // Rat::to_string cached_str_ mutation in word_to_scratch touches
    // thread-local Letters only.
    return *ctx;
}

// The value of a constant Rat as an fmpq; false if it depends on a variable.
bool constant_value(fmpq_t out, const Rat& r) {
    if (!r.num().used_var_indices().empty() ||
        !r.den().used_var_indices().empty()) {
        return false;
    }
    const fmpq_mpoly_ctx_struct* c = r.num().ctx().raw();
    fmpq_t d;
    fmpq_init(d);
    if (fmpq_mpoly_is_zero(r.num().raw(), c)) {
        fmpq_zero(out);
    } else {
        fmpq_mpoly_get_term_coeff_fmpq(out, r.num().raw(), 0, c);
    }
    fmpq_mpoly_get_term_coeff_fmpq(d, r.den().raw(), 0, c);
    const bool ok = !fmpq_is_zero(d);
    if (ok) fmpq_div(out, out, d);
    fmpq_clear(d);
    return ok;
}

// A number as a Rat over `ctx`: the constant polynomial q over 1, which
// is exactly what Rat::parse makes of the string of q, without parsing.
Rat rat_of(const PolyCtx& ctx, const fmpq_t q) {
    Poly p = Poly::zero_of(ctx);
    fmpq_mpoly_set_fmpq(p.raw(), q, ctx.raw());
    return Rat(std::move(p));
}

// Re-express a numeric-letter Word in the scratch ctx. Site gating
// guarantees letters are constants (-2/-1/0 or numeric rationals); a
// letter that is not constant goes through the string, as before.
Word word_to_scratch(const PolyCtx& sc, const Word& w) {
    Word out;
    out.letters.reserve(w.letters.size());
    fmpq_t q;
    fmpq_init(q);
    for (const auto& l : w.letters) {
        if (constant_value(q, l)) {
            out.letters.push_back(rat_of(sc, q));
        } else {
            out.letters.push_back(Rat::parse(sc, l.to_string()));
        }
    }
    fmpq_clear(q);
    return out;
}

// A minted period as data independent of any PolyCtx: its monomials
// c * prod(atom^e), with c a number and the atoms named by PeriodTable
// ids. A hit rebuilds the SymCoef from these exactly as a miss does.
struct MintedTerm {
    fmpq_t coef;
    std::map<std::uint32_t, int> powers;
    MintedTerm() { fmpq_init(coef); }
    MintedTerm(const MintedTerm& o) : powers(o.powers) {
        fmpq_init(coef);
        fmpq_set(coef, o.coef);
    }
    MintedTerm& operator=(const MintedTerm& o) {
        fmpq_set(coef, o.coef);
        powers = o.powers;
        return *this;
    }
    ~MintedTerm() { fmpq_clear(coef); }
};
using Minted = std::vector<MintedTerm>;  // empty: the period is zero

// Per-thread memo of minted periods, keyed by the zero-one flag and the
// letters. Its entries are pure functions of the key for a fixed
// reduction table, and PeriodTable ids are never reassigned, so a hit
// equals a fresh mint. Each thread keeps its own map (no locks, no
// shared lazy caches); every map is emptied when the table changes or
// when clear_mint_period_memo() starts a new request, so that the
// in-process dylib does not accumulate the periods of every face.
std::atomic<std::uint64_t> g_mint_generation{1};
std::atomic<unsigned long long> g_mint_hits{0};
std::atomic<unsigned long long> g_mint_misses{0};

struct MintMemo {
    std::uint64_t generation = 0;
    const MzvReductionTable* table = nullptr;
    std::unordered_map<std::string, Minted> map;
};

bool mint_memo_enabled() {
    static const bool on = [] {
        const char* e = std::getenv("HF_MINT_MEMO");
        return !(e && e[0] == '0');
    }();
    return on;
}

MintMemo& mint_memo(const MzvReductionTable& table) {
    thread_local MintMemo m;
    const std::uint64_t g = g_mint_generation.load(std::memory_order_acquire);
    if (m.generation != g || m.table != &table) {
        m.map.clear();
        m.generation = g;
        m.table = &table;
    }
    return m;
}

std::string mint_key(const Word& w, bool zero_one) {
    std::string k = zero_one ? "1|" : "0|";
    for (const auto& l : w.letters) {
        k += l.to_string();
        k += ',';
    }
    return k;
}

// The SymCoef over `slim` of a minted period.
SymCoef symcoef_of(const PolyCtx& slim, const Minted& minted) {
    if (minted.empty()) return SymCoef(slim);
    std::vector<SymMonomial> ms;
    ms.reserve(minted.size());
    for (const auto& t : minted) {
        SymMonomial m{rat_of(slim, t.coef)};
        for (const auto& [id, e] : t.powers) m.period_powers[id] = e;
        ms.push_back(std::move(m));
    }
    return SymCoef::from_monomials(slim, std::move(ms));
}

// Evaluate the period of `w` in the scratch ring and decompose it.
Minted mint_fresh(const Word& w, const MzvReductionTable& table, bool zero_one) {
    const PolyCtx& sc = scratch_ctx(table);
    const Word sw = word_to_scratch(sc, w);
    const Rat period = zero_one ? zero_one_period(sc, sw, table)
                                : zero_inf_period(sc, sw, table);
    Minted out;
    if (period.is_zero()) return out;

    // Physics M4: period values have numeric denominators only.
    const Poly& den = period.den();
    if (!den.used_var_indices().empty()) {
        throw std::runtime_error(
            "mint_period_sym: non-constant denominator in period value "
            "(violates the M4 numeric-denominator invariant)");
    }

    // Decompose num = sum_t c_t * prod_j atom_j^{e_tj}: the coefficient
    // c_t / den and the atom monomial via PeriodTable ids.
    auto& pt = PeriodTable::instance();
    const fmpq_mpoly_struct* np = period.num().raw();
    fmpq_mpoly_ctx_struct* nctx = sc.raw();
    const long nterms = fmpq_mpoly_length(np, nctx);
    const long nvars = static_cast<long>(sc.vars().size());
    fmpq_t cf, dencf;
    fmpq_init(cf); fmpq_init(dencf);
    // den is a constant poly: its content as fmpq.
    fmpq_mpoly_get_term_coeff_fmpq(dencf, den.raw(), 0, nctx);
    std::vector<ulong> exps(static_cast<size_t>(nvars));
    out.reserve(static_cast<size_t>(nterms));
    for (long t = 0; t < nterms; ++t) {
        MintedTerm m;
        fmpq_mpoly_get_term_coeff_fmpq(cf, np, t, nctx);
        fmpq_div(m.coef, cf, dencf);
        fmpq_mpoly_get_term_exp_ui(exps.data(), np, t, nctx);
        for (long v = 0; v < nvars; ++v) {
            if (exps[static_cast<size_t>(v)] != 0) {
                const std::uint32_t id =
                    pt.id_for(sc.vars()[static_cast<size_t>(v)]);
                m.powers[id] = static_cast<int>(exps[static_cast<size_t>(v)]);
            }
        }
        out.push_back(std::move(m));
    }
    fmpq_clear(cf); fmpq_clear(dencf);
    return out;
}

// The memo's counts print at exit only under `HF_STEP_TRACE`, so that the
// stderr tail SubTropica attaches to a failure keeps its other content.
struct MintMemoAtExit {
    ~MintMemoAtExit() {
        if (HF_FLAG_STEP_TRACE == nullptr) return;
        std::fprintf(stderr, "hf_mint_memo: enabled=%d hits=%llu misses=%llu\n",
            mint_memo_enabled() ? 1 : 0,
            g_mint_hits.load(std::memory_order_relaxed),
            g_mint_misses.load(std::memory_order_relaxed));
        std::fflush(stderr);
    }
};
MintMemoAtExit g_mint_memo_atexit;

}  // namespace

SymCoef mint_period_sym(const PolyCtx& slim, const Word& w,
                        const MzvReductionTable& table, bool zero_one) {
    if (!mint_memo_enabled()) {
        return symcoef_of(slim, mint_fresh(w, table, zero_one));
    }
    MintMemo& memo = mint_memo(table);
    const std::string key = mint_key(w, zero_one);
    auto it = memo.map.find(key);
    if (it != memo.map.end()) {
        g_mint_hits.fetch_add(1, std::memory_order_relaxed);
        return symcoef_of(slim, it->second);
    }
    g_mint_misses.fetch_add(1, std::memory_order_relaxed);
    Minted minted = mint_fresh(w, table, zero_one);
    SymCoef out = symcoef_of(slim, minted);
    memo.map.emplace(key, std::move(minted));
    return out;
}

void clear_mint_period_memo() {
    g_mint_generation.fetch_add(1, std::memory_order_acq_rel);
}

}  // namespace hyperflint
