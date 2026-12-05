"""
Auron - Pricing an AI Product  |  Oraczen APM Case 6 prototype
================================================================
Run:   pip install streamlit pandas altair
       streamlit run app.py

Everything (finance engine + UI) lives in this one file.
All maths is centralised in the "FINANCE ENGINE" block and reused by every tab.
"""
from __future__ import annotations

import html as _html
import math
from dataclasses import dataclass
from typing import Dict, List, Optional, Tuple

import pandas as pd
import streamlit as st

try:
    import altair as alt
except Exception:  # pragma: no cover
    alt = None

st.set_page_config(page_title="Auron Pricing Prototype", layout="wide")

# =============================================================================
# CONSTANTS  (case data vs added assumptions are labelled)
# =============================================================================
WEEKS_PER_MONTH = 4.33        # given for this analysis
TARGET_GM = 0.75              # CASE DATA: target gross margin >= 75%
MIN_REV_DIVISOR = 1 - TARGET_GM
CASE_AI_COST = 0.06           # CASE DATA: AI + speech cost per call (avg 25-min call)
CASE_HOSTING = 15.0           # CASE DATA: hosting + support per user per month
CASE_DURATION = 25.0          # CASE DATA: average call duration in minutes
COMPETITOR_REF = 120.0        # CASE DATA (illustrative): competitor reference, NOT a price ceiling
SHIFT_HOURS = 8.0             # ASSUMPTION: working shift
DAYS_PER_WEEK = 5.0           # ASSUMPTION: used only to convert weekly calls into daily load
DEFAULT_WORKING_DAYS = 22     # ASSUMPTION: working days per month

MODELS = ["per_seat", "seat_cap", "usage", "hybrid"]
MODEL_LABELS = {
    "per_seat": "1. Per-seat (flat)",
    "seat_cap": "2. Per-seat + call cap",
    "usage": "3. Usage-based",
    "hybrid": "4. Hybrid / tiered",
}
MODEL_SHORT = {"per_seat": "Per-seat", "seat_cap": "Seat + cap", "usage": "Usage-based", "hybrid": "Hybrid/tiered"}

# PROPOSED US launch tiers (not existing Auron prices). Seat ranges are proposals too.
TIERS = {
    "Starter": dict(price=79.0, included=50.0, overage=0.30, min_seats=5, max_seats=25,
                    segment="Small teams and pilot customers"),
    "Growth": dict(price=99.0, included=125.0, overage=0.28, min_seats=10, max_seats=150,
                   segment="Mid-sized sales teams"),
    "Scale": dict(price=169.0, included=400.0, overage=0.26, min_seats=100, max_seats=10 ** 9,
                  segment="Enterprise and high-volume teams"),
}

PRESET_A = "A. Typical customer"
PRESET_B = "B. Original heavy customer"
PRESET_C = "C. Operational sensitivity"
PRESET_CUSTOM = "Custom"
SCENARIOS = {
    PRESET_A: dict(agents=50, basis="Per week", calls=25.0, days=DEFAULT_WORKING_DAYS,
                   status="Documented case data",
                   note="50 reps x 25 calls per rep per week x 4.33 weeks. Documented case data."),
    PRESET_B: dict(agents=300, basis="Per day", calls=60.0, days=DEFAULT_WORKING_DAYS,
                   status="Case data (22 working days is an added assumption)",
                   note=("Original case figures preserved: 300 agents x 60 calls per agent per day. "
                         "22 working days per month is an ADDED ASSUMPTION.")),
    PRESET_C: dict(agents=300, basis="Per day", calls=15.0, days=DEFAULT_WORKING_DAYS,
                   status="Illustrative scenario - NOT confirmed customer data",
                   note=("Illustrative scenario, not confirmed customer data. 15 calls x 25 min = 6.25 hours per agent "
                         "per day: a conservative usage assumption within an 8-hour shift (about 78% of the shift).")),
}
PRESETS = [PRESET_A, PRESET_B, PRESET_C, PRESET_CUSTOM]

AUTO_TIER = "Auto-fit tier (recommended)"
CUSTOM_HYBRID = "Section 1 custom parameters"
HYBRID_MODES = [AUTO_TIER, "Starter", "Growth", "Scale", CUSTOM_HYBRID]

SALES_SENTENCE = ("You pay a simple per-seat price that includes a shared pool of calls for your whole team, "
                  "and any extra calls are billed at a low per-call rate, so call capture never stops.")

# =============================================================================
# STYLE
# =============================================================================
CSS = """
<style>
.block-container{padding-top:1.4rem;max-width:1400px}
.hero{background:linear-gradient(135deg,#0f2a4a,#1f5a8f);color:#fff;padding:20px 26px;border-radius:14px;margin-bottom:12px}
.hero h1{margin:0;font-size:1.65rem;color:#fff;font-weight:800}
.hero p{margin:4px 0 0;color:#d6e6f7;font-size:.92rem}
.kpi{border:1px solid #d9e2ec;border-radius:12px;padding:14px 16px;background:#fff;color:#0f172a;border-top:5px solid #94a3b8}
.kpi.k-ok{border-top-color:#16a34a}.kpi.k-prov{border-top-color:#d97706}.kpi.k-warn{border-top-color:#ea580c}.kpi.k-fail{border-top-color:#dc2626}
.kpi .t{font-weight:700;font-size:.95rem;color:#1f3a5f;margin-bottom:4px}
.kpi .gm{font-size:2.05rem;font-weight:800;line-height:1.1;margin:8px 0 0}
.kpi .sub{font-size:.72rem;color:#64748b;margin-bottom:6px}
.kpi .row{display:flex;justify-content:space-between;font-size:.84rem;padding:2px 0;color:#334155;border-top:1px dashed #e2e8f0}
.g-ok{color:#15803d}.g-prov{color:#b45309}.g-warn{color:#c2410c}.g-fail{color:#b91c1c}.g-na{color:#475569}
.badge{display:inline-block;padding:3px 9px;border-radius:999px;font-size:.7rem;font-weight:700}
.b-ok{background:#dcfce7;color:#166534}.b-prov{background:#fef3c7;color:#92400e}
.b-warn{background:#ffedd5;color:#9a3412}.b-fail{background:#fee2e2;color:#991b1b}.b-na{background:#e2e8f0;color:#334155}
table.t{border-collapse:collapse;width:100%;font-size:.83rem;color:#0f172a;background:#fff;margin:4px 0 8px}
table.t th{background:#1f3a5f;color:#fff;text-align:left;padding:7px 9px;font-weight:600}
table.t td{border:1px solid #e2e8f0;padding:6px 9px;vertical-align:top}
td.lbl{background:#f1f5f9;font-weight:600}
td.c-ok{background:#dcfce7}td.c-prov{background:#fef9c3}td.c-warn{background:#ffedd5}td.c-fail{background:#fee2e2}td.c-na{background:#e2e8f0}
.tag{display:inline-block;padding:2px 8px;border-radius:6px;font-size:.72rem;font-weight:700;background:#fef3c7;color:#92400e;border:1px solid #fcd34d}
.tag-case{background:#dbeafe;color:#1e40af;border-color:#93c5fd}
.callout{background:#eff6ff;border-left:5px solid #2563eb;padding:12px 16px;border-radius:8px;color:#0f172a;margin:8px 0}
.callout.warn{background:#fff7ed;border-left-color:#ea580c}
.callout.bad{background:#fef2f2;border-left-color:#dc2626}
.callout.good{background:#f0fdf4;border-left-color:#16a34a}
.plan{position:relative;border:1px solid #cbd5e1;border-radius:16px;padding:22px 20px 16px;background:#fff;color:#0f172a;min-height:520px}
.plan.rec{border:3px solid #2563eb;box-shadow:0 10px 28px rgba(37,99,235,.20)}
.plan .ribbon{position:absolute;top:-13px;left:50%;transform:translateX(-50%);background:#2563eb;color:#fff;padding:4px 14px;border-radius:999px;font-size:.72rem;font-weight:800;white-space:nowrap}
.plan .nm{font-size:1.35rem;font-weight:800;color:#1f3a5f}
.plan .seg{color:#64748b;font-size:.85rem;margin-bottom:10px}
.plan .amt{font-size:2.5rem;font-weight:800;color:#0f172a}
.plan .per{color:#64748b;font-size:.9rem}
.plan .ln{font-size:.92rem;padding:4px 0;border-top:1px solid #f1f5f9}
.plan .val{font-size:.88rem;color:#334155;margin:10px 0;font-style:italic}
.plan ul{padding-left:18px;margin:6px 0;font-size:.84rem;color:#334155}
.plan .est{margin-top:10px;background:#f1f5f9;border-radius:10px;padding:10px;font-size:.88rem}
.plan .est b{font-size:1.15rem;color:#1f3a5f}
.proposed{background:#fef3c7;border:1px solid #fcd34d;color:#92400e;padding:8px 14px;border-radius:8px;font-weight:700;font-size:.88rem;margin-bottom:10px}
</style>
"""


# =============================================================================
# SMALL UI HELPERS ($ is escaped so Streamlit never renders it as LaTeX)
# =============================================================================
class Raw(str):
    """Marks a table cell as trusted HTML (everything else is escaped)."""


def esc(s) -> str:
    return str(s).replace("$", "\\$")


def md(s):
    st.markdown(esc(s))


def caption(s):
    st.caption(esc(s))


def info(s):
    st.info(esc(s))


def warn(s):
    st.warning(esc(s))


def good(s):
    st.success(esc(s))


def bad(s):
    st.error(esc(s))


def html(s: str):
    """Render trusted HTML. Strips indentation (avoids markdown code blocks) and protects '$'."""
    flat = "\n".join(line.strip() for line in s.splitlines() if line.strip())
    st.markdown(flat.replace("$", "&#36;"), unsafe_allow_html=True)


