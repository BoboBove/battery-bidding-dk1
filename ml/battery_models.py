"""
Optimization models for the battery, one delivery day at a time
(thesis Sec. 3.5, "Model formulation"). Equation names in the comments refer
to the labels in main.tex, e.g. (eq:soc).

All models are solved with Gurobi through its Python API:
https://docs.gurobi.com/projects/optimizer/en/current/reference/python.html
"""

import gurobipy as gp
import numpy as np
from gurobipy import GRB

from config import DELTA, E_BAR, E_INIT, EPSILON, ETA_C, ETA_D, MILP_OPTIONS, MIP_GAP, P_BAR, TIME_LIMIT

T = 24        # hours per delivery day
TOL = 1e-6    # numerical tolerance when checking solver output, Gurobi's default feasibility tolerance

# One Gurobi environment for all models, with solver output switched off.
# Creating it once avoids printing the license banner for every model.
ENV = gp.Env(params={"OutputFlag": 0})


class BidCheckError(AssertionError):
    # canonical_bids found that the post-processed bids do not reproduce the
    # solver's in-sample profits. It is an AssertionError, as the check was in
    # the first run, and carries the size of the mismatch in DKK.

    def __init__(self, message, mismatch):
        super().__init__(message)
        self.mismatch = mismatch


# Only for testing the fallback of solve_bidding_safe: make the check fail for every solver solution.
FORCE_CHECK_FAILURE = False


def add_battery(model, c, d):
    # Add the feasible set X for one dispatch path (eq:soc, eq:bounds, eq:terminal).
    #
    # c and d are the energy bought and sold in each hour (variables or linear
    # expressions, already bounded to [0, P_BAR] by the caller). Returns the
    # state-of-charge variables e_1..e_24.
    #
    # The day starts at e_init and must end at e_init or above. This is the
    # lower half of the tolerance band in Krishnamurthy et al. (2018), eq. (9),
    # with tolerance 0. It is used by every strategy and by the repair problem,
    # so they all face the same rule. Energy left above e_init earns nothing,
    # because the next day starts at e_init again. An exact end state in every
    # scenario would force the stochastic bids to be accepted in all scenarios
    # or none, so the MILP would collapse to the expected-value schedule (seen
    # on the first test day).
    e = model.addVars(T, lb=0, ub=E_BAR)                            # (eq:bounds)
    for t in range(T):
        previous = E_INIT if t == 0 else e[t - 1]                   # e_0 = e_init
        model.addConstr(e[t] == previous + ETA_C * c[t] - d[t] / ETA_D)   # (eq:soc)
    model.addConstr(e[T - 1] >= E_INIT)                             # (eq:terminal), e_24 >= e_init
    return e


def final_soc(c, d):
    # State of charge at the end of the day for a given schedule.
    return E_INIT + ETA_C * float(np.sum(c)) - float(np.sum(d)) / ETA_D


def soc_path(c, d):
    # State of charge e_1..e_24 at the end of each hour, from (eq:soc) with e_0 = e_init.
    return E_INIT + np.cumsum(ETA_C * np.asarray(c) - np.asarray(d) / ETA_D)


def full_cycles(d):
    # Number of full charge cycles in a day: the energy taken out of storage,
    # sum_t d_t / eta_d (d_t is measured at the grid connection, eq:soc),
    # divided by the energy capacity E_bar. One cycle is emptying the full
    # capacity once. This is a common way to count battery wear.
    return float(np.sum(d) / ETA_D / E_BAR)


def profit(c, d, prices):
    # R(x, mu) = sum_t mu_t (d_t - c_t), the profit of a dispatch at given prices (eq:profit).
    return float(np.dot(prices, np.asarray(d) - np.asarray(c)))


def simultaneous_hours(c, d):
    # Hours where the battery buys and sells at the same time (the thesis reports how often this happens).
    return int(np.sum((np.asarray(c) > TOL) & (np.asarray(d) > TOL)))


