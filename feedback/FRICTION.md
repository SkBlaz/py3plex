# Researcher UX Friction Report

Date: 2026-12-05

This report records friction found through automated researcher-oriented smoke
tests: 10 profile labels repeated 10 times. These were not 100 human studies or
100 independent bot agents; several profiles exercised the same shallow query.

## Implementation acceptance: focused UX branch

The original audit below describes the pre-fix behavior. The agreed implementation
scope is **verified defects plus focused UX improvements**, not the entire
aspirational 10/10 redesign. No new UX score or human-study outcome is claimed.

| Finding | Delivered contract | Verification |
| --- | --- | --- |
| Dynamics wildcard empties valid simulations | Wildcards and layer algebra select actual replica layer IDs; explicit unknown names fail before simulation. `LayerSet` works in `on_layers()`. | Seeded wildcard/unfiltered array equality; numeric/mixed IDs and union/intersection/difference tests. |
| Empty trajectories cannot be grouped | Empty epidemic trajectory exports retain `replicate`, `step`, `infected`, `susceptible` columns. | Empty-selection and empty-data regression tests. |
| Aggregated rows look like nodes | Grouped node/edge DataFrames use their grouping keys, not fabricated node/edge identities; empty exports retain columns. | Labels, means/counts, MultiIndex, opt-out and ordinary-node compatibility tests. |
| `basic_stats()` is print-only | Returns explicit replica/physical/layer/edge counts; `display=False` is quiet. Target graphs and mixed layer IDs are supported. | Quiet output, supplied graph and empty directed graph tests. |
| Quiet diagonal plots remain noisy | `verbose=False` propagates into layer splitting and disables interlayer progress output. | Real PNG export with no stdout, stderr or logging on the tested small graph. |
| NetMF dimension spelling differs | The public wrapper accepts `dim` as an alias for canonical `dimensions`, rejecting contradictory values. | Exact seeded embedding equality and conflict test. |
| Ordinary semantic warnings overwhelm output | Replica/degree warnings are one line by default; `warning_details()` restores extended guidance; existing suppression still works. | Concise/detailed/context-reset/suppression tests. Python warning filters still govern repetition. |
| Batch failures look successful | Python retains continue-on-error by default, with `strict=True` for fail-fast. CLI fails fast by default, offers `--continue-on-error`, and exits nonzero after any operation failure. | Python and CLI strict/continuing failures, clean reruns and persistent status tests. |
| Package origin is hard to discover | Existing `capabilities` reports the interpreter and imported package file. Onboarding runners print the tested version/path. | CLI JSON contract and executed notebook/guide checks. |
| Demo counts and cleanup are surprising | Quickstart names physical nodes/replicas and announces the artifact directory and retention policy before running. | Existing quickstart tests extended; cleanup-by-default preserved. |

When output is configured, workflows write `workflow_status.json` containing
overall success, per-operation `success`/`failed`/`skipped`/`not_run` status and
errors. If that filename is already configured for result summaries, the status
report uses `workflow_status.report.json`. An unwritable status destination never
masks the original execution failure. Fail-fast is not atomic rollback.

**Deferred:** canonical API/result redesign, publication-plot redesign, physical
node aggregation redesign, universal CLI JSON/quiet/dry-run conventions, batch
checksums/transactions, optional-backend matrices, and MCP/schema redesign.
Performance work belongs to the independent performance-spec branch. The old
wheel's bootstrap-selection failure is not a checkout defect to fix here.

**Evidence corrections:** `physical_nodes()`, `summary_dict()`, `net.summary()`,
`capabilities`, and structured diagnostics already existed. The gap was
discoverability/consistency, not complete absence. The 100 cases did not validate
all seven workflows independently for every profile.

**Validation:** 312 targeted/compatibility tests passed, with one pre-existing
skip. All 23 new researcher regression cases also passed against a privately
installed wheel. Both onboarding notebooks and both construction/export guides
passed in source and wheel modes. Original wildcard, aggregate-label,
print-only-summary, dimension-alias, warning-noise and missing-origin behavior
was reproduced on a clean detached baseline. Changed Python ranges passed Black;
Ruff introduced zero diagnostics compared with the baseline (modified legacy
files still have pre-existing lint findings).

## Executive summary