def callout(text: str, kind: str = ""):
    html(f'<div class="callout {kind}">{_html.escape(text)}</div>')


def html_table(headers: List[str], rows: List[List], first_col_label: bool = True):
    out = ['<table class="t"><thead><tr>']
    out += [f"<th>{_html.escape(str(h))}</th>" for h in headers]
    out.append("</tr></thead><tbody>")
    for row in rows:
        out.append("<tr>")
        for j, cell in enumerate(row):
            cls = "lbl" if (j == 0 and first_col_label) else ""
            if isinstance(cell, tuple):
                cell, cls = cell
            txt = cell if isinstance(cell, Raw) else _html.escape(str(cell))
            out.append(f'<td class="{cls}">{txt}</td>')
        out.append("</tr>")
    out.append("</tbody></table>")
    html("".join(out))


def show_df(df: pd.DataFrame):
    try:
        st.dataframe(df, width="stretch", hide_index=True)
    except Exception:
        try:
            st.dataframe(df, use_container_width=True, hide_index=True)
        except Exception:
            st.dataframe(df)


def show_chart(chart):
    try:
        st.altair_chart(chart, width="stretch")
    except Exception:
        st.altair_chart(chart, use_container_width=True)


def money(x: Optional[float], d: int = 0) -> str:
    if x is None or (isinstance(x, float) and (math.isnan(x) or math.isinf(x))):
        return "n/a"
    return f"-${abs(x):,.{d}f}" if x < 0 else f"${x:,.{d}f}"


def pct(x: Optional[float], d: int = 1) -> str:
    if x is None or (isinstance(x, float) and (math.isnan(x) or math.isinf(x))):
        return "n/a"
    return f"{x * 100:.{d}f}%"


def num(x: Optional[float], d: int = 0) -> str:
    if x is None or (isinstance(x, float) and (math.isnan(x) or math.isinf(x))):
        return "n/a"
    return f"{x:,.{d}f}"


# =============================================================================
# FINANCE ENGINE  (single source of truth for every tab)
# =============================================================================
@dataclass(frozen=True)
class CostInputs:
    ai_per_call: float
    hosting_per_seat: float
    validation_per_call: float = 0.0

    def with_ai_multiplier(self, m: float) -> "CostInputs":
        return CostInputs(self.ai_per_call * m, self.hosting_per_seat, self.validation_per_call)


def safe_div(a: Optional[float], b: Optional[float]) -> Optional[float]:
    try:
        if a is None or b is None or b == 0 or math.isnan(a) or math.isnan(b):
            return None
        return a / b
    except Exception:
        return None


def monthly_calls(agents: float, calls: float, basis: str, working_days: float) -> float:
    """Typical: agents x calls/week x 4.33.  Daily: agents x calls/day x working days."""
    if basis == "Per week":
        return agents * calls * WEEKS_PER_MONTH
    return agents * calls * working_days


def agent_load(calls: float, basis: str, duration: float) -> Tuple[float, float, float]:
    """Returns (calls per day, minutes per day, hours per day) for one agent."""
    per_day = calls if basis == "Per day" else calls / DAYS_PER_WEEK
    minutes = per_day * duration
    return per_day, minutes, minutes / 60.0


def load_message(calls: float, basis: str, duration: float) -> Tuple[str, str]:
    per_day, minutes, hours = agent_load(calls, basis, duration)
    shown = f"{per_day:g} calls x {duration:g} min = {minutes:,.0f} min = {hours:.2f} hours per agent per day"
    if basis == "Per week":
        shown += " (weekly calls spread over 5 days: assumption)"
    if hours > 24:
        return "bad", (f"OPERATIONAL INCONSISTENCY: {shown}. This exceeds the 24 hours in a day "
                       f"and is {hours / SHIFT_HOURS:.1f}x an {SHIFT_HOURS:g}-hour shift.")
    if hours > SHIFT_HOURS:
        return "warn", f"Check realism: {shown}. This exceeds an {SHIFT_HOURS:g}-hour shift."
    return "good", f"Operationally plausible: {shown} (within an {SHIFT_HOURS:g}-hour shift)."


@dataclass
class Parts:
    sub: float
    use: float
    served: float
    blocked: float
    included: Optional[float]
    over_calls: float


def revenue_parts(model: str, p: Dict[str, float], seats: float, demand: float) -> Parts:
    """Revenue logic for the four pricing models."""
    if model == "per_seat":
        return Parts(seats * p["price"], 0.0, demand, 0.0, None, 0.0)
    if model == "seat_cap":
        cap_total = seats * p["cap"]
        served = min(demand, cap_total)
        return Parts(seats * p["price"], 0.0, served, demand - served, cap_total, 0.0)
    if model == "usage":
        return Parts(0.0, demand * p["rate"], demand, 0.0, None, 0.0)
    if model == "hybrid":
        included = seats * p["included"]                      # Total included calls = seats x included per seat
        over = max(0.0, demand - included)                    # Overage calls = max(0, actual - included)
        return Parts(seats * p["price"], over * p["overage"], demand, 0.0, included, over)
    raise ValueError(f"Unknown pricing model: {model}")


@dataclass
class Result:
    model: str
    seats: float
    demand: float
    served: float
    blocked: float
    included: Optional[float]
    over_calls: float
    sub_rev: float
    use_rev: float
    revenue: float
    ai_cost: float
    hosting: float
    direct: float
    gp: float
    gm: Optional[float]
    validation: float
    gp_v: float
    gm_v: Optional[float]
    min_rev: float
    min_rev_v: float
    min_seat: float
    min_seat_v: float
    max_val_per_call: Optional[float]


def compute(model: str, p: Dict[str, float], seats: float, demand: float, costs: CostInputs) -> Result:
    """The ONE place where revenue, cost, profit and margin are computed."""
    for name, v in (("seats", seats), ("calls", demand)):
        if v is None or isinstance(v, bool) or math.isnan(v) or math.isinf(v):
            raise ValueError(f"Invalid {name}: {v}")
    if seats <= 0:
        raise ValueError("Number of seats must be greater than zero.")
    if demand < 0:
        raise ValueError("Calls cannot be negative.")
    pt = revenue_parts(model, p, seats, demand)
    ai = pt.served * costs.ai_per_call                         # AI cost = calls x $0.06
    host = seats * costs.hosting_per_seat                      # Hosting = agents x $15
    direct = ai + host                                         # Total direct cost
    revenue = pt.sub + pt.use                                  # Revenue = subscription + overage
    gp = revenue - direct
    gm = safe_div(gp, revenue)
    val = pt.served * costs.validation_per_call
    gp_v = gp - val
    min_rev = direct / MIN_REV_DIVISOR                         # Minimum revenue for 75% = direct cost / 0.25
    min_rev_v = (direct + val) / MIN_REV_DIVISOR
    return Result(model, seats, demand, pt.served, pt.blocked, pt.included, pt.over_calls, pt.sub, pt.use, revenue,
                  ai, host, direct, gp, gm, val, gp_v, safe_div(gp_v, revenue), min_rev, min_rev_v,
                  min_rev / seats, min_rev_v / seats, safe_div(MIN_REV_DIVISOR * revenue - direct, pt.served))


def run_model(model, p, seats, demand, costs) -> Tuple[Optional[Result], Optional[str]]:
    try:
        return compute(model, p, seats, demand, costs), None
    except Exception as exc:  # defensive: never crash the demo
        return None, str(exc)


def status_for(res: Result, validation_input: float) -> Tuple[str, str]:
    """(short label, level). Never claims the target is fully met while validation is unquantified."""
    if res.gm is None:
        return "No revenue", "na"
    if res.gm < TARGET_GM - 1e-9:
        return "Below 75% target", "fail"
    if validation_input > 0:
        if res.gm_v is not None and res.gm_v >= TARGET_GM - 1e-9:
            return "Meets 75% incl. validation estimate", "ok"
        return "Meets 75% before validation only", "warn"
    return "Meets 75% on case costs (provisional)", "prov"


def scale_params(p: Dict[str, float], mult: float) -> Dict[str, float]:
    """Price change applies to customer-facing prices (seat price, per-call price, overage rate); caps are unchanged."""
    out = dict(p)
    for k in ("price", "rate", "overage"):
        if k in out:
            out[k] = out[k] * mult
    return out


# ---- tiers ------------------------------------------------------------------
def tier_params(name: str) -> Dict[str, float]:
    t = TIERS[name]
    return {"price": t["price"], "included": t["included"], "overage": t["overage"]}


def tier_eligible(name: str, seats: float) -> bool:
    t = TIERS[name]
    return t["min_seats"] <= seats <= t["max_seats"]


def tier_bill(name: str, seats: float, calls: float) -> Parts:
    return revenue_parts("hybrid", tier_params(name), seats, calls)


def best_tier(seats: float, calls: float) -> str:
    """Lowest-bill tier among those whose proposed seat range fits (falls back to Starter)."""
    names = [n for n in TIERS if tier_eligible(n, seats)] or ["Starter"]
    return min(names, key=lambda n: (tier_bill(n, seats, calls).sub + tier_bill(n, seats, calls).use))


def resolve_hybrid(mode: str, base: Dict[str, Dict[str, float]], seats: float, demand: float):
    if mode == AUTO_TIER:
        n = best_tier(seats, demand)
        return tier_params(n), n
    if mode in TIERS:
        return tier_params(mode), mode
    return base["hybrid"], "Custom"


# ---- usage sensitivity scan -------------------------------------------------
def scan_limit(current_c: float) -> float:
    return max(3000.0, math.ceil(current_c * 2.5 / 500.0) * 500.0)


