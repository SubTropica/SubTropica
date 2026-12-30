// MPL program, Phase 1 item 5: step dumps, sharded steps and their merge.
//
// The state between two integration steps is a ShuffleListSym: terms
// coef * Hlog(var; w_1 ⧢ w_2 ⧢ ...), the regulator of the previous step
// read as the next step's input. A step is linear in that state, and so is
// everything after it, so the result of an integral is the sum of the
// results of any partition of the state before a step. This module writes
// such states (and final results) to text, reads them back, and lets the
// driver resume from a dump with only the entries i = r (mod S):
//
//   * HF_STEP_DUMP=<dir> writes <dir>/step_<k>.jsonl with the state before
//     every step k >= 1 of a run, and its result to <dir>/result.jsonl
//     (a resumed run writes none of these);
//   * a request member "resume": {"dump": <path>, "shard": r, "shards": S,
//     "until_step": j, "write": <path>} starts the driver from the dump,
//     keeps the entries of shard r, runs the steps up to j (all remaining
//     steps if absent; j must lie between the dump's step and the
//     next-to-last step) and writes what it reaches, the state before step
//     j + 1 or the final result, to <path>;
//   * the op "merge_dumps" sums the states or results of several dumps,
//     less those of the dumps listed under "minus". The dumps it sums must
//     be one whole dump, or the shards of one partition, each once; anything
//     else (several whole dumps, a whole dump with shards, an incomplete
//     partition) is refused unless the request says "partial": true.
//
// The file is JSON lines: a header object, one term per line,
//   {"c": [[prefactor, pi, i, [[n, k], ...], [[delta, k], ...],
//           [[period, k], ...]], ...], "w": [[letter, ...], ...]},
// and a closing line {"hf_step_dump_end": 1, "terms_id": <id>} with a
// checksum of the term lines, so that a truncated file is refused. Every
// polynomial is written by its string over the header's context variables
// and every period by name, so that a dump does not depend on the
// discovery order of the process that wrote it. The header records what a
// resumed run must share with the run it resumes: the integration
// variables, the flags that change the arithmetic, and `input_id`, a
// checksum of the first step's entries and of the reduction table. A
// shard's output records the terms_id of the dump it came from and its
// place in the partition, for every level of sharding. Algebraic letters
// (Wm, Wp) and minted zero-one atoms are numbered in discovery order per
// process; a dump that holds them is refused, and the driver then removes
// any earlier file at that path rather than leave it in place.
//
// A shard computes exactly its part of every term, but terms that cancel
// between shards survive in each of them, and closing such a term can need
// a period outside the tables, which the shard then mints as a zero-one
// atom, or can meet a key that the full run never forms. Its output is then
// refused, so a sharded run either reproduces the full run or stops (tst1
// in order 12543 with HF_PER_STEP_CLOSURE stops at its last step).

#pragma once

#include "hyperflint/core/poly.hpp"
#include "hyperflint/integrator/transform.hpp"   // ShuffleListSym, RegulatorSym
#include "hyperflint/reduce/mzv_reduce.hpp"      // MzvReductionTable

#include <cstddef>
#include <optional>
#include <string>
#include <vector>

namespace hyperflint {

// One level of a partition: the dump a shard came from (its terms_id), the
// shard's index and the number of shards.
struct StepDumpShard {
    std::string source;
    std::size_t shard = 0;
    std::size_t shards = 0;
};

struct StepDumpHeader {
    std::string kind;                    // "state" or "result"
    std::size_t step = 0;                // the step this state enters
    std::vector<std::string> ctx_vars;   // the PolyCtx variables
    std::vector<std::string> vars_int;   // every integration variable, in order
    std::string hf_version;              // HF_VERSION_STRING of the writer
    bool per_step_closure = false;
    bool period_tuples = false;
    bool delta_split = false;            // HF_CONTOUR_DELTA_SPLIT
    bool check_divergences = false;      // of the run that wrote it (information only)
    std::string input_id;                // checksum of the first step's entries and the table
    // The partitions this part comes from, outermost first; empty for a
    // whole state or result. A shard of a whole dump has one level; a shard
    // of a shard's output has two, and so on. merge_dumps removes the last
    // level when it sums a whole partition.
    std::vector<StepDumpShard> lineage;
    std::size_t n_terms = 0;
};

// The checksum that identifies an integration: the entries of its first step
// (coefficients and words) and the reduction table.
std::string step_input_id(const ShuffleListSym& first_input,
                          const MzvReductionTable& table);

// Writes a state (kind "state", entries of the next step) or a final
// result (kind "result"). Throws std::runtime_error when the process has
// allocated an algebraic letter or minted a zero-one atom, or when the
// file cannot be written.
void write_step_dump(const std::string& path, const PolyCtx& ctx,
                     StepDumpHeader header, const RegulatorSym& terms);
void write_step_dump(const std::string& path, const PolyCtx& ctx,
                     StepDumpHeader header, const ShuffleListSym& terms);

// The header of a dump file.
StepDumpHeader read_step_dump_header(const std::string& path);

// The terms of a dump, over `ctx`, whose variables must equal the
// header's. Terms i with i % shards != shard are skipped. The checksum of
// all its term lines goes to `terms_id` when given.
RegulatorSym read_step_dump(const std::string& path, const PolyCtx& ctx,
                            std::size_t shard = 0, std::size_t shards = 1,
                            std::string* terms_id = nullptr);

// The resume plan of the current request (set by the bridge handler,
// read by hyperflint_sym), and the directory of HF_STEP_DUMP.
struct StepResumePlan {
    std::string dump;
    std::size_t shard = 0;
    std::size_t shards = 1;
    std::optional<std::size_t> until_step;
    std::string write;
};

void set_step_resume_plan(std::optional<StepResumePlan> plan);
const std::optional<StepResumePlan>& step_resume_plan();
const std::string& step_dump_dir();   // empty when HF_STEP_DUMP is unset

// Sums the terms of several dumps of one kind, step and integration, minus
// those of the dumps in `minus`, into one canonical regulator over a
// context of the header's variables, which is returned through `ctx_out`.
// Shard outputs among `paths` must form whole partitions of their sources
// unless `partial`. An empty result of a merge with `minus` is an exact
// identity test.
RegulatorSym merge_step_dumps(const std::vector<std::string>& paths,
                              const std::vector<std::string>& minus,
                              bool partial,
                              std::optional<PolyCtx>& ctx_out,
                              StepDumpHeader& header_out);

}  // namespace hyperflint