def solve_dispatch(prices):
    # max_{x in X} R(x, prices), the linear program behind perfect foresight
    # (eq:pf), the deterministic strategy (eq:det) with the point forecast or the
    # scenario mean, and each wait-and-see problem. Solved to optimality.
    # Returns (c, d, optimal value).
    m = gp.Model(env=ENV)
    c = m.addVars(T, lb=0, ub=P_BAR)        # energy bought in each hour
    d = m.addVars(T, lb=0, ub=P_BAR)        # energy sold in each hour
    add_battery(m, c, d)                    # x in X
    # Objective: sell revenue minus purchase cost over the day (eq:profit)
    m.setObjective(gp.quicksum(prices[t] * (d[t] - c[t]) for t in range(T)), GRB.MAXIMIZE)
    m.optimize()
    assert m.Status == GRB.OPTIMAL          # an LP of this size is always solved to optimality
    return np.array([c[t].X for t in range(T)]), np.array([d[t].X for t in range(T)]), m.ObjVal


def cvar(scenario_profits, alpha):
    # CVaR_alpha of equally likely scenario profits with the Rockafellar-Uryasev
    # formula from the thesis ("The CVaR constraint"):
    #     max over zeta of  zeta - (1/alpha) * sum_s pi_s [zeta - R_s]^+
    # The function inside is concave and piecewise linear in zeta with kinks at
    # the scenario profits, so the maximum is attained at one of them, and
    # trying each R_s as zeta gives the exact value.
    # Rockafellar & Uryasev (2000), "Optimization of conditional value-at-risk",
    # Journal of Risk 2(3).
    r = np.asarray(scenario_profits)
    # Try every scenario profit as zeta and keep the largest value
    return max(z - np.mean(np.maximum(z - r, 0.0)) / alpha for z in r)


