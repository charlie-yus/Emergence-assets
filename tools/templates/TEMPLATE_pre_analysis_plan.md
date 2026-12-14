# Pre-Analysis Plan (PAP) Template — [Study Title]

> **Usage**: Freeze this document **before** running full confirmatory specifications (or explicitly mark retrospective deviations with dates and hashes). Suitable for top-journal empirical papers and rigorous graduate theses.

Version `[ ]` · Investigators `[ ]` · Timestamp `[ ]` · Data snapshot & code hashes `[ ]`. Disclose all prior pilots or estimates already seen `[ ]`.

## 1. Research Puzzle, Target Outlet, and Claim Ceiling

- **Target outlet**: `[AMJ / SMJ / ASQ / OrgSci / JFE / QJE / CN_TOP / Degree Thesis]`; population, unit, and period `[ ]`.
- **Closest precedent**: `[citation, specific finding]`. Observation it cannot explain `[ ]`. What would falsify our account `[ ]`?
- **Mechanism vs. rival**: Primary mechanism `[ ]` → observable implication `[ ]`; strongest competing explanation `[ ]` → contrasting prediction `[ ]`.
- **Estimand & claim ceiling**: Maximum warranted claim if all gates pass `[ ]`; weaker fallback claim if causal identification fails `[ ]`.

## 2. Construct Operationalization & Measurement Validation

| Construct and level | Source, field, date known | Unit, scale, formula | Missing vs. structural zero | Validation reference & pass rule |
|---|---|---|---|---|
| Exposure ($X$) | `[ ]` | `[ ]` | `[ ]` | `[ ]` |
| Outcome ($Y$) | `[ ]` | `[ ]` | `[ ]` | `[ ]` |
| Moderator / Channel / Rival | `[ ]` | `[ ]` | `[ ]` | `[ ]` |

- **Text / LLM gate** (if applicable): Freeze unitization, codebook, exact model snapshot, prompt hash, `temperature=0`, abstention rule, and adjudication. Draw a stratified blind double-coded sample (record IPW weights; no single-unit strata). Report pre-adjudication Krippendorff's $\alpha$, per-class precision/recall with Wilson 95% CIs, and prevalence bias. **Never code missing/unreadable filings as 0.**
- **Ordinal / survey gate** (if applicable): Specify items, sparse-cell rule, factor identification, WLSMV parameterization, and configural/metric/scalar invariance cutoffs.

## 3. Primary Identification, Locked Specification, and Clustering

- Design `[ ]`; assignment process `[ ]`; exclusion steps in exact order `[ ]`; calendar-year lag rule (no blind row-shift on unbalanced panels); right-censoring window `[ ]`.
- Exact locked estimating equation:

$$Y_{i,t+h} = \beta D_{it} + X_{i,t-1}'\gamma + \mu_i + \lambda_t + \varepsilon_{i,t+h}.$$

- Lock horizon, estimator (`feols` / `fepois` PPML / `csdid` / `sunab`), fixed effects, singleton handling, control cohort (`nevertreated` vs. `notyettreated`), and clustering dimension `[ ]`. **No switching clustering or estimators by p-value.**

## 4. Equivalence & Sensitivity Thresholds (Lock Before Inspection)

| Test | Locked inputs | Decision & fallback |
|---|---|---|
| **TOST Equivalence** | Bounds $[L, U]$ in natural units, one-sided $\alpha=0.05$ | Only claim "no meaningful effect" if the $90\%$ CI lies strictly inside $[L, U]$. |
| **Oster $\delta$** | Common sample, short/full controls, $R_{\max}$ rule (e.g., $\min(1, 1.3 R^2)$) | Report signed $\delta$ and identified set; withdraw robustness claim if unstable. |
| **Cinelli–Hazlett $RV_q$** | Target $q=1$, benchmark covariates | Report $RV_{q=1}$ and $RV_{q=1,\alpha=0.05}$ against observed benchmarks. |
| **HonestDiD $\bar{M}^*$** | Event window, omitted period, relative-magnitude grid | Report breakdown $\bar{M}^*$; if $\bar{M}^*$ is small, narrow trend-dependent claims. |

## 5. Negative Controls, Placebos, and Stop / Pivot Gates

| Prespecified challenge | Threat detected | Fixed test & pass criterion | Mandatory failure action |
|---|---|---|---|
| Negative exposure (pseudo-treatment) | Confounding by general trend | Direct Wald contrast vs. main effect | Drop specificity claim |
| Negative outcome | Common omitted shock | Equivalence bound & power check | Reassess confounding |
| Lead / fake-date placebo | Anticipation / reverse causality | Pre-period window & joint F test | Suspend causal claim |
| Permutation placebo | Finite-sample / cluster distortion | Block assignment matching treatment level | Report failed falsification |

> **No data snooping**: Do not search outcomes, windows, controls, trimming rules, subgroups, or clustering for significance. Preserve failed runs. Any pivot requires a dated deviation entry.

## 6. Confirmatory Tests vs. Post-Hoc Exploration

| ID & status | Prediction & contrast | Multiplicity adjustment | Decision rule |
|---|---|---|---|
| `H1` (confirmatory) | `[ ]` | `[ ]` | `[ ]` |
| `H2` (confirmatory) | `[ ]` | `[ ]` | `[ ]` |
| `E1` (exploratory) | `[ ]` | Disclose search universe | Label strictly as exploratory decomposition |