def usage_scan(model: str, p: Dict[str, float], seats: float, costs: CostInputs, cmax: float, step: float = 5.0):
    """Margin versus calls per seat per month. Returns (curve points, intervals where GM >= 75%)."""
    def gm_at(c):
        r = compute(model, p, seats, c * seats, costs)
        return r.gm

    def ok(c):
        g = gm_at(c)
        return g is not None and g >= TARGET_GM - 1e-9

    def boundary(a, b):
        fa = ok(a)
        for _ in range(30):
            m = (a + b) / 2
            if ok(m) == fa:
                a = m
            else:
                b = m
        return (a + b) / 2

    xs = [i * step for i in range(int(cmax / step) + 1)]
    curve, intervals, start, prev = [], [], None, None
    for x in xs:
        g = gm_at(x)
        curve.append((x, None if g is None else g * 100))
        f = g is not None and g >= TARGET_GM - 1e-9
        if f and start is None:
            start = 0.0 if prev is None else boundary(prev, x)
        if (not f) and start is not None:
            intervals.append((start, boundary(prev, x)))
            start = None
        prev = x
    if start is not None:
        intervals.append((start, cmax))
    return curve, intervals


def breach_text(intervals, cmax) -> str:
    if not intervals:
        return f"Below 75% at every tested usage level (0-{cmax:,.0f} calls/seat/month)"
    if len(intervals) == 1:
        lo, hi = intervals[0]
        if lo < 0.5 and hi >= cmax - 1e-9:
            return "Meets 75% at all tested usage levels"
        if lo < 0.5:
            return f"Breaches 75% above about {hi:,.0f} calls/seat/month"
        if hi >= cmax - 1e-9:
            return f"Below 75% until about {lo:,.0f} calls/seat/month"
        return f"Meets 75% only between about {lo:,.0f} and {hi:,.0f} calls/seat/month"
    return "Meets 75% in: " + "; ".join(f"{lo:,.0f}-{hi:,.0f}" for lo, hi in intervals)


# =============================================================================
# SESSION STATE
# =============================================================================
DEFAULTS = {
    "sb_ai": CASE_AI_COST, "sb_host": CASE_HOSTING, "sb_val": 0.0, "sb_scale": False,
    "s1_preset": PRESET_A, "s1_agents": 50, "s1_basis": "Per week", "s1_calls": 25.0,
    "s1_days": DEFAULT_WORKING_DAYS, "s1_duration": CASE_DURATION, "s1_models": list(MODELS),
    "p1_price": 120.0, "p2_price": 99.0, "p2_cap": 125.0, "p3_rate": 0.30,
    "p4_preset": "Growth", "p4_price": 99.0, "p4_inc": 125.0, "p4_over": 0.28,
    "s2_preset": PRESET_B, "s2_agents": 300, "s2_basis": "Per day", "s2_calls": 60.0,
    "s2_days": DEFAULT_WORKING_DAYS, "s2_duration": CASE_DURATION, "s2_price_adj": 0,
    "s2_hybrid": AUTO_TIER, "s2_test": "Base case",
    "pg_seats": 50, "pg_calls": 5413,
    "g_tier": "Growth", "g_seats": 50, "g_pct": 80, "g_budget": 0.0, "g_months": 0,
    "g2_seats": 20, "g2_heavy": 4, "g2_hcalls": 300.0, "g2_lcalls": 60.0, "g2_inc": 125.0,
    "g3_seats": 300, "g3_commit": 120000, "g3_m1": 110000, "g3_m2": 126000, "g3_m3": 150000,
}
for _k, _v in DEFAULTS.items():
    st.session_state.setdefault(_k, _v)


def apply_s1_preset():
    sc = SCENARIOS.get(st.session_state.s1_preset)
    if sc:
        st.session_state.s1_agents = int(sc["agents"])
        st.session_state.s1_basis = sc["basis"]
        st.session_state.s1_calls = float(sc["calls"])
        st.session_state.s1_days = int(sc["days"])
        st.session_state.s1_duration = CASE_DURATION


def apply_s2_preset():
    sc = SCENARIOS.get(st.session_state.s2_preset)
    if sc:
        st.session_state.s2_agents = int(sc["agents"])
        st.session_state.s2_basis = sc["basis"]
        st.session_state.s2_calls = float(sc["calls"])
        st.session_state.s2_days = int(sc["days"])
        st.session_state.s2_duration = CASE_DURATION
        st.session_state.s2_price_adj = 0


def apply_hybrid_preset():
    name = st.session_state.p4_preset
    if name in TIERS:
        t = TIERS[name]
        st.session_state.p4_price = float(t["price"])
        st.session_state.p4_inc = float(t["included"])
        st.session_state.p4_over = float(t["overage"])


def reset_costs():
    st.session_state.sb_ai = CASE_AI_COST
    st.session_state.sb_host = CASE_HOSTING
    st.session_state.sb_val = 0.0
    st.session_state.sb_scale = False


def get_params() -> Dict[str, Dict[str, float]]:
    ss = st.session_state
    return {
        "per_seat": {"price": float(ss.p1_price)},
        "seat_cap": {"price": float(ss.p2_price), "cap": float(ss.p2_cap)},
        "usage": {"rate": float(ss.p3_rate)},
        "hybrid": {"price": float(ss.p4_price), "included": float(ss.p4_inc), "overage": float(ss.p4_over)},
    }


def current_costs(duration: float = CASE_DURATION) -> CostInputs:
    ai = float(st.session_state.sb_ai)
    if st.session_state.sb_scale:                      # ALTERNATIVE assumption, clearly labelled in the sidebar
        ai = ai * duration / CASE_DURATION
    return CostInputs(ai, float(st.session_state.sb_host), float(st.session_state.sb_val))


# =============================================================================
# CHART HELPERS
# =============================================================================
def chart_margin_bars(long_df: pd.DataFrame, x_title: str = ""):
    """long_df columns: Test, Model, Margin (percent)."""
    if long_df.empty:
        return
    low = float(long_df["Margin"].min())
    ymin = max(-100.0, math.floor(min(low, 0) / 10.0) * 10.0)
    try:
        bars = alt.Chart(long_df).mark_bar(clip=True).encode(
            x=alt.X("Test:N", sort=None, title=x_title or None, axis=alt.Axis(labelAngle=-25)),
            xOffset=alt.XOffset("Model:N"),
            y=alt.Y("Margin:Q", title="Gross margin (%)", scale=alt.Scale(domain=[ymin, 100])),
            color=alt.Color("Model:N", legend=alt.Legend(orient="bottom", title=None)),
            tooltip=["Test", "Model", alt.Tooltip("Margin:Q", format=".1f")],
        )
        rule = alt.Chart(pd.DataFrame({"y": [75.0]})).mark_rule(color="#dc2626", strokeDash=[6, 4], size=2).encode(y="y:Q")
        show_chart((bars + rule).properties(height=360))
    except Exception:
        piv = long_df.pivot_table(index="Test", columns="Model", values="Margin", sort=False)
        st.bar_chart(piv)
    caption("Dashed red line = 75% gross margin target (case costs only). Axis is clipped at -100%.")


def chart_usage_curves(curve_df: pd.DataFrame, current_c: float):
    try:
        lines = alt.Chart(curve_df).mark_line(clip=True, strokeWidth=2.5).encode(
            x=alt.X("Calls:Q", title="Calls per seat per month"),
            y=alt.Y("Margin:Q", title="Gross margin (%)", scale=alt.Scale(domain=[-50, 100])),
            color=alt.Color("Model:N", legend=alt.Legend(orient="bottom", title=None)),
            tooltip=["Model", alt.Tooltip("Calls:Q", format=",.0f"), alt.Tooltip("Margin:Q", format=".1f")],
        )
        rule75 = alt.Chart(pd.DataFrame({"y": [75.0]})).mark_rule(color="#dc2626", strokeDash=[6, 4], size=2).encode(y="y:Q")
        cur = alt.Chart(pd.DataFrame({"x": [current_c]})).mark_rule(color="#475569", size=2).encode(x="x:Q")
        show_chart((lines + rule75 + cur).properties(height=360))
    except Exception:
        piv = curve_df.pivot_table(index="Calls", columns="Model", values="Margin")
        st.line_chart(piv)
    caption("Red dashed line = 75% target. Grey vertical line = the scenario's current usage per seat. Y-axis clipped at -50%.")


# =============================================================================
# SHARED RENDER PIECES
# =============================================================================
def kpi_html(label: str, res: Result, status: Tuple[str, str]) -> str:
    lvl = status[1]
    blocked = ""
    if res.blocked > 0:
        blocked = f'<div class="row"><span>Calls blocked by cap</span><b>{num(res.blocked)}</b></div>'
    return (
        f'<div class="kpi k-{lvl}"><div class="t">{_html.escape(label)}</div>'
        f'<span class="badge b-{lvl}">{_html.escape(status[0])}</span>'
        f'<div class="gm g-{lvl}">{pct(res.gm)}</div>'
        f'<div class="sub">gross margin (case costs only)</div>'
        f'<div class="row"><span>Revenue / month</span><b>{money(res.revenue)}</b></div>'
        f'<div class="row"><span>Direct cost / month</span><b>{money(res.direct)}</b></div>'
        f'<div class="row"><span>Gross profit</span><b>{money(res.gp)}</b></div>'
        f'<div class="row"><span>Margin incl. validation</span><b>{pct(res.gm_v)}</b></div>'
        f'{blocked}</div>'
    )


def scenario_header(preset: str):
    sc = SCENARIOS.get(preset)
    if sc:
        tag_cls = "tag tag-case" if "Documented" in sc["status"] or "Case data" in sc["status"] else "tag"
        html(f'<span class="{tag_cls}">{_html.escape(sc["status"])}</span>')
        caption(sc["note"])


