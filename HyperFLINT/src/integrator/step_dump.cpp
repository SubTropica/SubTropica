// MPL program, Phase 1 item 5: step dumps, sharded steps and their merge.
// See include/hyperflint/integrator/step_dump.hpp for the format.

#include "hyperflint/integrator/step_dump.hpp"

#include "hyperflint/algebra/algebraic_letters.hpp"
#include "hyperflint/core/factored_rat.hpp"
#include "hyperflint/core/period_table.hpp"
#include "hyperflint/core/rat.hpp"
#include "hyperflint/core/symcoef.hpp"
#include "hyperflint/integrator/env_flags.hpp"   // HF_FLAG_STEP_DUMP
#include "hyperflint/reduce/zero_one_atoms.hpp"

#include <atomic>
#include <cstdint>
#include <cstdio>
#include <filesystem>
#include <fstream>
#include <algorithm>
#include <map>
#include <set>
#include <sstream>
#include <stdexcept>
#include <utility>

#include <unistd.h>   // getpid

#ifndef HF_VERSION_STRING
#define HF_VERSION_STRING "unknown"
#endif

namespace hyperflint {

namespace {

std::optional<StepResumePlan> g_plan;

// ---- checksums: FNV-1a over exact text, 64 bits, as 16 hex digits ----

struct Fnv {
    std::uint64_t h = 1469598103934665603ULL;
    void add(const std::string& s) {
        for (unsigned char c : s) {
            h ^= c;
            h *= 1099511628211ULL;
        }
        h ^= 0xff;   // separator, so that ("ab", "c") and ("a", "bc") differ
        h *= 1099511628211ULL;
    }
    std::string hex() const {
        char buf[17];
        std::snprintf(buf, sizeof buf, "%016llx", static_cast<unsigned long long>(h));
        return buf;
    }
};

// ---- writing ----

void put_string(std::ostream& o, const std::string& s) {
    o << '"';
    for (char c : s) {
        if (c == '"' || c == '\\') o << '\\' << c;
        else if (static_cast<unsigned char>(c) < 0x20) {
            char buf[8];
            std::snprintf(buf, sizeof buf, "\\u%04x", static_cast<unsigned>(c));
            o << buf;
        } else {
            o << c;
        }
    }
    o << '"';
}

void put_strings(std::ostream& o, const std::vector<std::string>& v) {
    o << '[';
    for (std::size_t i = 0; i < v.size(); ++i) {
        if (i) o << ',';
        put_string(o, v[i]);
    }
    o << ']';
}

// The text of Rat::to_string, built without filling the Rat's cached string,
// so that dumping a large state does not keep a second copy of it in memory.
std::string rat_text(const Rat& r) {
    if (r.den().is_one()) return r.num().to_string();
    auto has_top_level = [](const std::string& t, char c) {
        int depth = 0;
        for (size_t i = 1; i < t.size(); ++i) {
            if (t[i] == '(') depth++;
            else if (t[i] == ')') depth--;
            else if (depth == 0 && t[i] == c) return true;
        }
        return false;
    };
    std::string n = r.num().to_string();
    std::string d = r.den().to_string();
    if (has_top_level(n, '+') || has_top_level(n, '-') || has_top_level(n, ' ')) {
        n = "(" + n + ")";
    }
    if (has_top_level(d, '+') || has_top_level(d, '-') || has_top_level(d, '*')
        || has_top_level(d, ' ')) {
        d = "(" + d + ")";
    }
    return n + "/" + d;
}

// True when a term holds a minted zero-one atom (a period zop_<k>, or a
// context variable of that name in a prefactor or a letter), which is
// numbered per process.
bool holds_zero_one_atom(const PolyCtx& ctx, const SymCoef& coef, const std::vector<Word>& words) {
    auto atom_var = [&](const Poly& p) {
        for (size_t v : p.used_var_indices()) {
            if (ctx.vars()[v].compare(0, 4, "zop_") == 0) return true;
        }
        return false;
    };
    for (const auto& m : coef.terms()) {
        for (const auto& kv : m.period_powers) {
            if (PeriodTable::instance().key_for(kv.first).compare(0, 4, "zop_") == 0) return true;
        }
        if (atom_var(m.prefactor.num()) || atom_var(m.prefactor.den())) return true;
    }
    for (const auto& w : words) {
        for (const auto& l : w.letters) {
            if (atom_var(l.num()) || atom_var(l.den())) return true;
        }
    }
    return false;
}

std::string term_line(const SymCoef& coef, const std::vector<Word>& words) {
    std::ostringstream o;
    o << "{\"c\":[";
    bool first = true;
    for (const auto& m : coef.terms()) {
        if (!first) o << ',';
        first = false;
        o << '[';
        put_string(o, rat_text(m.prefactor));
        o << ',' << m.pi_power << ',' << m.i_power << ",[";
        bool f2 = true;
        for (const auto& kv : m.log_powers) {
            if (!f2) o << ',';
            f2 = false;
            o << '[' << kv.first << ',' << kv.second << ']';
        }
        o << "],[";
        f2 = true;
        for (const auto& kv : m.delta_powers) {
            if (!f2) o << ',';
            f2 = false;
            o << '[';
            put_string(o, kv.first);
            o << ',' << kv.second << ']';
        }
        o << "],[";
        f2 = true;
        for (const auto& kv : m.period_powers) {
            if (!f2) o << ',';
            f2 = false;
            o << '[';
            put_string(o, PeriodTable::instance().key_for(kv.first));
            o << ',' << kv.second << ']';
        }
        o << "]]";
    }
    o << "],\"w\":[";
    for (std::size_t j = 0; j < words.size(); ++j) {
        if (j) o << ',';
        o << '[';
        for (std::size_t k = 0; k < words[j].size(); ++k) {
            if (k) o << ',';
            put_string(o, rat_text(words[j][k]));
        }
        o << ']';
    }
    o << "]}";
    return o.str();
}

std::atomic<unsigned long> g_part_counter{0};

template <class Terms, class Words>
void write_dump(const std::string& path, const PolyCtx& ctx, StepDumpHeader header,
                const Terms& terms, Words words_of) {
    if (AlgebraicLetterTable::global().size() > 0) {
        throw std::runtime_error(
            "step dump: algebraic letters are numbered per process and cannot be "
            "dumped yet");
    }
    for (const auto& t : terms) {
        if (holds_zero_one_atom(ctx, t.coef, words_of(t))) {
            throw std::runtime_error(
                "step dump: minted zero-one atoms are numbered per process and cannot "
                "be dumped yet");
        }
    }
    header.ctx_vars = ctx.vars();
    header.hf_version = HF_VERSION_STRING;
    header.n_terms = terms.size();
    const std::string tmp = path + ".part." + std::to_string(::getpid()) + "."
                            + std::to_string(g_part_counter.fetch_add(1));
    try {
        std::ofstream o(tmp);
        if (!o) throw std::runtime_error("step dump: cannot write " + tmp);
        o << "{\"hf_step_dump\":3,\"kind\":";
        put_string(o, header.kind);
        o << ",\"step\":" << header.step << ",\"ctx_vars\":";
        put_strings(o, header.ctx_vars);
        o << ",\"vars_int\":";
        put_strings(o, header.vars_int);
        o << ",\"hf_version\":";
        put_string(o, header.hf_version);
        o << ",\"per_step_closure\":" << (header.per_step_closure ? "true" : "false")
          << ",\"period_tuples\":" << (header.period_tuples ? "true" : "false")
          << ",\"delta_split\":" << (header.delta_split ? "true" : "false")
          << ",\"check_divergences\":" << (header.check_divergences ? "true" : "false")
          << ",\"input_id\":";
        put_string(o, header.input_id);
        o << ",\"lineage\":[";
        for (size_t i = 0; i < header.lineage.size(); ++i) {
            if (i) o << ',';
            o << '[';
            put_string(o, header.lineage[i].source);
            o << ',' << header.lineage[i].shard << ',' << header.lineage[i].shards << ']';
        }
        o << "],\"n_terms\":" << header.n_terms << "}\n";
        Fnv id;
        for (const auto& t : terms) {
            const std::string line = term_line(t.coef, words_of(t));
            id.add(line);
            o << line << '\n';
        }
        o << "{\"hf_step_dump_end\":1,\"terms_id\":\"" << id.hex() << "\"}\n";
        o.close();
        if (!o) throw std::runtime_error("step dump: write failed for " + tmp);
    } catch (...) {
        std::remove(tmp.c_str());
        throw;
    }
    if (std::rename(tmp.c_str(), path.c_str()) != 0) {
        std::remove(tmp.c_str());
        throw std::runtime_error("step dump: cannot rename " + tmp + " to " + path);
    }
}

// ---- reading: a JSON value parser for this format ----

struct JVal {
    enum Kind { Null, Bool, Num, Str, Arr, Obj } kind = Null;
    bool b = false;
    long long n = 0;
    std::string s;
    std::vector<JVal> a;
    std::vector<std::pair<std::string, JVal>> o;