def solve_bidding(scen, objective="expected", alpha=None, theta=None, start=None,
                  time_limit=None, options=None, checkpoints=None):
    # The stochastic price-quantity bidding MILP (thesis: "Stochastic
    # price-quantity bidding" and "The CVaR constraint").
    #
    # scen      (S, 24) scenario prices lambda_ts for one day
    # objective "expected": maximize sum_s pi_s R_s (risk-neutral, or with a CVaR constraint)
    #           "cvar":     maximize the CVaR expression, which gives CVaR^max
    # alpha     CVaR tail fraction, needed for the CVaR constraint and for "cvar"
    # theta     if given, impose CVaR_alpha(R) >= theta (eq:cvar)
    # start     a list of MIP starts (the "start" dict of an earlier solution, or
    #           quantity_only_start). A start only gives the solver a first
    #           incumbent and does not change the model. Several starts are
    #           passed with Gurobi's NumStart:
    #           https://docs.gurobi.com/projects/optimizer/en/current/reference/attributes/model.html#numstart
    #           https://docs.gurobi.com/projects/optimizer/en/current/reference/attributes/variable.html#start
    #
    # The last three arguments exist since the preparation of the final run.
    # Left out, the function builds and solves the model exactly as in the first run.
    # time_limit   seconds, instead of the module's TIME_LIMIT
    # options      entries that replace those of config.MILP_OPTIONS (big_m,
    #              order_constraints, gurobi_params), see config.py
    # checkpoints  increasing time limits in seconds, e.g. [300, 900, 1800]. The
    #              model is optimized to the first, then continued to the next,
    #              and so on (Gurobi resumes the search when optimize is called
    #              again). The function then returns one solution dict per
    #              checkpoint, each with the total solve time up to that point.
    #              A model that reaches the gap keeps that solution for the
    #              later checkpoints.
    #
    # Returns a dict with the incumbent bids, the scenario profits, the
    # acceptance pattern and the solver statistics.
    # Settings of this solve: the defaults from config.py, overridden by options
    opt = {**MILP_OPTIONS, **(options or {})}
    S = scen.shape[0]
    pi = 1.0 / S                                    # equally likely scenarios
    lam_min, lam_max = scen.min(axis=0), scen.max(axis=0)
    M = lam_max - lam_min + DELTA                   # big-M per hour, the smallest valid value (thesis)

    # Solver settings: stop at the MIP gap or at the time limit, whichever comes first
    m = gp.Model(env=ENV)
    m.Params.MIPGap = MIP_GAP
    m.Params.TimeLimit = TIME_LIMIT if time_limit is None else time_limit
    for name, value in opt["gurobi_params"].items():
        m.setParam(name, value)

    # First-stage bids: one purchase and one sale step per hour, as in
    # Krishnamurthy et al. (2018). Quantities in [0, P_BAR], prices within
    # [lambda_min - delta, lambda_max + delta] (thesis).
    qb = m.addVars(T, lb=0, ub=P_BAR)
    qs = m.addVars(T, lb=0, ub=P_BAR)
    pb = m.addVars(T, lb=list(lam_min - DELTA), ub=list(lam_max + DELTA))
    ps = m.addVars(T, lb=list(lam_min - DELTA), ub=list(lam_max + DELTA))

    # Second stage: acceptance binaries and accepted quantities per hour and scenario
    u = m.addVars(T, S, vtype=GRB.BINARY)
    v = m.addVars(T, S, vtype=GRB.BINARY)
    yb = m.addVars(T, S, lb=0)                      # y >= 0 from (eq:lin_b)
    ys = m.addVars(T, S, lb=0)                      # y >= 0 from (eq:lin_s)

    for t in range(T):
        for s in range(S):
            lam = scen[s, t]
            if opt["big_m"] == "hour":
                m_down = m_up = M[t]
            else:
                # The smallest valid value for each constraint: the distance from this
                # scenario price to the end of the bid price range it has to reach.
                # A constraint that is switched off must hold for every bid price in
                # [lam_min - delta, lam_max + delta], and no more than that.
                m_down = lam - lam_min[t] + DELTA
                m_up = lam_max[t] - lam + DELTA
            # Acceptance disjunction with big-M, Bertsimas & Tsitsiklis (1997, Sec. 10.1).
            # A purchase is accepted when the price is at or below the bid price (eq:acc_b)
            m.addConstr(pb[t] >= lam - m_down * (1 - u[t, s]))
            m.addConstr(pb[t] <= lam + m_up * u[t, s])
            # and a sale when the price is at or above the bid price (eq:acc_s).
            m.addConstr(ps[t] <= lam + m_up * (1 - v[t, s]))
            m.addConstr(ps[t] >= lam - m_down * v[t, s])
            # y = u * q linearized as in Krishnamurthy et al. (2018), constraints (18)-(23) (eq:lin_b, eq:lin_s)
            m.addConstr(yb[t, s] <= qb[t])
            m.addConstr(yb[t, s] <= P_BAR * u[t, s])
            m.addConstr(yb[t, s] >= qb[t] - P_BAR * (1 - u[t, s]))
            m.addConstr(ys[t, s] <= qs[t])
            m.addConstr(ys[t, s] <= P_BAR * v[t, s])
            m.addConstr(ys[t, s] >= qs[t] - P_BAR * (1 - v[t, s]))

    # A real bid is accepted or rejected the same way at the same price, so the
    # binaries of scenarios with exactly the same price in an hour must agree.
    # Without this, the solver can place the bid price on the shared price and
    # split the pair, since the big-M constraints allow either value at a tie.
    # Scenarios are drawn with replacement, so identical scenarios occur (85-99
    # distinct scenarios per test day), and they get tied in all 24 hours.
    for t in range(T):
        first_with_price = {}
        for s in range(S):
            s0 = first_with_price.setdefault(scen[s, t], s)
            if s0 != s:
                m.addConstr(u[t, s] == u[t, s0])
                m.addConstr(v[t, s] == v[t, s0])
        if opt["order_constraints"]:
            # A purchase bid accepted at one price is accepted at every lower
            # price, and a sale bid accepted at one price at every higher price.
            # The big-M constraints imply this for the binaries (u_b = 1 puts the
            # bid price at or above lambda_b, u_a = 0 at or below lambda_a), so
            # no bid is excluded. It is not implied in the LP relaxation, which
            # these constraints tighten. One constraint per pair of neighbouring
            # distinct prices is enough.
            ordered = sorted(first_with_price)                 # the distinct prices of this hour
            for low, high in zip(ordered[:-1], ordered[1:]):
                a, b = first_with_price[low], first_with_price[high]
                m.addConstr(u[t, a] >= u[t, b])
                m.addConstr(v[t, b] >= v[t, a])

    # The battery dispatches exactly what cleared, c_ts = yb_ts and d_ts = ys_ts,
    # and that path must be feasible in every scenario (eq:scen_feas).
    end_soc = []
    for s in range(S):
        e = add_battery(m, [yb[t, s] for t in range(T)], [ys[t, s] for t in range(T)])
        end_soc.append(e[T - 1])

    # Scenario profits R_s (eq:scen_profit)
    R = [gp.quicksum(scen[s, t] * (ys[t, s] - yb[t, s]) for t in range(T)) for s in range(S)]
    expected = gp.quicksum(pi * R[s] for s in range(S))

    if objective == "cvar" or theta is not None:
        # CVaR with a free auxiliary zeta and shortfall slacks w_s (eq:cvar, eq:cvar_slack)
        zeta = m.addVar(lb=-GRB.INFINITY)
        w = m.addVars(S, lb=0)
        for s in range(S):
            m.addConstr(w[s] >= zeta - R[s])
        cvar_expr = zeta - (1.0 / alpha) * gp.quicksum(pi * w[s] for s in range(S))
        if theta is not None:
            m.addConstr(cvar_expr >= theta)

    m.setObjective(cvar_expr if objective == "cvar" else expected, GRB.MAXIMIZE)

    # Give Gurobi the MIP starts (see the description of start above)
    if start:
        m.NumStart = len(start)
        m.update()
        for i, st in enumerate(start):
            m.Params.StartNumber = i   # the following Start values belong to start number i
            for t in range(T):
                qb[t].Start, qs[t].Start = st["qb"][t], st["qs"][t]
                pb[t].Start, ps[t].Start = st["pb"][t], st["ps"][t]
                for s in range(S):
                    u[t, s].Start, v[t, s].Start = st["u"][t, s], st["v"][t, s]
                    yb[t, s].Start, ys[t, s].Start = st["yb"][t, s], st["ys"][t, s]

    # Read a (T, S) array of variable values from the solver
    def values(var, shape):
        return np.array([[var[t, s].X for s in range(shape[1])] for t in range(shape[0])])

    def solution(runtime):
        # The incumbent of the model as it stands, with the solver statistics.
        # Every MILP must return bids. With a feasible MIP start this is guaranteed,
        # because the start itself is an incumbent.
        assert m.SolCount > 0, f"no feasible solution found (Gurobi status {m.Status})"
        sol = {
            "qb": np.array([qb[t].X for t in range(T)]),
            "qs": np.array([qs[t].X for t in range(T)]),
            "pb": np.array([pb[t].X for t in range(T)]),
            "ps": np.array([ps[t].X for t in range(T)]),
            "u": np.round(values(u, (T, S))),   # binaries come back as e.g. 0.9999999
            "v": np.round(values(v, (T, S))),
            "yb": values(yb, (T, S)),
            "ys": values(ys, (T, S)),
        }
        sol["scenario_profits"] = np.array([R[s].getValue() for s in range(S)])
        sol["expected_profit"] = sol["scenario_profits"].mean()
        sol["status"] = "optimal" if m.Status == GRB.OPTIMAL else ("time_limit" if m.Status == GRB.TIME_LIMIT else str(m.Status))
        sol["obj"] = m.ObjVal        # incumbent value z^I
        sol["bound"] = m.ObjBound    # best bound z^B
        sol["gap"] = m.MIPGap        # |z^B - z^I| / |z^I|, infinite when z^I = 0
        sol["runtime"] = runtime
        sol["size"] = {"vars": m.NumVars, "binaries": m.NumBinVars, "constraints": m.NumConstrs}

        # Scenarios that end the day above e_init, allowed by (eq:terminal)
        sol["scenarios_above_init"] = int(sum(e.X > E_INIT + TOL for e in end_soc))
        # (hour, scenario) pairs where the in-sample dispatch buys and sells at
        # the same time. The thesis reports how often this happens in the solutions.
        sol["simultaneous_scenario_hours"] = int(np.sum((sol["yb"] > TOL) & (sol["ys"] > TOL)))

        # The bids that are actually submitted, after the post-processing below
        sol["bids"] = canonical_bids(sol, scen)
        sol["start"] = start_values(sol["bids"], sol["u"], sol["v"], scen)
        return sol

    # Normal use: one solve, one solution
    if checkpoints is None:
        m.optimize()
        return solution(m.Runtime)

    # Pilot runs: stop at each checkpoint, read the incumbent, and continue.
    # Runtime counts one optimize call, so the calls are added up.
    solutions, spent = [], 0.0
    for limit in checkpoints:
        if not solutions or solutions[-1]["status"] == "time_limit":
            m.Params.TimeLimit = max(limit - spent, 0.0)
            m.optimize()
            spent += m.Runtime
            solutions.append(solution(spent))
        else:
            solutions.append(solutions[-1])
    return solutions