# =============================================================================
# SIDEBAR
# =============================================================================
def render_sidebar():
    with st.sidebar:
        st.header("Cost assumptions")
        st.number_input("AI + speech cost per call (USD)", min_value=0.0, max_value=10.0, step=0.01, format="%.4f", key="sb_ai")
        caption("Case data: $0.06 per call at an average 25-minute call.")
        st.number_input("Hosting + support per user / month (USD)", min_value=0.0, max_value=1000.0, step=1.0, key="sb_host")
        caption("Case data: $15 per user per month.")
        st.number_input("Human validation cost per call (USD, optional)", min_value=0.0, max_value=10.0, step=0.01, format="%.4f", key="sb_val")
        caption("NOT quantified in the case. Default $0. Enter an estimate to see margins before and after validation.")
        st.checkbox("Alternative: scale AI cost with call duration", key="sb_scale")
        caption("ALTERNATIVE ASSUMPTION, not case data: cost per call = AI cost x duration / 25. Off by default.")
        st.button("Reset to case values", on_click=reset_costs)
        st.divider()
        html('<span class="tag tag-case">Case data</span> $0.06/call, $15/user, 75% target, 50 reps x 25 calls/week, '
             '300 agents x 60 calls/day, ~$120 competitor (reference only)')
        html('<br><span class="tag">Added assumptions</span> 4.33 weeks, 22 working days, 8-hour shift, 5-day week, '
             'all seats active, all tier prices/allowances/overage rates, guardrails')
        st.divider()
        if st.session_state.sb_val <= 0:
            warn("Human validation cost is excluded (not quantified in the case). Margins are provisional and are not actual gross margin.")
        else:
            info("Margins are shown both without and with your validation estimate.")


# =============================================================================
# TAB 1: MARGIN CALCULATOR
# =============================================================================
def render_calculator():
    st.subheader("Section 1 | Margin calculator")
    caption("Compare the four pricing models side by side. Every input updates the results live.")
    c = st.columns([1.5, 0.9, 1.1, 0.9, 0.9, 0.9])
    c[0].selectbox("Load customer scenario", PRESETS, key="s1_preset", on_change=apply_s1_preset)
    c[1].number_input("Agents / users", min_value=1, max_value=100000, step=1, key="s1_agents")
    c[2].radio("Calls entered", ["Per week", "Per day"], key="s1_basis", horizontal=True)
    c[3].number_input("Calls per agent", min_value=0.0, max_value=2000.0, step=1.0, key="s1_calls")
    c[4].number_input("Working days / month", min_value=1, max_value=31, step=1, key="s1_days")
    c[5].number_input("Avg call duration (min)", min_value=1.0, max_value=480.0, step=1.0, key="s1_duration")
    scenario_header(st.session_state.s1_preset)
    caption("Working days apply to the per-day basis only; the weekly basis uses 4.33 weeks per month.")

    seats = float(st.session_state.s1_agents)
    basis = st.session_state.s1_basis
    calls_in = float(st.session_state.s1_calls)
    duration = float(st.session_state.s1_duration)
    demand = monthly_calls(seats, calls_in, basis, float(st.session_state.s1_days))
    costs = current_costs(duration)
    val_in = costs.validation_per_call

    m = st.columns(4)
    m[0].metric("Monthly call volume", num(demand))
    m[1].metric("Calls per seat / month", num(demand / seats, 1))
    m[2].metric("AI cost per call used", f"${costs.ai_per_call:,.4f}")
    m[3].metric("Call time per agent / day", f"{agent_load(calls_in, basis, duration)[2]:.2f} h")
    kind, msg = load_message(calls_in, basis, duration)
    callout(msg, {"bad": "bad", "warn": "warn", "good": "good"}[kind])

    selected = st.multiselect("Pricing models to compare (select at least 2)", MODELS, key="s1_models",
                              format_func=lambda k: MODEL_LABELS[k])
    if len(selected) < 2:
        warn("Select at least two pricing models to compare side by side.")
    if not selected:
        return

    with st.expander("Pricing parameters (editable)", expanded=True):
        pc = st.columns(4)
        with pc[0]:
            md("**1. Per-seat (flat)**")
            st.number_input("Price per seat / month (USD)", min_value=0.0, max_value=5000.0, step=1.0, key="p1_price")
            caption("Fixed monthly price per user, irrespective of calls. $120 = competitor reference only, not a ceiling.")
        with pc[1]:
            md("**2. Per-seat + call cap**")
            st.number_input("Price per seat / month (USD) ", min_value=0.0, max_value=5000.0, step=1.0, key="p2_price")
            st.number_input("Call cap per seat / month (hard limit)", min_value=0.0, max_value=100000.0, step=5.0, key="p2_cap")
            caption("Calls above the pooled cap are not processed and not billed.")
        with pc[2]:
            md("**3. Usage-based**")
            st.number_input("Price per call (USD)", min_value=0.0, max_value=100.0, step=0.01, format="%.3f", key="p3_rate")
            caption("Pay per call only; no subscription. Illustrative default.")
        with pc[3]:
            md("**4. Hybrid / tiered**")
            st.selectbox("Load tier preset", ["Custom"] + list(TIERS), key="p4_preset", on_change=apply_hybrid_preset)
            st.number_input("Subscription per seat / month (USD)", min_value=0.0, max_value=5000.0, step=1.0, key="p4_price")
            st.number_input("Included calls per seat (pooled)", min_value=0.0, max_value=100000.0, step=5.0, key="p4_inc")
            st.number_input("Overage per extra call (USD)", min_value=0.0, max_value=100.0, step=0.01, format="%.3f", key="p4_over")

    params = get_params()
    results: Dict[str, Result] = {}
    for k in selected:
        r, e = run_model(k, params[k], seats, demand, costs)
        if e:
            bad(f"{MODEL_LABELS[k]}: {e}")
        else:
            results[k] = r
    if not results:
        return
    statuses = {k: status_for(r, val_in) for k, r in results.items()}

    cols = st.columns(len(results))
    for col, (k, r) in zip(cols, results.items()):
        with col:
            html(kpi_html(MODEL_LABELS[k], r, statuses[k]))

    md("#### Side-by-side comparison")
    keys = list(results)
    spec = [
        ("Monthly call volume (demand)", lambda r: num(r.demand)),
        ("Calls processed", lambda r: num(r.served)),
        ("Calls blocked by cap", lambda r: num(r.blocked)),
        ("Included calls (pooled)", lambda r: "n/a" if r.included is None else num(r.included)),
        ("Overage calls", lambda r: num(r.over_calls)),
        ("Subscription revenue", lambda r: money(r.sub_rev)),
        ("Usage / overage revenue", lambda r: money(r.use_rev)),
        ("Total monthly revenue", lambda r: money(r.revenue)),
        ("AI + speech cost", lambda r: money(r.ai_cost)),
        ("Hosting + support cost", lambda r: money(r.hosting)),
        ("Total direct cost", lambda r: money(r.direct)),
        ("Gross profit", lambda r: money(r.gp)),
        ("GROSS MARGIN (case costs only)", lambda r: pct(r.gm)),
        ("Human validation cost (what-if input)", lambda r: money(r.validation)),
        ("Gross profit incl. validation", lambda r: money(r.gp_v)),
        ("GROSS MARGIN incl. validation", lambda r: pct(r.gm_v)),
        ("Revenue per seat / month", lambda r: money(r.revenue / r.seats, 2)),
        ("Min monthly revenue for 75% (case costs)", lambda r: money(r.min_rev)),
        ("Min monthly revenue for 75% (incl. validation)", lambda r: money(r.min_rev_v)),
        ("Min price per seat for 75% (case costs)", lambda r: money(r.min_seat, 2)),
        ("Min price per seat for 75% (incl. validation)", lambda r: money(r.min_seat_v, 2)),
        ("Max validation cost per call before 75% is breached", lambda r: "already below" if (r.max_val_per_call is not None and r.max_val_per_call < 0) else money(r.max_val_per_call, 4)),
    ]
    rows = []
    for label, fn in spec:
        row = [label]
        for k in keys:
            cls = ""
            if label.startswith("GROSS MARGIN (case"):
                cls = "c-" + statuses[k][1]
            elif label.startswith("GROSS MARGIN incl"):
                g = results[k].gm_v
                cls = "c-na" if g is None else ("c-ok" if g >= TARGET_GM - 1e-9 else "c-fail")
            row.append((fn(results[k]), cls))
        rows.append(row)
    rows.append(["Status vs 75% target"] + [(statuses[k][0], "c-" + statuses[k][1]) for k in keys])
    html_table(["Metric"] + [MODEL_LABELS[k] for k in keys], rows)
    caption("Minimum price per seat = minimum monthly revenue / seats (the all-in equivalent for usage-based and hybrid models). "
            "'Provisional' means the case costs meet 75% but human validation cost is not quantified, so 75% is not claimed as achieved.")

    md("#### Margin chart")
    long = [{"Test": "Case costs only", "Model": MODEL_SHORT[k], "Margin": (r.gm or 0) * 100} for k, r in results.items()]
    if val_in > 0:
        long += [{"Test": "Incl. validation", "Model": MODEL_SHORT[k], "Margin": (r.gm_v or 0) * 100} for k, r in results.items()]
    chart_margin_bars(pd.DataFrame(long))


# =============================================================================
# TAB 2: STRESS TEST
# =============================================================================
TESTS = [  # (label, usage multiplier, AI cost multiplier, price multiplier)
    ("Base case", 1.0, 1.0, 1.0),
    ("2x usage", 2.0, 1.0, 1.0),
    ("3x usage", 3.0, 1.0, 1.0),
    ("AI cost +25%", 1.0, 1.25, 1.0),
    ("AI cost +50%", 1.0, 1.5, 1.0),
    ("AI cost +100%", 1.0, 2.0, 1.0),
    ("Price -10%", 1.0, 1.0, 0.9),
    ("Price -20%", 1.0, 1.0, 0.8),
]