    const JVal* find(const std::string& key) const {
        for (const auto& kv : o) {
            if (kv.first == key) return &kv.second;
        }
        return nullptr;
    }
    const JVal& at(const std::string& key) const {
        if (const JVal* v = find(key)) return *v;
        throw std::runtime_error("step dump: missing field " + key);
    }
    const JVal& item(std::size_t i) const {
        if (kind != Arr || i >= a.size()) {
            throw std::runtime_error("step dump: malformed term (short array)");
        }
        return a[i];
    }
};

class JParser {
public:
    explicit JParser(const std::string& t) : t_(t) {}

    // The one value of the text; trailing text other than whitespace is an error.
    JVal whole() {
        JVal v = value();
        skip();
        if (i_ != t_.size()) fail("trailing text");
        return v;
    }

private:
    const std::string& t_;
    std::size_t i_ = 0;

    [[noreturn]] void fail(const std::string& what) const {
        throw std::runtime_error("step dump: parse error (" + what + ") at offset "
                                 + std::to_string(i_));
    }
    void skip() {
        while (i_ < t_.size() && (t_[i_] == ' ' || t_[i_] == '\n' || t_[i_] == '\r'
                                  || t_[i_] == '\t'))
            ++i_;
    }
    void expect(const char* w) {
        for (const char* p = w; *p; ++p, ++i_) {
            if (i_ >= t_.size() || t_[i_] != *p) fail(std::string("expected ") + w);
        }
    }
    JVal value() {
        skip();
        if (i_ >= t_.size()) fail("unexpected end");
        const char c = t_[i_];
        if (c == '{') return object();
        if (c == '[') return array();
        if (c == '"') { JVal v; v.kind = JVal::Str; v.s = string(); return v; }
        if (c == 't' || c == 'f') return boolean();
        if (c == 'n') { expect("null"); return JVal{}; }
        return number();
    }
    static void put_utf8(std::string& out, unsigned cp) {
        if (cp < 0x80) {
            out += static_cast<char>(cp);
        } else if (cp < 0x800) {
            out += static_cast<char>(0xc0 | (cp >> 6));
            out += static_cast<char>(0x80 | (cp & 0x3f));
        } else {
            out += static_cast<char>(0xe0 | (cp >> 12));
            out += static_cast<char>(0x80 | ((cp >> 6) & 0x3f));
            out += static_cast<char>(0x80 | (cp & 0x3f));
        }
    }
    std::string string() {
        ++i_;  // opening quote
        std::string out;
        while (i_ < t_.size() && t_[i_] != '"') {
            char c = t_[i_++];
            if (c != '\\') { out += c; continue; }
            if (i_ >= t_.size()) fail("bad escape");
            const char e = t_[i_++];
            switch (e) {
                case 'n': out += '\n'; break;
                case 't': out += '\t'; break;
                case 'r': out += '\r'; break;
                case 'b': out += '\b'; break;
                case 'f': out += '\f'; break;
                case 'u': {
                    if (i_ + 4 > t_.size()) fail("bad \\u escape");
                    put_utf8(out, static_cast<unsigned>(std::stoul(t_.substr(i_, 4), nullptr, 16)));
                    i_ += 4;
                    break;
                }
                default: out += e;   // \" \\ \/
            }
        }
        if (i_ >= t_.size()) fail("unterminated string");
        ++i_;  // closing quote
        return out;
    }
    JVal number() {
        JVal v;
        v.kind = JVal::Num;
        const std::size_t s0 = i_;
        if (i_ < t_.size() && t_[i_] == '-') ++i_;
        while (i_ < t_.size() && t_[i_] >= '0' && t_[i_] <= '9') ++i_;
        if (i_ == s0 || (i_ == s0 + 1 && t_[s0] == '-')) fail("expected a value");
        try {
            v.n = std::stoll(t_.substr(s0, i_ - s0));
        } catch (const std::exception&) {
            fail("integer out of range");
        }
        return v;
    }
    JVal boolean() {
        JVal v;
        v.kind = JVal::Bool;
        if (t_[i_] == 't') { expect("true"); v.b = true; }
        else { expect("false"); v.b = false; }
        return v;
    }
    JVal array() {
        JVal v;
        v.kind = JVal::Arr;
        ++i_;
        skip();
        if (i_ < t_.size() && t_[i_] == ']') { ++i_; return v; }
        while (true) {
            v.a.push_back(value());
            skip();
            if (i_ < t_.size() && t_[i_] == ',') { ++i_; continue; }
            if (i_ < t_.size() && t_[i_] == ']') { ++i_; return v; }
            fail("expected , or ]");
        }
    }
    JVal object() {
        JVal v;
        v.kind = JVal::Obj;
        ++i_;
        skip();
        if (i_ < t_.size() && t_[i_] == '}') { ++i_; return v; }
        while (true) {
            skip();
            if (i_ >= t_.size() || t_[i_] != '"') fail("expected a key");
            std::string key = string();
            skip();
            if (i_ >= t_.size() || t_[i_] != ':') fail("expected :");
            ++i_;
            v.o.emplace_back(std::move(key), value());
            skip();
            if (i_ < t_.size() && t_[i_] == ',') { ++i_; continue; }
            if (i_ < t_.size() && t_[i_] == '}') { ++i_; return v; }
            fail("expected , or }");
        }
    }
};

std::vector<std::string> strings_of(const JVal& v) {
    std::vector<std::string> out;
    for (const auto& x : v.a) out.push_back(x.s);
    return out;
}

StepDumpHeader header_of(const JVal& h) {
    const JVal* ver = h.kind == JVal::Obj ? h.find("hf_step_dump") : nullptr;
    if (ver == nullptr || ver->n != 3) {
        throw std::runtime_error("step dump: not an hf_step_dump file of version 3");
    }
    StepDumpHeader out;
    out.kind = h.at("kind").s;
    out.step = static_cast<std::size_t>(h.at("step").n);
    out.ctx_vars = strings_of(h.at("ctx_vars"));
    out.vars_int = strings_of(h.at("vars_int"));
    out.hf_version = h.at("hf_version").s;
    out.per_step_closure = h.at("per_step_closure").b;
    out.period_tuples = h.at("period_tuples").b;
    out.delta_split = h.at("delta_split").b;
    out.check_divergences = h.at("check_divergences").b;
    out.input_id = h.at("input_id").s;
    for (const auto& lv : h.at("lineage").a) {
        out.lineage.push_back(StepDumpShard{lv.item(0).s,
                                            static_cast<std::size_t>(lv.item(1).n),
                                            static_cast<std::size_t>(lv.item(2).n)});
    }
    out.n_terms = static_cast<std::size_t>(h.at("n_terms").n);
    return out;
}

RegTermSym term_of(const PolyCtx& ctx, const JVal& v) {
    std::vector<SymMonomial> monos;
    for (const auto& mv : v.at("c").a) {
        SymMonomial m{Rat::parse(ctx, mv.item(0).s)};
        m.pi_power = static_cast<int>(mv.item(1).n);
        m.i_power = static_cast<int>(mv.item(2).n);
        for (const auto& kv : mv.item(3).a) {
            m.log_powers[static_cast<long>(kv.item(0).n)] = static_cast<int>(kv.item(1).n);
        }
        for (const auto& kv : mv.item(4).a) {
            m.delta_powers[kv.item(0).s] = static_cast<int>(kv.item(1).n);
        }
        for (const auto& kv : mv.item(5).a) {
            m.period_powers[PeriodTable::instance().id_for(kv.item(0).s)] =
                static_cast<int>(kv.item(1).n);
        }
        monos.push_back(std::move(m));
    }
    RegKey key;
    for (const auto& wv : v.at("w").a) {
        Word w;
        for (const auto& lv : wv.a) w.letters.push_back(Rat::parse(ctx, lv.s));
        key.push_back(std::move(w));
    }
    return RegTermSym{SymCoef::from_monomials(ctx, std::move(monos)), std::move(key)};
}

StepDumpHeader same_integration(const StepDumpHeader& a, const StepDumpHeader& b,
                                const std::string& path) {
    if (a.kind != b.kind || a.step != b.step || a.ctx_vars != b.ctx_vars
        || a.vars_int != b.vars_int || a.hf_version != b.hf_version
        || a.per_step_closure != b.per_step_closure || a.period_tuples != b.period_tuples
        || a.delta_split != b.delta_split || a.input_id != b.input_id) {
        throw std::runtime_error("merge_dumps: " + path + " differs from the first dump in "
                                 "kind, step, integration, variables, flags or version");
    }
    return a;
}

}  // namespace

std::string step_input_id(const ShuffleListSym& first_input,
                          const MzvReductionTable& table) {
    Fnv id;
    for (const auto& e : first_input) {
        id.add(e.coef.to_string());
        if (e.factored_den) {
            id.add("factored:" + e.factored_den->numerator().to_string());
            for (const auto& f : e.factored_den->den_factors()) {
                id.add(f.base.to_string() + "^" + std::to_string(f.exp));
            }
        }
        for (const auto& w : e.shuffle) {
            std::string ws;
            for (std::size_t k = 0; k < w.size(); ++k) ws += w[k].to_string() + ";";
            id.add(ws);
        }
        id.add("|");
    }
    for (const auto& r : table.reductions) id.add(r.lhs + "=" + r.rhs);
    for (const auto& b : table.basis) id.add("basis:" + b);
    return id.hex();
}

void write_step_dump(const std::string& path, const PolyCtx& ctx,
                     StepDumpHeader header, const RegulatorSym& terms) {
    write_dump(path, ctx, std::move(header), terms,
               [](const RegTermSym& t) -> const std::vector<Word>& { return t.key; });
}

void write_step_dump(const std::string& path, const PolyCtx& ctx,
                     StepDumpHeader header, const ShuffleListSym& terms) {
    write_dump(path, ctx, std::move(header), terms,
               [](const ShuffleEntrySym& t) -> const std::vector<Word>& {
                   if (t.factored_den) {
                       throw std::runtime_error(
                           "step dump: an entry with a factored denominator (the input of "
                           "the first step) is not dumped");
                   }
                   return t.shuffle;
               });
}

StepDumpHeader read_step_dump_header(const std::string& path) {
    std::ifstream in(path);
    if (!in) throw std::runtime_error("step dump: cannot read " + path);
    std::string line;
    if (!std::getline(in, line)) throw std::runtime_error("step dump: empty file " + path);
    return header_of(JParser(line).whole());
}

RegulatorSym read_step_dump(const std::string& path, const PolyCtx& ctx,
                            std::size_t shard, std::size_t shards, std::string* terms_id) {
    if (shards == 0 || shard >= shards) {
        throw std::runtime_error("step dump: shard " + std::to_string(shard) + " of "
                                 + std::to_string(shards) + " does not exist");
    }
    std::ifstream in(path);
    if (!in) throw std::runtime_error("step dump: cannot read " + path);
    std::string line;
    if (!std::getline(in, line)) throw std::runtime_error("step dump: empty file " + path);
    const StepDumpHeader h = header_of(JParser(line).whole());
    if (h.ctx_vars != ctx.vars()) {
        throw std::runtime_error("step dump: " + path
                                 + " was written over other context variables");
    }
    RegulatorSym out;
    Fnv id;
    std::size_t i = 0;
    bool closed = false;
    while (std::getline(in, line)) {
        if (line.empty()) continue;
        if (line.compare(0, 20, "{\"hf_step_dump_end\":") == 0) {
            const JVal end = JParser(line).whole();
            if (end.at("terms_id").s != id.hex()) {
                throw std::runtime_error("step dump: " + path + " fails its checksum");
            }
            closed = true;
            break;
        }
        id.add(line);
        if (i % shards == shard) {
            try {
                out.push_back(term_of(ctx, JParser(line).whole()));
            } catch (const std::exception& e) {
                throw std::runtime_error("step dump: " + path + ", term "
                                         + std::to_string(i + 1) + ": " + e.what());
            }
        }
        ++i;
    }
    if (!closed) {
        throw std::runtime_error("step dump: " + path + " has no closing line (truncated?)");
    }
    if (i != h.n_terms) {
        throw std::runtime_error("step dump: " + path + " holds " + std::to_string(i)
                                 + " terms, its header says "
                                 + std::to_string(h.n_terms));
    }
    if (terms_id) *terms_id = id.hex();
    return out;
}

void set_step_resume_plan(std::optional<StepResumePlan> plan) { g_plan = std::move(plan); }

const std::optional<StepResumePlan>& step_resume_plan() { return g_plan; }

const std::string& step_dump_dir() {
    static const std::string dir = []() {
        const char* e = HF_FLAG_STEP_DUMP;
        return std::string(e != nullptr ? e : "");
    }();
    return dir;
}

RegulatorSym merge_step_dumps(const std::vector<std::string>& paths,
                              const std::vector<std::string>& minus,
                              bool partial,
                              std::optional<PolyCtx>& ctx_out,
                              StepDumpHeader& header_out) {
    if (paths.empty()) throw std::runtime_error("merge_dumps: no dumps");
    header_out = read_step_dump_header(paths[0]);
    std::vector<StepDumpHeader> heads;
    for (const auto& p : paths) {
        heads.push_back(same_integration(read_step_dump_header(p), header_out, p));
    }
    for (const auto& p : minus) same_integration(read_step_dump_header(p), header_out, p);
    // The summed dumps must be one whole dump, or the shards of one partition
    // (one lineage prefix, one source, each shard once), unless partial.
    std::vector<StepDumpShard> prefix;
    bool shards_merged = false;
    if (!partial) {
        const bool any_whole = std::any_of(heads.begin(), heads.end(),
            [](const StepDumpHeader& h) { return h.lineage.empty(); });
        if (any_whole && heads.size() > 1) {
            throw std::runtime_error(
                "merge_dumps: a whole dump summed with other dumps counts its terms twice "
                "(\"partial\": true merges them anyway)");
        }
        if (!any_whole) {
            const auto& first = heads[0].lineage;
            prefix.assign(first.begin(), first.end() - 1);
            const StepDumpShard& last = first.back();
            std::multiset<std::size_t> seen;
            for (const auto& h : heads) {
                const std::vector<StepDumpShard> p(h.lineage.begin(), h.lineage.end() - 1);
                const StepDumpShard& l = h.lineage.back();
                bool same_prefix = p.size() == prefix.size();
                for (size_t i = 0; same_prefix && i < p.size(); ++i) {
                    same_prefix = p[i].source == prefix[i].source && p[i].shard == prefix[i].shard
                                  && p[i].shards == prefix[i].shards;
                }
                if (!same_prefix || l.source != last.source || l.shards != last.shards) {
                    throw std::runtime_error(
                        "merge_dumps: the shards come from different partitions "
                        "(\"partial\": true merges them anyway)");
                }
                seen.insert(l.shard);
            }
            bool whole = seen.size() == last.shards;
            for (std::size_t r = 0; whole && r < last.shards; ++r) whole = seen.count(r) == 1;
            if (!whole) {
                throw std::runtime_error(
                    "merge_dumps: the shards of source " + last.source + " are not shards 0 to "
                    + std::to_string(last.shards - 1) + ", each once (\"partial\": true "
                    "merges them anyway)");
            }
            shards_merged = true;
        }
    }
    ctx_out.emplace(header_out.ctx_vars);
    RegulatorSym all;
    for (const auto& p : paths) {
        RegulatorSym part = read_step_dump(p, *ctx_out);
        for (auto& t : part) all.push_back(std::move(t));
    }
    for (const auto& p : minus) {
        RegulatorSym part = read_step_dump(p, *ctx_out);
        for (auto& t : part) all.push_back(RegTermSym{t.coef.neg(), std::move(t.key)});
    }
    RegulatorSym merged = canonicalize_regulator_sym(all);
    // A whole partition sums to the part one level up. A partial sum keeps
    // the first dump's lineage, so that it never passes for a whole one (the
    // handler refuses to write it).
    header_out.lineage = shards_merged ? prefix : heads[0].lineage;
    header_out.n_terms = merged.size();
    return merged;
}

}  // namespace hyperflint