def solve_bidding_safe(scen, fallback_schedule, log=print, **kwargs):
    # solve_bidding that never leaves a day without bids (final run; Amendment 3
    # of validation/preregistration.md).
    #
    # If canonical_bids rejects the solver's solution, the size of the mismatch
    # is logged and the MILP is solved once more with Gurobi Seed = 1. If the
    # check fails again, the quantity-only bids of fallback_schedule = (c, d),
    # the expected value schedule x^EV, are returned as the solution, with
    # status "fallback". For a CVaR problem these bids need not satisfy the CVaR
    # constraint.
    #
    # The returned dict has three more entries: "fallback" (True or False),
    # "check_failures" (0, 1 or 2) and "check_mismatch" (largest mismatch seen in
    # DKK, 0.0 if none).
    # Up to two attempts: first with the usual settings, then with Seed = 1
    mismatches = []
    for attempt, seed in enumerate([None, 1]):
        options = dict(kwargs.get("options") or {})
        if seed is not None:
            options["gurobi_params"] = {**MILP_OPTIONS["gurobi_params"], **options.get("gurobi_params", {}), "Seed": seed}
        try:
            sol = solve_bidding(scen, **{**kwargs, "options": options})
        except BidCheckError as error:
            mismatches.append(error.mismatch)
            log(f"  bid check failed, attempt {attempt + 1}: {error}"
                + ("; solving again with Seed = 1" if attempt == 0 else "; using the quantity-only bids of x^EV"))
            continue
        # The check passed, so the solver's bids are used
        sol.update(fallback=False, check_failures=len(mismatches), check_mismatch=max(mismatches, default=0.0))
        return sol

    # Both attempts failed: build a solution dict with the same entries from
    # the quantity-only bids of x^EV, so the rest of the code can treat it
    # like any other solution. There is no solver run, so the solver
    # statistics are empty (NaN or 0).
    c, d = fallback_schedule
    S = scen.shape[0]
    start = quantity_only_start(np.asarray(c, dtype=float), np.asarray(d, dtype=float), scen)
    sol = {k: start[k] for k in ["qb", "qs", "pb", "ps", "u", "v", "yb", "ys"]}
    sol["constructed"] = True
    sol["scenario_profits"] = np.array([profit(c, d, scen[s]) for s in range(S)])
    sol["expected_profit"] = sol["scenario_profits"].mean()
    sol.update(status="fallback", obj=float(sol["expected_profit"]), bound=np.nan, gap=np.nan, runtime=np.nan,
               size={"vars": 0, "binaries": 0, "constraints": 0},
               scenarios_above_init=int(final_soc(c, d) > E_INIT + TOL) * S,
               simultaneous_scenario_hours=simultaneous_hours(c, d) * S)
    sol["bids"] = canonical_bids(sol, scen)
    sol["start"] = start_values(sol["bids"], sol["u"], sol["v"], scen)
    sol.update(fallback=True, check_failures=len(mismatches), check_mismatch=max(mismatches))
    return sol