def render_stress():
    st.subheader("Section 2 | Customer stress test and usage sensitivity")
    caption("Case figures are preserved. The editors below only change the scenario under test; presets restore the originals.")

    ref_rows = []
    for name in (PRESET_A, PRESET_B, PRESET_C):
        sc = SCENARIOS[name]
        d = monthly_calls(sc["agents"], sc["calls"], sc["basis"], sc["days"])
        h = agent_load(sc["calls"], sc["basis"], CASE_DURATION)[2]
        flag = "IMPOSSIBLE (> 24 h)" if h > 24 else ("Over shift" if h > SHIFT_HOURS else "Within 8-hour shift")
        basis_txt = f"{sc['calls']:g} calls per agent {sc['basis'].lower()}"
        ref_rows.append([name, str(sc["agents"]), basis_txt, f"{num(d)}", f"{d / sc['agents']:,.1f}", f"{h:.2f} h",
                         (flag, "c-fail" if h > 24 else ("c-warn" if h > SHIFT_HOURS else "c-ok")), sc["status"]])
    md("**Scenario reference (original figures, read-only)**")
    html_table(["Scenario", "Agents", "Usage", "Calls / month", "Calls / seat / month", "Call hours / agent / day", "Feasibility", "Data status"], ref_rows)
    callout("Flagged inconsistency: 60 calls x 25 minutes = 1,500 minutes = 25 hours per agent per day, which exceeds the 24 hours in a day "
            "(3.1x an 8-hour shift). Scenario B keeps the literal figures as a stress case; scenario C is an illustrative, "
            "conservative alternative.", "bad")

    st.radio("Scenario under test", PRESETS, key="s2_preset", horizontal=True, on_change=apply_s2_preset)
    scenario_header(st.session_state.s2_preset)
    e = st.columns(6)
    e[0].number_input("Agents", min_value=1, max_value=100000, step=1, key="s2_agents")
    e[1].radio("Calls entered", ["Per week", "Per day"], key="s2_basis", horizontal=True)
    e[2].number_input("Calls per agent", min_value=0.0, max_value=2000.0, step=1.0, key="s2_calls")
    e[3].number_input("Working days / month", min_value=1, max_value=31, step=1, key="s2_days")
    e[4].number_input("Avg call duration (min)", min_value=1.0, max_value=480.0, step=1.0, key="s2_duration")
    e[5].slider("Selling price adjustment (%)", min_value=-50, max_value=50, step=5, key="s2_price_adj")
    st.selectbox("Hybrid model in this test", HYBRID_MODES, key="s2_hybrid")
    caption("AI cost, hosting and validation cost are edited in the sidebar. Price adjustment applies to all seat prices, per-call prices and overage "
            "rates. The hybrid plan is chosen once at base usage (a customer who then grows stays on that plan).")

    seats = float(st.session_state.s2_agents)
    basis = st.session_state.s2_basis
    calls_in = float(st.session_state.s2_calls)
    duration = float(st.session_state.s2_duration)
    demand0 = monthly_calls(seats, calls_in, basis, float(st.session_state.s2_days))
    costs0 = current_costs(duration)
    val_in = costs0.validation_per_call
    price_mult = 1 + float(st.session_state.s2_price_adj) / 100.0

    kind, msg = load_message(calls_in, basis, duration)
    callout(msg, {"bad": "bad", "warn": "warn", "good": "good"}[kind])

    base_params = get_params()
    hyb_p, hyb_name = resolve_hybrid(st.session_state.s2_hybrid, base_params, seats, demand0)
    params = {**base_params, "hybrid": hyb_p}
    params = {k: scale_params(v, price_mult) for k, v in params.items()}
    caption(f"Hybrid plan used: {hyb_name}. Scenario volume: {num(demand0)} calls/month ({num(demand0 / seats, 1)} per seat).")

    # ---- run all tests x models
    res: Dict[Tuple[str, str], Result] = {}
    errors = []
    for label, um, am, pm in TESTS:
        for k in MODELS:
            r, err = run_model(k, scale_params(params[k], pm), seats, demand0 * um, costs0.with_ai_multiplier(am))
            if err:
                errors.append(f"{label} / {MODEL_LABELS[k]}: {err}")
            else:
                res[(label, k)] = r
    for er in errors[:3]:
        bad(er)
    if not res:
        return

    md("#### Base case by model")
    cols = st.columns(4)
    for col, k in zip(cols, MODELS):
        if ("Base case", k) in res:
            with col:
                html(kpi_html(MODEL_LABELS[k], res[("Base case", k)], status_for(res[("Base case", k)], val_in)))

    md("#### Gross margin under stress (case costs only)")
    rows = []
    for label, *_ in TESTS:
        row = [label]
        below = []
        for k in MODELS:
            r = res.get((label, k))
            b = res.get(("Base case", k))
            if r is None:
                row.append("error")
                continue
            if r.gm is None:
                row.append(("n/a", "c-na"))
                continue
            delta = "" if (label == "Base case" or b is None or b.gm is None) else f" ({(r.gm - b.gm) * 100:+.1f} pp)"
            okk = r.gm >= TARGET_GM - 1e-9
            row.append((pct(r.gm) + delta, "c-ok" if okk else "c-fail"))
            if not okk:
                below.append(MODEL_SHORT[k])
        row.append(", ".join(below) if below else "None")
        rows.append(row)
    html_table(["Test"] + [MODEL_LABELS[k] for k in MODELS] + ["Models below 75%"], rows)
    caption("Green = at or above 75% on case costs (provisional: validation not included). Red = below 75%. pp = percentage points versus base case.")

    md("#### Margin chart")
    long = [{"Test": label, "Model": MODEL_SHORT[k], "Margin": (res[(label, k)].gm or 0) * 100}
            for label, *_ in TESTS for k in MODELS if (label, k) in res]
    chart_margin_bars(pd.DataFrame(long))

    md("#### Revenue and cost changes")
    det = []
    for label, *_ in TESTS:
        for k in MODELS:
            r, b = res.get((label, k)), res.get(("Base case", k))
            if r is None or b is None:
                continue
            det.append({
                "Test": label, "Model": MODEL_SHORT[k],
                "Revenue": round(r.revenue, 2), "Revenue change": round(r.revenue - b.revenue, 2),
                "Direct cost": round(r.direct, 2), "Direct cost change": round(r.direct - b.direct, 2),
                "Gross profit": round(r.gp, 2),
                "Gross margin %": None if r.gm is None else round(r.gm * 100, 1),
                "Margin incl. validation %": None if r.gm_v is None else round(r.gm_v * 100, 1),
                "Meets 75%": "n/a" if r.gm is None else ("Yes" if r.gm >= TARGET_GM - 1e-9 else "NO"),
            })
    show_df(pd.DataFrame(det))

    md("#### Usage level at which each model breaches the 75% target")
    cmax = scan_limit(demand0 / seats)
    curve_rows, brow = [], []
    for k in MODELS:
        try:
            curve, iv = usage_scan(k, params[k], seats, costs0, cmax)
        except Exception as exc:
            brow.append([MODEL_LABELS[k], "error", str(exc), ""])
            continue
        curve_rows += [{"Model": MODEL_SHORT[k], "Calls": x, "Margin": g} for x, g in curve if g is not None]
        cur = demand0 / seats
        if iv and iv[0][0] < 0.5 and iv[0][1] < cmax - 1e-9:
            mult = f"{iv[0][1] / cur:,.2f}x current usage" if cur > 0 else "n/a"
        else:
            mult = "n/a"
        inside = any(lo - 1e-9 <= cur <= hi + 1e-9 for lo, hi in iv)
        brow.append([MODEL_LABELS[k], f"{cur:,.1f}", breach_text(iv, cmax), mult,
                     ("Meets 75% today (provisional)" if inside else "Below 75% today", "c-prov" if inside else "c-fail")])
    html_table(["Model", "Current calls / seat / month", "Where 75% is met", "Breach point vs current usage", "At current usage"], brow)
    caption(f"Scanned 0 to {cmax:,.0f} calls per seat per month on case costs only. Breach points are approximate. "
            "For usage-based pricing the target is met ABOVE a threshold, because hosting is a per-seat cost.")
    if curve_rows:
        chart_usage_curves(pd.DataFrame(curve_rows), demand0 / seats)


# =============================================================================
# TAB 3: COMPARISON AND RECOMMENDATION
# =============================================================================
QUAL = {  # affordability, predictability, ease of selling, scalability  (qualitative judgement)
    "per_seat": [("Moderate", "Fine for typical teams; heavy teams need a far higher flat price"), ("Strong", "Fixed bill"),
                 ("Strong", "One number"), ("Weak", "Cost grows with calls, revenue only with seats")],
    "seat_cap": [("Moderate", "Cheap base, but users lose calls above the cap"), ("Strong", "Fixed bill"),
                 ("Moderate", "Cap must be explained and defended"), ("Moderate", "Cost bounded, growth blocked")],
    "usage": [("Moderate", "Pay for use, but heavy users face big bills"), ("Weak", "Bill and revenue vary monthly"),
              ("Moderate", "Easy idea, hard to budget"), ("Strong", "Revenue follows cost")],
    "hybrid": [("Strong", "Plan sized to the customer; heavy users pay for volume"), ("Strong", "Fixed base per plan"),
               ("Moderate", "Three plans plus overage to explain"), ("Strong", "Seat fee and usage fee both scale")],
}
RATING_CLS = {"Strong": "c-ok", "Moderate": "c-prov", "Weak": "c-fail"}

PROS_CONS = {
    "per_seat": (["Simplest to sell and budget", "Predictable revenue"],
                 ["Heavy users erode margin quickly", "Light users subsidise heavy ones", "Hosting and AI costs both ignored in the price"]),
    "seat_cap": (["Bounds AI cost per seat", "Margin is protected by design"],
                 ["Hard stop interrupts call capture, Auron's core value", "Customers resent limits", "Unserved demand frustrates sales teams"]),
    "usage": (["Cost and revenue move together on AI cost", "Low entry price"],
              ["Unpredictable bills discourage use", "Hosting per seat is not covered at low usage", "Revenue is volatile"]),
    "hybrid": (["Predictable base plus fair usage charge", "Margin protected at every usage level", "Plans fit customer size"],
               ["More to explain than a flat price", "Needs metering and billing capability (proposed)", "Tier boundaries need review"]),
}


