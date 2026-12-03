### 3b warm starts

Every MILP gets at least one MIP start, passed through Gurobi's `NumStart` / `StartNumber` with
`Start` values on all variables (bids, binaries and accepted quantities), so each start is a complete
feasible incumbent.

| MILP | MIP start(s) | Where |
|---|---|---|
| Risk-neutral stochastic | x^EV written as quantity-only bids (purchase priced at `lam_max + DELTA`, sale at `lam_min - DELTA`, all binaries 1) | `quantity_only_start`, `run_rn_day` |
| CVaR^max (per alpha) | the saved risk-neutral solution of the same day (`<date>_rn_solution.npz`) | `run_cvar_day` |
| CVaR-constrained (per alpha, kappa) | two starts: the risk-neutral solution and the CVaR^max solution; the second is feasible for every kappa | `run_cvar_day` |

Consequence for the "stochastic equals EV" question: the risk-neutral MILP starts at x^EV, so its
incumbent can never be worse than EEV in-sample, and when the solver finds nothing better within the
gap it returns x^EV itself.

### 3c Gurobi parameters

Set explicitly:

| Parameter | Value | Where |
|---|---|---|
| `OutputFlag` | 0 | `battery_models.ENV`, shared by all models |
| `MIPGap` | 0.001 | `config.MIP_GAP`, set in `solve_bidding` |
| `TimeLimit` | 300 s | `config.TIME_LIMIT`, set in `solve_bidding` |
| `NumStart`, `StartNumber` | 1 or 2 starts | `solve_bidding`, see 3b |

Nothing else is set, so everything else is at Gurobi's default: `Threads` 0 (automatic, this PC has
6 logical processors), `MIPFocus` 0, `Presolve` -1, `Cuts` -1, `Heuristics` 0.05, `Seed` 0,
`IntFeasTol` 1e-5, `FeasibilityTol` 1e-6, `NoRelHeurTime` 0. The LPs (perfect foresight, deterministic,
EV, wait-and-see, repair) use defaults and are solved to optimality. Gurobi version on this PC: 13.0.1,
the version pinned in `requirements.txt`.

With `IntFeasTol` 1e-5 and M up to 4,149, a binary that is off by the tolerance can move an
acceptance constraint by about 0.04 DKK/MWh. The post-processing in `canonical_bids` checks that the
submitted bids reproduce every scenario acceptance and the in-sample profits, and those checks
passed on every saved day, so this did not cause wrong bids.