def canonical_bids(sol, scen):
    # Turn the solver's bids into the bids that are submitted.
    #
    # The MILP decides which scenarios accept each bid, but is indifferent to
    # parts of the bids that still matter when clearing on the actual price: the
    # quantity of a bid no scenario accepts, and where exactly the bid price
    # sits between two neighbouring scenario prices (Gurobi puts it on a
    # scenario price, within its tolerance, where the <= / >= clearing rule can
    # disagree with the binary). The rule below fixes these parts without
    # changing any scenario acceptance:
    #   - a bid accepted in no scenario gets quantity 0
    #   - a bid accepted in every scenario gets an unlimited price (purchase at
    #     +infinity, sale at -infinity), so it clears whatever the price, like
    #     the deterministic strategy's quantity-only bids
    #   - otherwise the bid price goes midway between the highest accepted and
    #     the lowest rejected scenario price (purchase), or between the lowest
    #     accepted and the highest rejected scenario price (sale)
    # Afterwards we check that the clearing rule reproduces the solver's
    # acceptance in every (hour, scenario) and that the in-sample objective is
    # unchanged.
    S = scen.shape[0]
    bids = {k: sol[k].copy() for k in ["qb", "pb", "qs", "ps"]}
    # Go through the hours and apply the rule above to the purchase and the sale bid
    for t in range(T):
        lam = scen[:, t]
        accepted_b, accepted_s = sol["u"][t] > 0.5, sol["v"][t] > 0.5

        if not accepted_b.any():
            bids["qb"][t], bids["pb"][t] = 0.0, -np.inf   # never clears
        elif accepted_b.all():
            bids["pb"][t] = np.inf
        else:
            bids["pb"][t] = (lam[accepted_b].max() + lam[~accepted_b].min()) / 2

        if not accepted_s.any():
            bids["qs"][t], bids["ps"][t] = 0.0, np.inf    # never clears
        elif accepted_s.all():
            bids["ps"][t] = -np.inf
        else:
            bids["ps"][t] = (lam[accepted_s].min() + lam[~accepted_s].max()) / 2

    # Clearing each scenario with the <= / >= rule must reproduce the binaries
    rule_u = scen.T <= bids["pb"][:, None]
    rule_v = scen.T >= bids["ps"][:, None]
    assert (rule_u == (sol["u"] > 0.5)).all() and (rule_v == (sol["v"] > 0.5)).all(), \
        "post-processed bids change a scenario acceptance"
    # and the scenario profits, and so the in-sample objective, must be unchanged.
    # The solver's accepted quantities equal q * u only up to its feasibility
    # tolerance, so the comparison allows a difference of 0.01 DKK.
    profits = [profit(bids["qb"] * rule_u[:, s], bids["qs"] * rule_v[:, s], scen[s]) for s in range(S)]
    mismatch = float(np.abs(np.array(profits) - sol["scenario_profits"]).max())
    if mismatch > 0.01 or (FORCE_CHECK_FAILURE and not sol.get("constructed")):
        raise BidCheckError("post-processed bids change the in-sample profits "
                            f"(largest difference {mismatch:.4f} DKK)", mismatch)
    # These exact profits (accepted quantity exactly q * u) are used for
    # CVaR^RN, CVaR^max and theta, so a start built from the same values
    # reaches theta exactly.
    bids["scenario_profits"] = np.array(profits)

    # A bid is genuinely price-dependent if it has a quantity and is accepted
    # in some but not all scenarios
    n_acc_b, n_acc_s = sol["u"].sum(axis=1), sol["v"].sum(axis=1)
    bids["price_dependent_b"] = (bids["qb"] > TOL) & (n_acc_b > 0) & (n_acc_b < S)   # per hour
    bids["price_dependent_s"] = (bids["qs"] > TOL) & (n_acc_s > 0) & (n_acc_s < S)
    bids["price_dependent"] = int(bids["price_dependent_b"].sum() + bids["price_dependent_s"].sum())
    return bids