def render_recommendation():
    st.subheader("Section 3 | Pricing model comparison and recommendation")
    base_params = get_params()
    costs = current_costs(CASE_DURATION)
    val_in = costs.validation_per_call

    # live margin validation for A, B, C
    scen_res: Dict[Tuple[str, str], Result] = {}
    hyb_names = {}
    for name in (PRESET_A, PRESET_B, PRESET_C):
        sc = SCENARIOS[name]
        d = monthly_calls(sc["agents"], sc["calls"], sc["basis"], sc["days"])
        hp, hn = resolve_hybrid(AUTO_TIER, base_params, sc["agents"], d)
        hyb_names[name] = hn
        for k in MODELS:
            p = hp if k == "hybrid" else base_params[k]
            r, e = run_model(k, p, float(sc["agents"]), d, costs)
            if r:
                scen_res[(name, k)] = r

    md("#### Comparison matrix")
    caption("Gross margin is computed live from the calculator (current sidebar costs, Section 1 parameters, hybrid auto-fit tier). "
            "The other four criteria are qualitative judgements.")
    rows = []
    for k in MODELS:
        passes, parts = 0, []
        for name, tag in ((PRESET_A, "A typical"), (PRESET_B, "B heavy (literal)"), (PRESET_C, "C heavy (illustrative)")):
            r = scen_res.get((name, k))
            if r is None or r.gm is None:
                parts.append(f"{tag}: n/a")
                continue
            okk = r.gm >= TARGET_GM - 1e-9
            passes += okk
            blk = f" [{r.blocked / r.demand * 100:.0f}% of calls blocked]" if r.blocked > 0 and r.demand > 0 else ""
            parts.append(f"{tag}: {pct(r.gm)}{'' if okk else ' (below)'}{blk}")
        rating = "Strong" if passes == 3 else ("Moderate" if passes == 2 else "Weak")
        cell = Raw(f"<b>{rating}</b><br>" + "<br>".join(_html.escape(x) for x in parts))
        row = [MODEL_LABELS[k], (cell, RATING_CLS[rating])]
        for rt, why in QUAL[k]:
            row.append((Raw(f"<b>{rt}</b><br>{_html.escape(why)}"), RATING_CLS[rt]))
        rows.append(row)
    html_table(["Model", "Gross margin (live, case costs)", "Customer affordability", "Revenue predictability", "Ease of selling", "Scalability"], rows)
    caption("Margin rating: Strong = 75%+ in all three scenarios, Moderate = two, Weak = one or none. Scenario B uses the literal, operationally inconsistent figures.")

    md("#### Advantages and disadvantages")
    cols = st.columns(4)
    for col, k in zip(cols, MODELS):
        with col:
            md(f"**{MODEL_LABELS[k]}**")
            for t in PROS_CONS[k][0]:
                md(f"- + {t}")
            for t in PROS_CONS[k][1]:
                md(f"- - {t}")

    md("#### Recommendation for the US launch")
    html('<div class="callout good"><b>Hybrid / tiered pricing</b>: three per-seat plans (Starter, Growth, Scale), each with a pooled monthly call '
         'allowance and a metered overage rate, and annual committed-volume contracts for Scale. The earlier analysis was the starting '
         'hypothesis; the checks below test it against the calculator.</div>')
    st.markdown(esc(
        "- **Versus per-seat:** flat pricing cannot protect margin when calls per seat differ by 10x or more.\n"
        "- **Versus call cap:** it holds margin, but blocks calls, which breaks workflows and the product promise of capturing every conversation.\n"
        "- **Versus usage-only:** bills are unpredictable and hosting is not covered when usage per seat is low.\n"
        "- **Affordability and profitability:** light and typical teams pay a predictable, below-reference price; heavy teams pay for volume through a higher plan "
        "and overage, so cost recovery does not depend on one customer type. $120 is a reference, not a ceiling."))

    md("#### Validation with the calculator")
    caption("Design rule: seat price >= (hosting + AI cost x included calls) / 0.25, and overage rate >= AI cost / 0.25.")
    trows, all_pass = [], True
    for n, t in TIERS.items():
        cost_full = costs.hosting_per_seat + costs.ai_per_call * t["included"]
        gm_full = safe_div(t["price"] - cost_full, t["price"])
        floor = cost_full / MIN_REV_DIVISOR
        ov_gm = safe_div(t["overage"] - costs.ai_per_call, t["overage"])
        okk = gm_full is not None and ov_gm is not None and gm_full >= TARGET_GM - 1e-9 and ov_gm >= TARGET_GM - 1e-9
        all_pass &= okk
        trows.append([n, money(t["price"]), f"{t['included']:.0f}", money(t["overage"], 2), money(cost_full, 2), pct(gm_full),
                      money(floor, 2), money(0.25 * t["price"] - cost_full, 2), pct(ov_gm),
                      ("Pass" if okk else "FAIL", "c-ok" if okk else "c-fail")])
    html_table(["Tier (proposed)", "Price / seat", "Included calls", "Overage / call", "Direct cost / seat at full allowance", "Margin at full allowance",
                "75% price floor", "Headroom / seat for unquantified costs", "Overage margin", "75% test"], trows)

    srows = []
    min_gm = None
    for name in (PRESET_A, PRESET_B, PRESET_C):
        r = scen_res.get((name, "hybrid"))
        if not r:
            continue
        st_lbl, lvl = status_for(r, val_in)
        min_gm = r.gm if min_gm is None or (r.gm is not None and r.gm < min_gm) else min_gm
        srows.append([name, f"{hyb_names[name]} ({int(r.seats)} seats)", num(r.demand), num(r.over_calls), money(r.revenue), money(r.direct),
                      (pct(r.gm), "c-" + lvl), pct(r.gm_v), money(r.max_val_per_call, 4), (st_lbl, "c-" + lvl)])
    html_table(["Scenario", "Plan used", "Calls / month", "Overage calls", "Revenue", "Direct cost", "Gross margin (case costs)",
                "Margin incl. validation", "Max validation cost / call", "Status"], srows)
    if all_pass and min_gm is not None and min_gm >= TARGET_GM - 1e-9:
        if val_in > 0:
            callout(f"Validated on stated case costs plus your validation estimate: lowest scenario margin is {pct(min_gm)}.", "good")
        else:
            callout(f"Validated on the two stated case cost lines only: lowest scenario margin is {pct(min_gm)}. This is provisional, because human "
                    "validation cost is not quantified. If Oraczen staff perform validation and it costs more than the 'max validation cost per call' above, "
                    "margin falls below 75% and the plans must be re-priced.", "warn")
    else:
        callout("The recommendation does NOT hold under the current assumptions (see FAIL / red cells). Re-price the tiers or reduce included calls.", "bad")
    caption("Scenario B uses the literal, operationally inconsistent figures; it demonstrates margin protection, not a realistic customer bill.")