The repository has a credible end-to-end analysis surface: basic network
construction, DSL queries, community detection, uncertainty, CLI self-test,
CSV/loading guides, and exports all work in the current checkout.

The main risks are discovery and package provenance:

- Repository examples can silently import an older globally installed
  `py3plex` instead of the checked-out source.
- Multilayer warnings are very prominent and can obscure ordinary results.
- Some CLI output mixes physical-node and node-replica counts.
- The quickstart deletes generated artifacts by default.
- Optional and advanced APIs are less predictable than the core path.

The 100-persona matrix completed without exceptions, but this result should not
be interpreted as complete correctness coverage: it used small networks and
shallow success checks.

## Verification status

These are historical, pre-fix observations. The acceptance table above records
the delivered behavior and current regression checks.

- **Verified:** `/tmp` imports version `1.1.2` from
  `/home/blazs/miniconda3/lib/python3.12/site-packages/py3plex`.
- **Verified:** `PYTHONPATH=/home/blazs/py3plex` imports version `2.0.94`
  from `/home/blazs/py3plex/py3plex`.
- **Verified:** the source-checkout onboarding notebooks pass; the runner
  returned exit status `0` for both `query_with_dsl` and
  `community_detection`.
- **Verified:** construction/loading and export/serialization guide runners
  pass against the checkout.
- **Verified:** `basic_stats()` prints information and returns `None`.
- **Verified:** `Q.dynamics(...).on_layers(L["*"])` produced an empty
  `"Empty network"` SIS result for a valid generated network, while the same
  run without explicit wildcard layer selection produced prevalence arrays.
- **Verified:** `NetMFEmbedding(dimensions=16)` succeeds and produces an
  `(40, 16)` embedding array; `NetMFEmbedding(dim=16)` raises
  `TypeError`.
- **Verified:** per-layer degree aggregation returned
  `["id", "layer", "avg_degree", "node_count"]`, with numeric `id` values and
  `layer=None` in the sample run.
- **Verified:** workflow runner catches missing datasets and operation failures
  and continues, while `run()` does not expose an aggregate strict failure
  status in the tested API path.
- **Verified:** package mismatch is silent at import time; no automatic
  mismatch warning appeared in the tested setup.
- **Reproduction limitation:** the selection-UQ bootstrap failure was reproduced
  with an older globally installed package. It should not be stated as a
  checkout failure; the source checkout notebook completed.

## Gap inventory for 10/10 UX

The following items are gaps relative to a 10/10 researcher experience. They
are grouped by the common use cases being evaluated.

### Installation and package identity

- There is no enforced single-source package identity. A checkout may run
  against an unrelated PyPI installation without any warning.
- Editable/source installation is not the first thing emphasized by example
  scripts or scripts under `examples/` and `scripts/`.
- Existing `capabilities` diagnostics did not identify the imported package
  file or interpreter; this branch adds those fields.
- Installed wheels and source checkouts can expose different APIs, making
  documentation and notebooks appear broken or version-skewed.
- Optional extras are not mapped clearly to each failure mode; users do not
  always know whether they need `algos`, `viz`, `workflows`, `arrow`, or
  `optional`.
- The success of `pip install py3plex` can be followed by import of a stale
  environment, because there is no automatic post-install package-health check.
- A 10/10 setup should support clean virtual-environment and wheel-install
  paths as prominently as source-clone setup.

### Onboarding and discoverability

- README, AGENTS.md, 10-minute tutorial, notebooks, and many example scripts
  present overlapping APIs; a beginner cannot tell which one is canonical.
- The package exposes legacy DSL, DSL v2, graph_ops, agent API, MCP, CLI,
  pipeline API, and workflow API at once, with insufficient guidance on which
  to choose for a normal research task.
- "First 5 minutes" routes are not marked with a stable decision tree.
- Many advanced pages are pages of API inventory rather than complete,
  copyable workflows.
- Example paths such as `examples/getting_started/` are not all named as clearly
  or consistently as tutorial entries.
- Documentation must offer a single "start here" path and reserve advanced
  alternatives for a later decision table.
- `py3plex tutorial` and the 10-minute written tutorial should share one
  canonical sequence.

### Common network science ideas

- Core centrality queries work, but the first result is not always presented in
  an analysis-ready dataframe.
- Several metrics are easy to compute but difficult to interpret because
  layer scope is implicit.