def start_values(bids, u, v, scen):
    # A solution written as an exact MIP start: rounded binaries, accepted
    # quantities exactly q * u and q * v, and the post-processed bid prices with
    # the unlimited prices replaced by the edges of the allowed price range
    # (lambda_min - delta, lambda_max + delta). The edges accept or reject in
    # every scenario exactly like the unlimited prices do. Its scenario profits
    # are therefore exactly bids["scenario_profits"].
    lo, hi = scen.min(axis=0) - DELTA, scen.max(axis=0) + DELTA
    return {
        "qb": bids["qb"], "qs": bids["qs"],
        "pb": np.clip(bids["pb"], lo, hi), "ps": np.clip(bids["ps"], lo, hi),
        "u": u, "v": v,
        "yb": bids["qb"][:, None] * u, "ys": bids["qs"][:, None] * v,
    }


def quantity_only_start(c, d, scen):
    # A schedule written as quantity-only bids in the MILP's variables, used as a
    # MIP start. The purchase is priced at the top of the allowed range and the
    # sale at the bottom, so both are accepted in every scenario (thesis: the
    # deterministic schedules are a special case of the bid format).
    S = scen.shape[0]
    return {
        "qb": c, "qs": d,
        "pb": scen.max(axis=0) + DELTA, "ps": scen.min(axis=0) - DELTA,
        "u": np.ones((T, S)), "v": np.ones((T, S)),
        "yb": np.repeat(c[:, None], S, axis=1), "ys": np.repeat(d[:, None], S, axis=1),
    }


