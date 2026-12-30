// Counter of nonlinear factors skipped by transform_word (v2, 2026-12-15).
//
// transform_word takes the poles of a letter difference from the linear
// factors of its numerator and denominator and skips a factor of degree >= 2
// in the integration variable without a message.  The skip is exact only
// along a linearly reducible order.  The `hyperflint` op now reports the
// number of skipped factors as "dropped_nonlinear_factors", so that a caller
// can tell an exact integration (count 0) from one that relied on the
// cancellation of the skipped contributions.
//
// Gates:
//   (1) a linearly reducible request reports the count 0 and its value;
//   (2) (1+y^2)/((1+x+x*y^2)*(1+y)^2), integrated x then y, meets the letter
//       1+y^2 in the second step: the count is positive.  (The engine returns
//       the value 0 for this request; the true regularized integral is
//       Int_0^oo log(1+y^2)/(1+y)^2 dy = pi/2, which the count flags.)
//   (3) the count is per request: the linearly reducible request reports 0
//       again after (2);
//   (4) with algebraic letters the quadratic factor becomes two poles and is
//       not skipped: the count is 0;
//   (5) the field is present in every successful response (see transform.hpp
//       for the caveat with the opt-in operator memo in a long-lived process).

#include "hyperflint/bridge/handlers.hpp"

#include <iostream>
#include <regex>
#include <string>

#ifndef HF_TEST_MZV_DATA
#error "HF_TEST_MZV_DATA must be defined (path to mzv_reductions.json)."
#endif
#define HF_STRINGIFY_INNER(x) #x
#define HF_STRINGIFY(x) HF_STRINGIFY_INNER(x)

namespace {

int g_pass = 0, g_fail = 0;

void gate(const std::string& label, bool ok) {
    (ok ? g_pass : g_fail)++;
    std::cout << "[hf-dropped-nonlinear] " << (ok ? "PASS " : "FAIL ") << label
              << "\n";
}

std::string request(const std::string& expr, bool algebraic_letters) {
    std::string r = "{\"op\":\"hyperflint\",\"expr\":\"" + expr
        + "\",\"vars_int\":[\"x\",\"y\"],\"vars\":[\"x\",\"y\"],"
          "\"mzv_data_path\":\"" HF_STRINGIFY(HF_TEST_MZV_DATA) "\","
          "\"check_divergences\":false";
    if (algebraic_letters) r += ",\"algebraic_letters\":true";
    return r + "}";
}

// The reported count, or -1 when the field is absent.
long dropped(const std::string& response) {
    std::smatch m;
    static const std::regex re(R"~("dropped_nonlinear_factors"\s*:\s*([0-9]+))~");
    if (!std::regex_search(response, m, re)) return -1;
    return std::stol(m[1].str());
}

}  // namespace

int main() {
    const std::string linear = "1/((1+x)*(1+x+y))";
    const std::string quadratic = "(1+y^2)/((1+x+x*y^2)*(1+y)^2)";

    const std::string r1 =
        hyperflint::handlers::hyperflint_sym(request(linear, false));
    gate("a linearly reducible request reports 0", dropped(r1) == 0);
    gate("and its value, the period with the word (0, -1)",
         r1.find("\"result\":[{\"coef\":\"1\",\"key\":[[\"0\",\"-1\"]]}]")
             != std::string::npos);

    const std::string r2 =
        hyperflint::handlers::hyperflint_sym(request(quadratic, false));
    gate("a request that meets the letter 1+y^2 reports a positive count",
         dropped(r2) > 0);

    const std::string r3 =
        hyperflint::handlers::hyperflint_sym(request(linear, false));
    gate("the count is per request", dropped(r3) == 0);

    const std::string r4 =
        hyperflint::handlers::hyperflint_sym(request(quadratic, true));
    gate("with algebraic letters the quadratic factor is not skipped",
         dropped(r4) == 0);

    gate("the field is present in every successful response",
         dropped(r1) >= 0 && dropped(r2) >= 0 && dropped(r3) >= 0
             && dropped(r4) >= 0);

    std::cout << "[hf-dropped-nonlinear] " << g_pass << " PASS / " << g_fail
              << " FAIL\n";
    return g_fail == 0 ? 0 : 1;
}
