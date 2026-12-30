// MPL program, Phase 1 item 2: positive rational letters in the contour
// closure (reduce/break_up_contour.hpp). Exact identities only, checked as
// equalities of SymCoef values; the value checks against the benchmarks
// are the fixture runs. Direct main, exit 0 = pass. Run once with
// HF_PER_STEP_CLOSURE unset and once with it set (two ctest entries):
// contour_letter_value is the only part that depends on it.

#include "hyperflint/core/poly.hpp"
#include "hyperflint/core/rat.hpp"
#include "hyperflint/core/symcoef.hpp"
#include "hyperflint/integrator/integration_step.hpp"
#include "hyperflint/reduce/break_up_contour.hpp"
#include "hyperflint/reduce/mzv_reduce.hpp"
#include "hyperflint/reduce/period_scratch.hpp"
#include "hyperflint/reduce/periods.hpp"
#include "hyperflint/symbols/word.hpp"

#include <flint/fmpq.h>

#include <iostream>
#include <string>
#include <vector>

using namespace hyperflint;

static int g_fail = 0;
static void check(bool c, const std::string& m) {
    if (!c) { std::cerr << "FAIL: " << m << "\n"; ++g_fail; }
}

static Word word_of(const PolyCtx& ctx, const std::vector<std::string>& ls) {
    Word w;
    for (const auto& l : ls) w.letters.push_back(Rat::parse(ctx, l));
    return w;
}

static bool equal(const SymCoef& a, const SymCoef& b) { return (a - b).is_zero(); }

int main(int argc, char** argv) {
    if (argc < 2) {
        std::cerr << "usage: " << argv[0] << " MZV_REDUCTIONS_JSON\n";
        return 2;
    }
    PolyCtx ctx({"x"});
    const MzvReductionTable table = load_mzv_reductions(argv[1]);
    const SymCoef one = SymCoef::from_rat(Rat::one_of(ctx));
    auto mint = [&](const std::vector<std::string>& ls) {
        return period_tuples_enabled()
            ? mint_period_sym(ctx, word_of(ctx, ls), table, /*zero_one=*/false)
            : SymCoef::from_rat(zero_inf_period(ctx, word_of(ctx, ls), table));
    };
    const SymCoef log2 = mint({"-2"}).neg();          // Hlog(inf; -2) = -log 2
    const SymCoef log3 = SymCoef::log_factor(ctx, 3);

    // 1. Letters that are numbers.
    {
        fmpq_t v;
        fmpq_init(v);
        check(letter_number(v, Rat::parse(ctx, "1/2")) && fmpq_cmp_si(v, 0) > 0,
              "1/2 is a number");
        check(!letter_number(v, Rat::parse(ctx, "x + 1")), "x + 1 is not a number");
        check(letter_number(v, Rat::parse(ctx, "0")) && fmpq_is_zero(v), "0 is the number 0");
        check(contour_letter_value(v, Rat::parse(ctx, "2")), "2 is on the contour");
        check(!contour_letter_value(v, Rat::parse(ctx, "-1/2")), "-1/2 is not on the contour");
        check(contour_letter_value(v, Rat::parse(ctx, "1/2")) == per_step_closure_enabled(),
              "1/2 is on the contour exactly with HF_PER_STEP_CLOSURE");
        fmpq_clear(v);
    }

    // 2. -log s, log 2 as the period of the tables, odd primes as log factors.
    {
        fmpq_t s;
        fmpq_init(s);
        fmpq_set_si(s, 1, 2);
        check(equal(neg_log_number(ctx, s, table), log2), "-log(1/2) = log 2");
        fmpq_set_si(s, 6, 1);
        check(equal(neg_log_number(ctx, s, table), (log2 + log3).neg()),
              "-log 6 = -log 2 - log 3");
        fmpq_set_si(s, 9, 4);
        check(equal(neg_log_number(ctx, s, table),
                    log2.mul_rat(Rat::from_int(ctx, 2)) - log3.mul_rat(Rat::from_int(ctx, 2))),
              "-log(9/4) = 2 log 2 - 2 log 3");
        fmpq_set_si(s, 1, 1);
        check(neg_log_number(ctx, s, table).is_zero(), "-log 1 = 0");
        fmpq_clear(s);
    }

    // 3. Periods in rescaled letters.
    {
        const SymCoef z2 = mint({"0", "-1"});           // zeta(2)
        auto cp = [&](const std::vector<std::string>& ls) {
            return constant_period_sym(ctx, word_of(ctx, ls), table);
        };
        auto v = cp({"-3"});
        check(v && equal(*v, log3.neg()), "Hlog(inf; -3) = -log 3");
        v = cp({"0", "-3"});
        check(v && equal(*v, z2 + log3.mul(log3).div_rat(Rat::from_int(ctx, 2))),
              "Hlog(inf; 0, -3) = zeta(2) + log(3)^2/2");
        v = cp({"0", "-1/2"});
        check(v && equal(*v, z2 + log2.mul(log2).div_rat(Rat::from_int(ctx, 2))),
              "Hlog(inf; 0, -1/2) = zeta(2) + log(2)^2/2");
        v = cp({"-1/2", "-1"});
        check(v && equal(*v, mint({"-1", "-2"}) - log2.mul(log2).div_rat(Rat::from_int(ctx, 2))),
              "Hlog(inf; -1/2, -1) = Hlog(inf; -1, -2) - log(2)^2/2");
        v = cp({"-3", "0"});
        check(v && equal(*v, cp({"0", "-3"})->neg()),
              "trailing zero: Hlog(inf; -3, 0) = -Hlog(inf; 0, -3)");
        v = cp({"0", "-1", "-2"});
        check(v && equal(*v, mint({"0", "-1", "-2"})), "letters 0, -1, -2 mint as before");
        check(cp({}) && equal(*cp({}), one), "the empty word is 1");
        check(!cp({"-1", "-3"}), "letters -1, -3 stay a word");
        check(!cp({"0", "x"}), "a letter x stays a word");
        check(!cp({"1"}), "a positive letter is not a period here");
    }

    // 4. Constant words of a key move into the coefficient.
    {
        RegulatorSym r;
        r.push_back(RegTermSym{one, RegKey{word_of(ctx, {"0", "-1"}), word_of(ctx, {"x", "0"})}});
        r.push_back(RegTermSym{one.neg(), RegKey{word_of(ctx, {"x", "0"})}});
        RegulatorSym out = reduce_constant_words_sym(ctx, r, table);
        check(out.size() == 1 && out[0].key.size() == 1, "the two terms merge on the key [x, 0]");
        check(out.size() == 1 && equal(out[0].coef, mint({"0", "-1"}) - one),
              "the coefficient is zeta(2) - 1");
    }

    if (g_fail == 0) { std::cout << "contour_rationals: all OK\n"; return 0; }
    return 1;
}