def clear(bids, prices):
    # Clear the submitted bids against the actual prices (eq:cleared): a
    # purchase is accepted if the price is at or below its bid price, a sale if
    # the price is at or above its bid price.
    # A rejected bid gets quantity 0 (True/False is multiplied as 1/0)
    c_hat = bids["qb"] * (prices <= bids["pb"])
    d_hat = bids["qs"] * (prices >= bids["ps"])
    return c_hat, d_hat


def is_feasible(c, d):
    # Check whether a schedule lies in X by simulating the state of charge
    # (eq:soc, eq:bounds, eq:terminal). Ending above e_init is allowed, so repair
    # is only needed if the battery would end below e_init or break a limit.
    e = E_INIT
    for t in range(T):
        e = e + ETA_C * c[t] - d[t] / ETA_D             # state of charge after hour t (eq:soc)
        if e < -TOL or e > E_BAR + TOL:
            return False
    return e >= E_INIT - TOL                            # end of the day (eq:terminal)


def repair(c_hat, d_hat):
    # The repair problem (eq:repair): the feasible dispatch closest to the
    # cleared position, measured by deviation volume with weights (1 + epsilon*t)
    # that break ties in favour of the earliest hours. Returns (c, d, g_plus, g_minus).
    # Hours are numbered t = 1..24 as in the thesis.
    m = gp.Model(env=ENV)
    c = m.addVars(T, lb=0, ub=P_BAR)   # the physical dispatch, which must lie in X
    d = m.addVars(T, lb=0, ub=P_BAR)
    add_battery(m, c, d)
    g_plus = m.addVars(T, lb=0)    # energy delivered beyond the cleared position
    g_minus = m.addVars(T, lb=0)   # shortfall against the cleared position
    # Deviation in each hour = physical net sale minus cleared net sale
    for t in range(T):
        m.addConstr((d[t] - c[t]) - (d_hat[t] - c_hat[t]) == g_plus[t] - g_minus[t])
    # Minimize the weighted deviation volume (t + 1 because Python counts hours from 0)
    m.setObjective(gp.quicksum((1 + EPSILON * (t + 1)) * (g_plus[t] + g_minus[t]) for t in range(T)),
                   GRB.MINIMIZE)
    m.optimize()
    assert m.Status == GRB.OPTIMAL
    # Read the 24 hourly values of a variable from the solver
    get = lambda var: np.array([var[t].X for t in range(T)])
    return get(c), get(d), get(g_plus), get(g_minus)


def realize_stochastic(sol, actual, imbalance):
    # Realized result of a set of bids on the actual day (thesis: "Realized
    # profit and repair of infeasible schedules"). Clear the bids, repair the
    # schedule if it is infeasible, and settle deviations at the imbalance
    # price (eq:real_stoch).
    #
    # Returns the summary numbers, and under "arrays" the hourly paths:
    # cleared quantities, physical dispatch and state of charge after any
    # repair, and the deviations g+ and g-.
    # 1. Clear the bids at the actual prices; the day-ahead profit is on the cleared quantities
    c_hat, d_hat = clear(sol["bids"], actual)
    day_ahead = profit(c_hat, d_hat, actual)
    # 2. Repair only if the battery cannot carry out the cleared schedule
    if is_feasible(c_hat, d_hat):
        c, d, g_plus, g_minus = c_hat, d_hat, np.zeros(T), np.zeros(T)
        repaired = False
    else:
        c, d, g_plus, g_minus = repair(c_hat, d_hat)
        repaired = True
    # 3. Extra delivery is paid and shortfall is charged at the imbalance price
    imbalance_result = float(np.dot(imbalance, g_plus - g_minus))
    return {
        "profit": day_ahead + imbalance_result,
        "da_profit": day_ahead,
        "imbalance_result": imbalance_result,
        "repair_needed": repaired,
        "deviation_volume": float(np.sum(g_plus + g_minus)),
        # Counted on the physical dispatch after any repair
        "simultaneous_hours": simultaneous_hours(c, d),
        "simultaneous_hours_cleared": simultaneous_hours(c_hat, d_hat),
        "full_cycles": full_cycles(d),
        "arrays": {"c_hat": c_hat, "d_hat": d_hat, "c": c, "d": d, "e": soc_path(c, d),
                   "g_plus": g_plus, "g_minus": g_minus},
    }