- Researchers must distinguish aggregate degree, intra-layer degree,
  inter-layer degree, node replicas, and physical nodes themselves.
- The DSL can produce a node replica DataFrame even when a researcher asked for
  a physical-node ranking.
- Physical-node selection already has `result.physical_nodes()`; aggregation
  and physical-node ranking still require a clearer workflow.
- Missing rows, ties, missing values, disconnected components, and isolated
  nodes are not summarized consistently across metrics.
- Exported metric columns and table names are not always uniform between
  network science, DSL, and workflow APIs.
- A 10/10 API should make layer scope explicit in result metadata and provide
  physical-node and replica-node modes without a mental conversion step.

### Visualizing networks

- `visualize_network()` works and can save a diagonal plot, but it is still
  surrounded by layout-engine progress, log output, and force-layout internals.
- Headless and interactive behavior is not obvious or consistently documented.
- The API mixes `style`, layout parameters, figure parameters, and rendering
  parameters with unclear defaults.
- Publication workflows need a stable "save one SVG/PNG/PDF with labels,
  legend, and fixed seed" path.
- High-edge-count networks can produce slow or unreadable plots with no early
  sampling or filtering recommendation.
- Different visualization modules expose inconsistent entry points and return
  types.
- Layout and rendering logs should default to concise output.
- Large-network performance guidance should be in the API before the researcher
  waits for a force layout.

### Summaries and reports

- `basic_stats()` prints a detailed summary and returns `None`, forcing
  researchers to choose between terminal output and an API data structure.
- Per-layer aggregation can work, but the example returned `layer=None` in the
  aggregation dataframe even though the aggregation was per layer.
- Summary result keys, dataframe column names, and workflow output shapes are
  inconsistent.
- Common summaries should return structured, serializable objects by default
  and optionally print.
- Workflow summaries should include node-replica and physical-node counts,
  layer counts, edge counts, missing/empty fields, and output provenance.
- There is no uniform report object for HTML, CSV, JSON, Markdown, or notebook
  display.
- Empty, degenerate, and disconnected results do not have a consistent summary
  contract.

### Batch jobs and reproducibility

- Config-driven workflows execute successfully, but missing or malformed
  operations can be logged and skipped; the run may appear successful while
  required outputs are absent.
- The workflow runner does not expose a simple machine-readable success state
  with per-operation status.
- Batch commands produce JSON/visualization outputs to implicit locations,
  making reruns and data provenance harder to audit.
- There is no clear all-or-nothing mode for a research batch.
- CLI and Python workflow APIs should return identical result schemas.
- Path rebasing is good but is not visible or predictable in output summaries.
- Repeatability should include a resolved configuration, package version,
  Python version, package locations, random seeds, input checksums, and output
  checksums.
- Continue-on-error is useful, but it should be clearly separated from strict
  batch mode.
- Generated plots and JSON files should not leak into a source example directory
  without an explicit output option or `--dry-run`.

### Dynamics simulation

- The DSL wildcard path, `L["*"]`, produced an empty `"Empty network"` result
  in a valid generated two-layer network.
- Omitting the layer selection worked, so the behavior depends on a surprising
  and undocumented layer-resolution difference.
- The empty wildcard result exported a columnless trajectory DataFrame;
  subsequent pandas grouping raised `KeyError`. The property itself did not
  raise that error, and nonempty SIS trajectories worked.
- The DSL Q.dynamics path and direct Dynamics API can represent the same
  simulation differently.
- Simulation return shapes vary: some paths produce arrays, some DataFrames,
  and some empty results.
- Error handling for invalid or mismatched layer selections should occur before
  execution and state why no nodes were selected.
- A 10/10 dynamics UX needs one canonical `to_pandas()` export, one canonical
  trajectory schema, and one canonical result schema across replicates and
  measures.
- Seed, replicate, initial condition, and layer scope should be visible in
  every result and its provenance.

### Community detection

- Louvain and Leiden completed in the smoke test and returned a partition, but
  a normal researcher must navigate multiple modules and APIs for Louvain,
  Leiden, UQ, quality, consensus, and export.
- Direct algorithms return partition plus modularity in one style, while
  DSL/community workflow APIs return different result objects.
- Partition keys, layer identity, physical nodes, node replicas, and community
  labels are not presented consistently.
- A simple community workflow should provide partition, modularity, coverage,
  community sizes, stability, and export in one result.
