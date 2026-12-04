"""Reproducible comparison: our gamma flip/walls vs Edge-GEX-Lab and traders-edge-mcp on one synthetic chain.

Usage (external clones are local research copies, never imported by production code):
  python research/omega/compare_gex.py --edge /tmp/oss/simonro_Edge-GEX-Lab \
      --traders-edge /tmp/oss/jsconiers_traders-edge-mcp --out docs/omega/compare_gex_result.json
Fixture: deterministic synthetic SPXW-like 0DTE chain (no market data). Same reference, OI, IV, time and
contract size in every engine; rate 0 everywhere unless stated.
"""
from __future__ import annotations

import argparse
import ast
import json
import sys
from pathlib import Path

import numpy as np

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))

from options_radar import free_gamma_engine, gamma_sweep, spx_intelligence_shadow

REF, YEARS, STEP = 6800.0, 3 / (365 * 24), 0.5


def fixture() -> list[dict]:
    rng = np.random.default_rng(20261205)
    rows = []
    for k in np.arange(6660, 6945, 5.0):
        iv = 0.12 + 0.6 * ((k - REF) / REF) ** 2 * 100  # mild smile
        put_oi = float(int(4000 * np.exp(-((k - 6760) / 40) ** 2) + rng.integers(0, 200)))
        call_oi = float(int(3000 * np.exp(-((k - 6850) / 45) ** 2) + rng.integers(0, 200)))
        for typ, oi in (("PUT", put_oi), ("CALL", call_oi)):
            rows.append({"contract": f"SPXW{typ[0]}{int(k)}", "root": "SPXW", "expiry": "2026-12-04", "type": typ,
                         "strike": float(k), "iv": iv, "years": YEARS, "open_interest": oi, "contract_size": 100.0,
                         "open_interest_date": "2026-12-03", "greeks_source": "model_black76_forward"})
    return rows


def _gamma(k, iv):
    d1 = (np.log(REF / k) + 0.5 * iv * iv * YEARS) / (iv * np.sqrt(YEARS))
    return float(np.exp(-0.5 * d1 * d1) / (np.sqrt(2 * np.pi) * REF * iv * np.sqrt(YEARS)))


def ours(rows):
    for r in rows:
        r["gamma"] = _gamma(r["strike"], r["iv"])
    shadow = spx_intelligence_shadow.assess(rows, root="SPXW", expiry="2026-12-04", reference=REF,
                                            reference_kind="implied_forward", expected_oi_date="2026-12-03",
                                            complete_chain=True)
    sweep = gamma_sweep.sweep(rows, REF, step=STEP, band=0.05)
    static_rows = [{"strike": r["strike"], "signed_gex_proxy": (1 if r["type"] == "CALL" else -1) * r["gamma"]
                    * r["open_interest"] * 100 * REF * REF * 0.01} for r in rows]
    return {"call_wall": shadow["call_wall"], "put_wall": shadow["put_wall"], "flip_crossings": sweep["crossings"],
            "regime": sweep["regime"], "legacy_static_cumulative_flip": free_gamma_engine._gamma_flip(static_rows)}


def edge(path, rows):
    sys.path.insert(0, str(path))
    from gexlab.engine import gex  # type: ignore

    grid = gex.sweep_grid("SPX", REF)
    grid = grid[(grid >= REF * 0.95) & (grid <= REF * 1.05)]  # same ±5% band as ours (their default is ±10%)
    arr = gex.GexArrays(np.array([r["strike"] for r in rows]), np.full(len(rows), YEARS),
                        np.array([r["iv"] for r in rows]),
                        np.array([(1 if r["type"] == "CALL" else -1) * r["open_interest"] * 100 for r in rows]))
    by = {}
    for r in rows:
        d = by.setdefault(r["strike"], {"strike": r["strike"], "call_gex": 0.0, "put_gex": 0.0})
        v = r["gamma"] * r["open_interest"] * 100 * REF * REF * 0.01
        d["call_gex" if r["type"] == "CALL" else "put_gex"] += v if r["type"] == "CALL" else -v
    cw, pw = gex.walls(list(by.values()), REF)
    net = sum(d["call_gex"] + d["put_gex"] for d in by.values())
    gross = sum(abs(d["call_gex"]) + abs(d["put_gex"]) for d in by.values())
    return {"call_wall": cw, "put_wall": pw, "flip_crossings": [round(x, 2) for x in gex.zero_crossings(grid, gex.total_gex_at(grid, arr))],
            "regime": gex.regime(net, gross)}


def traders_edge(path, rows, rate=0.0):
    """Their pure functions only, extracted by name (the MCP server, brokers and network are never loaded)."""
    src = (Path(path) / "traders_edge_mcp.py").read_text(encoding="utf-8")
    wanted = {"_norm_pdf", "_gamma_at", "_gamma_flip", "_max_pain", "_expected_move"}
    nodes = [n for n in ast.parse(src).body if isinstance(n, ast.FunctionDef) and n.name in wanted]
    ns = {"np": np, "Optional": object, "RISK_FREE": rate, "CONTRACT_MULT": 100, "math": __import__("math")}
    exec(compile(ast.Module(body=nodes, type_ignores=[]), "traders_edge_extract", "exec"), ns)  # noqa: S102
    comp = {"K": np.array([r["strike"] for r in rows]), "isc": np.array([r["type"] == "CALL" for r in rows]),
            "oi": np.array([r["open_interest"] for r in rows]), "iv": np.array([r["iv"] for r in rows]),
            "T": np.full(len(rows), YEARS)}
    opts = [{"strike": r["strike"], "cp": r["type"][0], "oi": r["open_interest"]} for r in rows]
    return {"nearest_flip_grid_pm10pct_81pts": ns["_gamma_flip"](REF, comp), "max_pain": ns["_max_pain"](opts),
            "rate": rate}


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--edge", type=Path, required=True)
    ap.add_argument("--traders-edge", type=Path, required=True)
    ap.add_argument("--out", type=Path)
    a = ap.parse_args()
    rows = fixture()
    result = {"fixture": {"reference": REF, "years": YEARS, "contracts": len(rows), "step": STEP},
              "ours": ours(rows), "edge_gex_lab@cda0125537b0": edge(a.edge, rows),
              "traders_edge_mcp@22576f237187": traders_edge(a.traders_edge, rows),
              "traders_edge_mcp@22576f237187_their_rate": traders_edge(a.traders_edge, rows, rate=0.043)}
    text = json.dumps(result, indent=1, ensure_ascii=False, default=float)
    if a.out:
        a.out.parent.mkdir(parents=True, exist_ok=True)
        a.out.write_text(text + "\n", encoding="utf-8")
    print(text)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