# =============================================================================
# TAB 4: GUARDRAILS
# =============================================================================
def render_guardrails():
    st.subheader("Section 4 | Pricing guardrails")
    html('<div class="proposed">PROPOSED commercial / product capabilities. They are NOT confirmed existing Auron features '
         'and would need to be built or contracted.</div>')
    html_table(["Guardrail (proposed)", "How it works", "Margin protection", "Workflow impact"], [
        ["Pooled monthly allowance", "Included calls are shared across all seats on the account", "Heavy agents are offset by light ones; fewer overage events", "None"],
        ["Usage alerts at 75 / 90 / 100%", "Admin and account manager are notified as the pool is used", "Early warning before overage", "None"],
        ["Overage billing", "Calls above the pool are billed at the plan's per-call rate", "Every extra call earns at least 76.9% direct margin", "No cutoff"],
        ["Optional usage budget + approval", "Admin sets a monthly overage budget; reaching it triggers an approval request", "Prevents bill shock and disputes", "Capture continues while approval is pending"],
        ["Upgrade recommendations", "After consistent months above allowance, suggest the lower-cost plan", "Moves customers to plans priced for their volume", "None"],
        ["Enterprise annual contract", "Committed monthly volume, quarterly true-up and review", "Locks in revenue; resets price when usage drifts", "None"],
    ])

    md("#### Demo 1 | Alerts, overage, budget and upgrade logic")
    costs = current_costs(CASE_DURATION)
    c = st.columns(5)
    c[0].selectbox("Plan", list(TIERS), key="g_tier")
    c[1].number_input("Seats", min_value=1, max_value=100000, step=1, key="g_seats")
    c[2].slider("Pooled allowance used (%)", min_value=0, max_value=300, step=5, key="g_pct")
    c[3].number_input("Overage budget (USD, 0 = none)", min_value=0.0, max_value=10000000.0, step=100.0, key="g_budget")
    c[4].number_input("Consecutive months above allowance", min_value=0, max_value=12, step=1, key="g_months")
    tier, seats = st.session_state.g_tier, float(st.session_state.g_seats)
    t = TIERS[tier]
    allowance = seats * t["included"]
    used = allowance * st.session_state.g_pct / 100.0
    parts = tier_bill(tier, seats, used)
    st.progress(min(st.session_state.g_pct, 100) / 100.0, text=esc(f"{num(used)} of {num(allowance)} pooled calls used ({st.session_state.g_pct}%)"))
    pctu = st.session_state.g_pct
    if pctu >= 100:
        callout("100% alert: pooled allowance exhausted. Calls keep being captured; overage billing applies.", "bad")
    elif pctu >= 90:
        callout("90% alert: allowance almost used. Notify the admin and account manager.", "warn")
    elif pctu >= 75:
        callout("75% alert: early warning sent to the admin.", "warn")
    else:
        callout("Usage is within the normal range. No alert.", "good")
    r, err = run_model("hybrid", tier_params(tier), seats, used, costs)
    if err:
        bad(err)
        return
    k = st.columns(4)
    k[0].metric("Overage calls", num(parts.over_calls))
    k[1].metric("Overage charge", money(parts.use, 2))
    k[2].metric("Total bill", money(r.revenue, 2))
    k[3].metric("Direct margin (case costs)", pct(r.gm))
    budget = float(st.session_state.g_budget)
    if budget > 0:
        if parts.use >= budget:
            callout(f"Budget reached ({money(parts.use, 2)} of {money(budget, 2)}): approval request sent to the admin. Capture is not interrupted.", "warn")
        else:
            caption(f"Overage budget used: {money(parts.use, 2)} of {money(budget, 2)}.")
    bills = {n: tier_bill(n, seats, used) for n in TIERS if tier_eligible(n, seats)}
    if not tier_eligible(tier, seats):
        warn(f"{tier} is outside its proposed seat range ({TIERS[tier]['min_seats']}-{TIERS[tier]['max_seats'] if TIERS[tier]['max_seats'] < 10**9 else 'no limit'}).")
    if bills:
        totals = {n: b.sub + b.use for n, b in bills.items()}
        best = min(totals, key=totals.get)
        cur_total = parts.sub + parts.use
        if best != tier and totals[best] < cur_total - 1e-6 and (st.session_state.g_months >= 2 or pctu > 110):
            callout(f"Upgrade recommendation (proposed): switch to {best}. Estimated bill {money(totals[best], 2)} versus {money(cur_total, 2)} today "
                    f"(saves {money(cur_total - totals[best], 2)} per month).", "good")
        elif best != tier and totals[best] < cur_total - 1e-6:
            caption(f"{best} would be cheaper ({money(totals[best], 2)}), but the trigger is two or more months above allowance or usage above 110%.")
        else:
            caption("Current plan is the lowest-cost eligible plan at this usage. No change recommended.")

    md("#### Demo 2 | Why pooling helps")
    p = st.columns(5)
    p[0].number_input("Seats ", min_value=1, max_value=10000, step=1, key="g2_seats")
    p[1].number_input("Heavy seats", min_value=0, max_value=10000, step=1, key="g2_heavy")
    p[2].number_input("Heavy calls / seat", min_value=0.0, max_value=100000.0, step=10.0, key="g2_hcalls")
    p[3].number_input("Light calls / seat", min_value=0.0, max_value=100000.0, step=10.0, key="g2_lcalls")
    p[4].number_input("Included calls / seat", min_value=0.0, max_value=100000.0, step=5.0, key="g2_inc")
    n, nh = int(st.session_state.g2_seats), min(int(st.session_state.g2_heavy), int(st.session_state.g2_seats))
    inc, hc, lc = float(st.session_state.g2_inc), float(st.session_state.g2_hcalls), float(st.session_state.g2_lcalls)
    per_seat_over = nh * max(0.0, hc - inc) + (n - nh) * max(0.0, lc - inc)
    pooled_over = max(0.0, nh * hc + (n - nh) * lc - n * inc)
    html_table(["Allowance type", "Overage calls", "Overage charge at $0.28"], [
        ["Per-seat allowance (not pooled)", num(per_seat_over), money(per_seat_over * 0.28, 2)],
        ["Pooled allowance (proposed)", num(pooled_over), money(pooled_over * 0.28, 2)],
    ])
    caption("Pooling lets light users' unused calls cover heavy users, so customers see fewer overage charges and fewer disputes.")

    md("#### Demo 3 | Enterprise annual contract with committed usage")
    q = st.columns(5)
    q[0].number_input("Seats  ", min_value=1, max_value=100000, step=1, key="g3_seats")
    q[1].number_input("Committed calls / month", min_value=0, max_value=100000000, step=1000, key="g3_commit")
    q[2].number_input("Month 1 actual calls", min_value=0, max_value=100000000, step=1000, key="g3_m1")
    q[3].number_input("Month 2 actual calls", min_value=0, max_value=100000000, step=1000, key="g3_m2")
    q[4].number_input("Month 3 actual calls", min_value=0, max_value=100000000, step=1000, key="g3_m3")
    s3, commit = float(st.session_state.g3_seats), float(st.session_state.g3_commit)
    months = [float(st.session_state.g3_m1), float(st.session_state.g3_m2), float(st.session_state.g3_m3)]
    sc_t = TIERS["Scale"]
    rows, tot_rev, tot_cost, tot_calls = [], 0.0, 0.0, 0.0
    for i, calls in enumerate(months, 1):
        over = max(0.0, calls - commit)
        rev = s3 * sc_t["price"] + over * sc_t["overage"]
        cost = calls * costs.ai_per_call + s3 * costs.hosting_per_seat
        tot_rev, tot_cost, tot_calls = tot_rev + rev, tot_cost + cost, tot_calls + calls
        rows.append([f"Month {i}", num(calls), pct(safe_div(calls, commit), 0), num(over), money(rev), money(cost), pct(safe_div(rev - cost, rev))])
    html_table(["Month", "Actual calls", "% of commitment", "Calls above commitment", "Revenue (Scale)", "Direct cost", "Direct margin"], rows)
    util = safe_div(tot_calls, commit * 3)
    if util is None:
        caption("Enter a commitment to see the quarterly review.")
    elif util > 1.2:
        callout(f"Quarterly review (proposed): usage is {pct(util, 0)} of commitment. Propose a higher committed volume and re-price.", "warn")
    elif util < 0.7:
        callout(f"Quarterly review (proposed): usage is only {pct(util, 0)} of commitment. Discuss right-sizing before renewal.", "warn")
    else:
        callout(f"Quarterly review (proposed): usage is {pct(util, 0)} of commitment, within the agreed band (70%-120%).", "good")
    caption(f"Quarter margin on case costs: {pct(safe_div(tot_rev - tot_cost, tot_rev))} (provisional: human validation not included).")


# =============================================================================
# TAB 5: CUSTOMER-FACING PRICING PAGE
# =============================================================================
PLAN_COPY = {
    "Starter": dict(value="Prove the value of structured conversation intelligence on your next customer calls.",
                    feats=["Structured decisions, risks and next steps from each call", "Insights linked to accounts and deals",
                           "Human-validated signals", "Usage alerts at 75 / 90 / 100% (proposed)"], cta="Start a pilot"),
    "Growth": dict(value="Give every rep and sales leader validated deal signals, risks and clear next steps.",
                   feats=["Everything in Starter", "Pooled call allowance shared across the team (proposed)",
                          "Usage alerts and upgrade recommendations (proposed)", "AI-assisted follow-ups and CRM updates"], cta="Choose Growth"),
    "Scale": dict(value="High-volume conversation intelligence with committed capacity and enterprise terms.",
                  feats=["Everything in Growth", "Annual contract with committed volume (proposed)",
                         "Quarterly usage and pricing review (proposed)", "Lowest overage rate and lowest price per included call"], cta="Talk to sales"),
}