- Quality metrics need clear interpretation and units.
- Community algorithms that require optional dependencies should fail with an
  exact install-extra suggestion, not a generic import or backend error.
- Fixed seed behavior, parameter differences, and repeated-run determinism
  should be easy to verify from provenance.

### Node embeddings

- Node2Vec completed and returned `(40, 16)` embeddings for a 20-by-2-layer
  network, but NetMF wrapper constructor names differ from the lower-level
  embedder and accepted examples.
- `NetMFEmbedding(dimensions=16)` works, while `NetMFEmbedding(dim=16)` fails.
  Node/edge APIs should expose a single canonical dimension name.
- The repository exposes both `py3plex.ml.embedding` and
  `py3plex.embeddings`, plus supragraph and base API variants, without clear
  guidance about canonical and compatibility APIs.
- Embedding result, fitted model, table export, numpy export, and node lookup
  behavior vary across implementations.
- Not every embedding method documents whether nodes are physical nodes or
  node replicas.
- Some advanced methods claim support that is incomplete or intentionally
  limited; the documentation should mark experimental and unsupported modes
  prominently.
- A 10/10 embedding UX should support `fit`, `transform`, `fit_transform`,
  `to_pandas`, `to_numpy`, node lookup, and seed/provenance consistently.
- Batch embedding runs need a clear output schema and an explicit 0/1
  coupling choice for multilayer embeddings.

### Warning and error UX

- Multilayer semantic warnings dominate terminal output and are not
  severity-appropriate for normal successful queries.
- Warning text is extremely detailed at the moment of execution, while the
  surrounding documentation is already available.
- Warnings repeat across one notebook or batch run.
- The library emits Python-style warnings and logs, while CLI has no standard
  UX for suppressing or categorizing them.
- Some invalid operations return empty results while others raise exceptions.
- Empty-results and unsupported-mode failures need identical structure:
  result/status, reason, rejected input, alternatives, and remediation command.
- Typed exceptions exist, but callers still need to discover all relevant
  exception classes and their user-facing actions.
- A bot-facing mode should return concise machine-readable diagnostics rather
  than a stack trace or long warning prose.

### CLI UX

- `py3plex selftest` emits layout internals, progress bars, warnings, and
  feature logs before the concise pass/fail summary.
- The quickstart is useful, but it reports `10 nodes` and later `Nodes: 20`
  without consistently naming replicas.
- Quickstart cleanup removes its output by default, making demonstration
  artifacts immediately unusable.
- CLI subcommands use inconsistent return formats for JSON, CSV, text, and
  errors.
- `--help` is long but does not provide workflow-level recipes.
- A 10/10 CLI needs stable machine-readable JSON, concise human output,
  `--verbose`, `--quiet`, `--dry-run`, and `--keep-files` conventions.
- Completion, shell examples, input format hints, and common workflows should
  be discoverable directly from `py3plex help`.

### Documentation quality

- The documentation is extremely broad but still permits contradictory or
  stale statements across README, AGENTS.md, RST, notebooks, and examples.
- Many pages describe intended behavior, but the onboarding scripts prove only
  a subset of it.
- There is no obvious confidence status for examples: verified, experimental,
  deprecated, optional-dependency, or package-state-sensitive.
- Documentation claims may use `2.0.94`-specific APIs while the active
  environment imports `1.1.2`.
- Examples should declare their required extra, minimum package version,
  network size, optional backend, and expected output.
- There should be a generated API/link consistency check as part of normal
  release CI.
- Research claims and statistical interpretations need stronger context to
  prevent users from confusing software output with scientific validity.

### API consistency

- Similar operations have multiple names and result shapes:
  `add_nodes`/`add_edges`, legacy queries, DSL builders, graph_ops, workflow
  runners, and agent helpers.
- Some functions return objects, some return dictionaries, some print and
  return `None`, and some mutate the network.
- Mutating and read-only operations should be explicit in names or result
  contracts.
- Layer selection syntax differs across DSL and lower-level APIs.
- Export methods differ by whether they return data or write files.
- Seed parameter names differ across algorithms and APIs.
- The project needs a published core API stability table separating
  stable, compatibility, and experimental surfaces.

### Statistical and scientific correctness UX

- At 10/10, a package should be explicit about what "degree", "centrality",
  "bootstrap", "selection UQ", and "community" mean for replicas, layers,
  temporal edges, and weights.