def render_pricing_page():
    html('<div class="proposed">PROPOSED US LAUNCH PRICES: illustrative recommendations for the Oraczen case, NOT existing Auron prices.</div>')
    html('<div class="hero"><h1>Conversation intelligence that fits your team</h1>'
         '<p>Simple per-seat plans with a shared pool of calls. Auron turns every customer call into structured, human-validated signals.</p></div>')
    i = st.columns([1, 1, 2])
    i[0].number_input("Number of seats", min_value=1, max_value=100000, step=1, key="pg_seats")
    i[1].number_input("Expected calls per month (total)", min_value=0, max_value=100000000, step=100, key="pg_calls")
    seats, calls = float(st.session_state.pg_seats), float(st.session_state.pg_calls)
    i[2].markdown(" ")
    i[2].caption(esc(f"That is about {calls / seats:,.0f} calls per seat per month."))

    bills = {n: tier_bill(n, seats, calls) for n in TIERS}
    totals = {n: bills[n].sub + bills[n].use for n in TIERS}
    elig = [n for n in TIERS if tier_eligible(n, seats)] or list(TIERS)
    rec = min(elig, key=lambda n: totals[n])

    cols = st.columns(3)
    for col, (name, t) in zip(cols, TIERS.items()):
        cp = PLAN_COPY[name]
        b = bills[name]
        ribbon = '<div class="ribbon">RECOMMENDED FOR YOUR TEAM</div>' if name == rec else ""
        feats = "".join(f"<li>{_html.escape(f)}</li>" for f in cp["feats"])
        with col:
            html(
                f'<div class="plan {"rec" if name == rec else ""}">{ribbon}'
                f'<div class="nm">{name}</div><div class="seg">{_html.escape(t["segment"])}</div>'
                f'<div><span class="amt">{money(t["price"])}</span><span class="per"> per seat / month</span></div>'
                f'<div class="ln"><b>{t["included"]:.0f}</b> calls included per seat / month (pooled)</div>'
                f'<div class="ln"><b>{money(t["overage"], 2)}</b> per additional call</div>'
                f'<div class="val">{_html.escape(cp["value"])}</div><ul>{feats}</ul>'
                f'<div class="est">Your estimate<br><b>{money(totals[name], 2)}</b> / month<br>'
                f'<span style="color:#64748b">{num(b.included)} calls included, {num(b.over_calls)} extra = {money(b.use, 2)}</span></div></div>')
            if st.button(cp["cta"], key=f"cta_{name}"):
                st.session_state["_cta"] = name
    if st.session_state.get("_cta"):
        good(f"Demo only: you chose {st.session_state['_cta']}. No checkout is connected in this prototype.")

    md("#### Estimated monthly billing by plan")
    rows = []
    for name, t in TIERS.items():
        b = bills[name]
        fit = tier_eligible(name, seats)
        rows.append([name + (" (recommended)" if name == rec else ""), f"{t['min_seats']}-{t['max_seats'] if t['max_seats'] < 10**9 else 'no limit'} seats",
                     ("Yes", "c-ok") if fit else ("Outside range", "c-warn"), num(b.included), num(b.over_calls), money(b.sub, 2), money(b.use, 2),
                     (money(totals[name], 2), "c-ok" if name == rec else ""), money(totals[name] / seats, 2), money(safe_div(totals[name], calls), 3)])
    html_table(["Plan", "Proposed seat range", "Fits seat count", "Included calls (pooled)", "Additional calls", "Subscription",
                "Additional usage charge", "Estimated monthly bill", "Per seat", "Per call"], rows)

    if st.checkbox("Compare plans in detail", key="pg_compare"):
        html_table(["", "Starter", "Growth", "Scale"], [
            ["Price per seat / month"] + [money(TIERS[n]["price"]) for n in TIERS],
            ["Included calls per seat / month"] + [f"{TIERS[n]['included']:.0f}" for n in TIERS],
            ["Overage per additional call"] + [money(TIERS[n]["overage"], 2) for n in TIERS],
            ["Effective price per included call"] + [money(TIERS[n]["price"] / TIERS[n]["included"], 2) for n in TIERS],
            ["Target segment"] + [TIERS[n]["segment"] for n in TIERS],
            ["Proposed seat range"] + [f"{TIERS[n]['min_seats']}-{TIERS[n]['max_seats'] if TIERS[n]['max_seats'] < 10**9 else 'no limit'}" for n in TIERS],
            ["Pooled allowance, alerts, overage billing (proposed)", "Yes", "Yes", "Yes"],
            ["Upgrade recommendations (proposed)", "Yes", "Yes", "Yes"],
            ["Annual committed-volume contract (proposed)", "No", "Optional", "Yes"],
        ])

    html(f'<div class="callout"><b>Sales one-liner (proposed):</b> {_html.escape(SALES_SENTENCE)}</div>')

    if st.checkbox("Internal view: show Oraczen margin for this quote (hide from customers)", key="pg_internal"):
        costs = current_costs(CASE_DURATION)
        rows = []
        for name in TIERS:
            r, e = run_model("hybrid", tier_params(name), seats, calls, costs)
            if r:
                lbl, lvl = status_for(r, costs.validation_per_call)
                rows.append([name, money(r.revenue, 2), money(r.direct, 2), (pct(r.gm), "c-" + lvl), pct(r.gm_v), (lbl, "c-" + lvl)])
        html_table(["Plan", "Revenue", "Direct cost", "Direct margin (case costs)", "Margin incl. validation", "Status"], rows)
        caption("Internal only. Margin excludes human validation unless entered in the sidebar, so it is not actual gross margin.")


# =============================================================================
# TAB 6: FINANCIAL LOGIC AND VALIDATION
# =============================================================================
def render_logic():
    st.subheader("Section 6 | Financial logic and validation")
    md("#### Formulas used everywhere in this app")
    st.code(
        "Typical monthly calls      = Agents x Calls per week x 4.33\n"
        "Daily-basis monthly calls  = Agents x Calls per day x Working days\n"
        "AI and speech cost         = Monthly calls x $0.06\n"
        "Hosting and support        = Agents x $15\n"
        "Total direct cost          = AI cost + Hosting and support\n"
        "Revenue                    = Subscription revenue + Overage revenue\n"
        "Gross profit               = Revenue - Total direct cost\n"
        "Gross margin               = (Gross profit / Revenue) x 100\n"
        "Min revenue for 75% margin = Total direct cost / 0.25\n"
        "Total included calls       = Seats x Included calls per seat\n"
        "Overage calls              = Max(0, Actual calls - Total included calls)\n"
        "Overage revenue            = Overage calls x Overage price\n"
        "Margin incl. validation    = (Gross profit - Calls x validation cost per call) / Revenue",
        language="text")

    md("#### Documented case data vs added assumptions")
    case, assume = ("Case data", "tag tag-case"), ("Assumption", "tag")
    items = [
        ("AI + speech cost", "$0.06 per call at an average 25-minute call", case),
        ("Hosting + support", "$15 per user per month", case),
        ("Typical customer", "50 reps x 25 calls per rep per week", case),
        ("Heavy customer", "300 agents x 60 calls per agent per day, annual contract", case),
        ("Competitor price", "~$120 per user per month (marked 'assume' in the brief); reference only, not a ceiling", case),
        ("Target gross margin", "75% or more", case),
        ("Weeks per month", "4.33 (given for this analysis)", case),
        ("Working days per month", "22 (labelled assumption)", assume),
        ("Scenario C (15 calls per agent per day)", "Illustrative; not confirmed customer data", assume),
        ("Shift length / 5-day week / all seats active", "8 hours; used for realism checks and weekly-to-daily conversion", assume),
        ("Tier prices, allowances, overage rates, seat ranges", "Proposed US launch prices, not existing Auron prices", assume),
        ("Guardrails (alerts, budgets, upgrades, contracts)", "Proposed capabilities, not confirmed Auron features", assume),
        ("Human validation cost", "NOT quantified in the case; optional input, default $0", assume),
        ("Duration-based AI cost", "Alternative assumption; off by default", assume),
    ]
    html_table(["Item", "Value", "Status"], [[a, b, (Raw(f'<span class="{s[1]}">{s[0]}</span>'), "")] for a, b, s in items])

    md("#### Unquantified or excluded costs (not invented)")
    st.markdown(esc("Human validation (owner, effort per call and cost unknown), onboarding and CRM integration, support above the $15 allowance, storage and "
                    "retention, compliance (call-recording consent), payment fees, sales commission, discounts, free pilots and AI vendor price changes. "
                    "All margins here use only the two case cost lines unless a validation estimate is entered, so **they are not actual gross margin**."))

    md("#### Automated self-test (case figures, independent of sidebar edits)")
    case_costs = CostInputs(CASE_AI_COST, CASE_HOSTING, 0.0)

    def chk(name, got, exp, tol=1e-6):
        okk = got is not None and abs(got - exp) <= tol * max(1.0, abs(exp))
        return [name, num(got, 4) if got is not None else "n/a", num(exp, 4), ("PASS" if okk else "FAIL", "c-ok" if okk else "c-fail")]

    rows = []
    try:
        a_calls = monthly_calls(50, 25, "Per week", 22)
        b_calls = monthly_calls(300, 60, "Per day", 22)
        c_calls = monthly_calls(300, 15, "Per day", 22)
        ra = compute("per_seat", {"price": 120.0}, 50, a_calls, case_costs)
        rb = compute("per_seat", {"price": 120.0}, 300, b_calls, case_costs)
        rg = compute("hybrid", tier_params("Growth"), 50, a_calls, case_costs)
        rs = compute("hybrid", tier_params("Scale"), 300, b_calls, case_costs)
        rc = compute("hybrid", tier_params("Scale"), 300, c_calls, case_costs)
        rows = [
            chk("Typical monthly calls", a_calls, 5412.5),
            chk("Typical AI cost", ra.ai_cost, 324.75),
            chk("Typical total direct cost", ra.direct, 1074.75),
            chk("Typical minimum revenue for 75%", ra.min_rev, 4299.0),
            chk("Typical gross margin at $120 flat", ra.gm, 0.820875),
            chk("Heavy (literal) monthly calls", b_calls, 396000.0),
            chk("Heavy (literal) AI cost", rb.ai_cost, 23760.0),
            chk("Heavy (literal) total direct cost", rb.direct, 28260.0),
            chk("Heavy (literal) gross margin at $120 flat", rb.gm, 0.215),
            chk("Heavy literal call hours per agent per day", agent_load(60, "Per day", 25)[2], 25.0),
            chk("Growth plan, typical: revenue", rg.revenue, 4950.0),
            chk("Growth plan, typical: gross margin", rg.gm, 0.7828787879, 1e-5),
            chk("Scale plan, heavy literal: revenue", rs.revenue, 122460.0),
            chk("Scale plan, heavy literal: gross margin", rs.gm, 0.769231, 1e-5),
            chk("Scale plan, scenario C: gross margin", rc.gm, 0.794083, 1e-5),
        ]
    except Exception as exc:
        bad(f"Self-test could not run: {exc}")
    if rows:
        html_table(["Check", "App result", "Expected", "Result"], rows)
        if all(r[3][0] == "PASS" for r in rows):
            good("All self-tests pass: formulas are consistent with the case figures.")
        else:
            bad("At least one self-test failed. Review the calculation engine.")


# =============================================================================
# MAIN
# =============================================================================
def safe_render(fn, name: str):
    try:
        fn()
    except Exception as exc:  # keep the demo alive and explain what failed
        st.error(f"{name} could not be displayed: {exc}")


def main():
    html(CSS)
    html('<div class="hero"><h1>Auron: Pricing an AI Product</h1>'
         '<p>Oraczen APM Case 6 prototype | margin calculator, stress test, recommendation, guardrails and US pricing page</p></div>')
    render_sidebar()
    tabs = st.tabs(["1 Margin calculator", "2 Stress test", "3 Comparison and recommendation",
                    "4 Guardrails", "5 US pricing page", "6 Financial logic"])
    with tabs[0]:
        safe_render(render_calculator, "Margin calculator")
    with tabs[1]:
        safe_render(render_stress, "Stress test")
    with tabs[2]:
        safe_render(render_recommendation, "Comparison and recommendation")
    with tabs[3]:
        safe_render(render_guardrails, "Guardrails")
    with tabs[4]:
        safe_render(render_pricing_page, "Pricing page")
    with tabs[5]:
        safe_render(render_logic, "Financial logic")


main()