- Warning and documentation text should prevent false ranking or significance
  interpretations.
- UQ methods with no implementation for selection or edge context should not
  appear as supported tutorial examples.
- Dynamics, UQ, null models, and community stability need stronger
  reproducibility and uncertainty caveats in output.
- Summaries should label inferred, approximate, null-model, and bootstrap
  values rather than blending them into ordinary metrics.
- Publication exports should include analysis parameters and caveats, not only
  the final dataframe.

### Performance and scalability

- Large-network guidance is scattered and non-actionable.
- Visualization, approximate algorithms, UQ, community detection, and
  embedding methods do not expose a consistent complexity estimate.
- CLI and Python APIs should offer one mechanism for timeout, worker count,
  memory limit, chunking, and progress.
- Batch jobs need a repeatable out-of-core or chunked path for large data.
- Researcher-facing estimations should appear before expensive operations
  execute.

### Test and validation UX

- Core onboarding tests pass, but package-version mismatch behavior is not
  detected automatically.
- Notebook, guide, and CLI examples should have one shared executable-example
  runner.
- Every tutorial example should state package mode: wheel, editable checkout,
  or environment-independent.
- Advanced paths such as dynamics wildcard selection and NetMF constructor
  aliases need regression tests tied directly to documentation.
- CI should validate exact output schemas and failure states, not only that
  execution completes.
- 100 smoke personas are insufficient for 10/10: edge cases, repeated runs,
  large networks, optional extras, and package-skew scenarios need coverage.

### Bot-assisted and MCP UX

- Bots can diagnose the wrong API or package version if they see repository
  source but execute a globally installed wheel.
- AGENTS.md is comprehensive but may be too large for a bot to choose a
  canonical workflow without conflict between old and new APIs.
- MCP/tool responses need stable schemas and clear version provenance.
- The existing agent API already separates assumptions, warnings, result,
  provenance, and replay information. Discoverability and cross-API
  consistency, rather than absence of that schema, remain goals.
- Every bot recommendation should identify whether an example is canonical,
  compatibility, experimental, or unimplemented.

## Severity findings

### High: Checkout scripts can import the wrong package

Running scripts that live below `examples/` or `scripts/` can place the script
directory ahead of the repository root on `sys.path`, allowing Python to import
a globally installed older package.

Observed in this environment:

- `/tmp` import: `/home/blazs/miniconda3/lib/python3.12/site-packages/py3plex`
  reported version `1.1.2`.
- Checkout import with `PYTHONPATH=/home/blazs/py3plex`: `/home/blazs/py3plex`
  reported version `2.0.94`.
- The older package lacked `py3plex.io.save_to_arrow`.
- The onboarding guide and notebook checks failed only while importing the older
  package, then passed against the repository checkout.

Typical researcher impact:

- A clone appears to contain a fixed feature or example, but the same command
  runs against an unrelated installed version.
- Error messages and behavior vary between a terminal at the repository root,
  an IDE, and a notebook.
- Bots may diagnose repository code when Python is actually executing a wheel.

Recommended fixes:

- Add a startup warning when the checkout root and imported package location
  differ.
- Make source-run scripts verify that `py3plex.__file__` belongs to the checkout
  or tell the user to run `python -m pip install -e .`.
- Document editable installation before first-time source execution.
- Ensure CI runs onboarding scripts against both a clean wheel and the checkout.

### Medium: Layer semantics require too much interpretation

Most node operations return node replicas. The README, tutorial, warning text,
and quick-reference example explain this, but only after execution has already
begun.

Observed UX friction:

- First-time DSL queries emit a large node-replica warning.
- The same query may emit a separate degree-ambiguity warning.
- DataFrames repeat physical node IDs across layer rows.
- Researchers must know the difference between aggregate, intra-layer, and
  inter-layer degree.

Recommended fixes:

- Add a concise one-line replica warning before detailed guidance.
- Collapse repeated semantic warnings to once per session or warning category.
- Include `node_replica_count` and `physical_node_count` in result summaries.
- Provide a `.to_physical_nodes()` or documented, discoverable aggregation
  method rather than only suggesting `groupby`.

### Medium: Warning noise competes with result output

Normal README and onboarding runs print multi-paragraph warnings in notebooks
and pytest output.

Observed impact:

- The warning is longer than the result it accompanies.
- Researchers commonly ask whether the warning means the operation failed.
- Automated agents may treat warning text as an error unless output parsing is
  robust.

Recommended fixes:

- Keep the default warning concise.
- Move the conceptual explanation behind `--verbose`, `.hint()`, or a help
  method.
- Preserve suppression APIs but show them as a final, short line.

### Medium: CLI replica and physical-node counts are inconsistent

The CLI quickstart initially reports:

`10 nodes across 2 layers`

It then reports:

`Nodes: 20`

This is technically explainable by node replicas, but the jump is confusing
to an average researcher.

Recommended fixes:

- Say `10 physical nodes per layer` or `20 node replicas` explicitly.
- Use one naming convention across `quickstart`, `stats`, `load`, and notebook
  output.
- Add a parenthetical physical-node count wherever replica count is shown.

### Medium: Quickstart removes generated artifacts by default

The CLI quickstart creates GraphML, PNG, and community JSON files, then deletes
the temporary directory immediately.

Typical impact:

- A researcher cannot inspect, reuse, or submit the demonstration outputs.
- The next suggested command references `my_network.graphml`, which the
  quickstart did not retain.
- "Show me a real result" workflows must re-run creation manually.

Recommended fixes:

- Keep one demo directory by default, or make cleanup opt-in.
- At minimum, print the exact absolute paths and do not delete them before the
  user can copy or open them.
- Clarify what `--keep-files` means in `py3plex quickstart --help`.

### Medium: Advanced notebook examples can fail across package states

The checkout notebook for DSL passed against repository source, but the same
execution with the older globally installed package reached
`NotImplementedError: Bootstrap method not yet implemented for selections`.

Typical impact:

- The notebook and documentation present bootstrap UQ as a supported tutorial
  feature.
- The failure appears only after earlier cells have already succeeded.
- Researchers cannot tell whether the failure is API misuse or an unsupported
  implementation branch.

Recommended fixes:

- Mark supported UQ modes in notebook text.
- Fail earlier with a typed, actionable error such as "selection UQ bootstrap
  is not implemented; use perturbation or summarize_only".
- Add the final notebook UQ cell to the CI onboarding runner with an explicit
  supported environment.

### Low: CLI startup is informationally noisy

`py3plex selftest` reports 17/17 passes, but it interleaves layout force output,
progress bars, logging warnings, and feature names.

Typical impact:

- CI and terminal users can miss the final result in the logs.
- A successful installation looks less polished than it is.
- Layout internals are more visible than package-health conclusions.

Recommended fixes:

- Default to concise pass/fail lines.
- Move layout/layout-engine details behind `--verbose`.
- Emit a short machine-readable status mode for automation.

### Low: Quickstart lacks a one-step local setup guarantee

The README says clone for examples and run scripts directly, but source scripts
do not guarantee that they import the checkout instead of an existing package.

Recommended fixes:

- Show `python -m pip install -e .` as the first source workflow step.
- Add an environment diagnostic command:
  `python -c "import py3plex; print(py3plex.__file__, py3plex.__version__)"`
- Detect mismatched package roots in onboarding scripts.

## Positive findings

The following workflows succeeded:

- README quickstart in the repository checkout.
- `py3plex --help`.
- `py3plex selftest`: 17/17 tests passed.
- `py3plex quickstart`.
- Seven-pattern DSL quick-reference script.
- README and agent onboarding pytest subset.
- Repository notebook onboarding check.
- Construction/loading guide check.
- Export/serialization guide check, including weighted parallel edges and
  isolated-node JSON round trips.
- 100/100 synthetic researcher personas in the matrix, with 0 exceptions.

The README quickstart also returned `214` node replicas for the built-in
network and clearly documented replica semantics in the surrounding text.

## Persona simulation matrix

Ten researcher profiles were repeated ten times:

- novice Python researcher
- network scientist
- data engineer
- community researcher
- uncertainty researcher
- temporal network researcher
- visualization researcher
- CLI researcher
- bot-assisted coder
- package maintainer

Each simulation varied network size and layer count and exercised basic DSL,
Pandas, optional persona-specific workflows, NetworkX export, UQ, and community
queries where relevant.

Result: 100/100 completed with no exceptions and no explicit empty-result
assertions. This matrix is a smoke test, not a statistical or publication
correctness study.
