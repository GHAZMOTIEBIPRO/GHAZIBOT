"""Zero-gamma ("gamma flip") by full revaluation over a fixed price grid, never from static strike sums.

Adapted from Edge-GEX-Lab (https://github.com/simonro/Edge-GEX-Lab, commit cda0125537b0, file
gexlab/engine/gex.py: `total_gex_at`, `zero_crossings`; NEUTRAL_FRAC from gexlab/config.py).
Copyright (c) Edge-GEX-Lab contributors, MIT License:

  Permission is hereby granted, free of charge, to any person obtaining a copy of this software and
  associated documentation files (the "Software"), to deal in the Software without restriction, including
  without limitation the rights to use, copy, modify, merge, publish, distribute, sublicense, and/or sell
  copies of the Software, and to permit persons to whom the Software is furnished to do so, subject to the
  following conditions: The above copyright notice and this permission notice shall be included in all
  copies or substantial portions of the Software. THE SOFTWARE IS PROVIDED "AS IS", WITHOUT WARRANTY OF
  ANY KIND, EXPRESS OR IMPLIED.

Changes here: Black-76 on an implied forward with rate 0 (the same gamma formula as Black-Scholes with
r = q = 0), each contract's own shares per contract instead of a constant, every crossing returned (several
roots are possible), and the grid/band stated in the output. Model: calls +, puts - (an assumption about
dealer positioning, not observed inventory). IV, OI and time are frozen while the reference moves.
"""
from __future__ import annotations

import math
from typing import Any

import numpy as np

NEUTRAL_FRAC = 0.02  # |net| under 2% of gross at the reference: MIXED (Edge-GEX-Lab's neutral threshold)
_INV_SQRT_2PI = 1.0 / math.sqrt(2.0 * math.pi)


def total_at(levels: np.ndarray, strike: np.ndarray, years: np.ndarray, iv: np.ndarray,
             weight: np.ndarray) -> np.ndarray:
    """Signed exposure (per 1% move) at each hypothetical reference level; weight = sign x OI x size."""
    levels = np.asarray(levels, dtype=float)
    if strike.size == 0:
        return np.zeros(levels.shape[0])
    sig_sqrt_t = iv * np.sqrt(years)
    half_var_t = 0.5 * iv * iv * years
    s = levels[:, None]
    d1 = (np.log(s) - np.log(strike) + half_var_t) / sig_sqrt_t
    gamma = _INV_SQRT_2PI * np.exp(-0.5 * d1 * d1) / (s * sig_sqrt_t)
    return (gamma * weight).sum(axis=1) * levels ** 2 * 0.01


def zero_crossings(grid: np.ndarray, values: np.ndarray) -> list[float]:
    """Every sign change along the grid (linear interpolation; an exact zero or plateau between opposite
    signs is reported once at its midpoint; a touch or a zero run at either end is not a crossing)."""
    grid, values = np.asarray(grid, dtype=float), np.asarray(values, dtype=float)
    out: list[float] = []
    i, n = 0, values.shape[0]
    while i < n - 1:
        va = values[i]
        if va == 0:
            i += 1
            continue
        j = i + 1
        while j < n and values[j] == 0:
            j += 1
        if j >= n:
            break
        vb = values[j]
        if (va > 0) != (vb > 0):
            out.append(float(grid[i] + (grid[j] - grid[i]) * va / (va - vb)) if j == i + 1
                       else float(0.5 * (grid[i + 1] + grid[j - 1])))
        i = j
    return out


def sweep(rows: list[dict[str, Any]], reference: float, *, step: float, band: float = 0.05) -> dict[str, Any]:
    """Flip search on [reference x (1 - band), reference x (1 + band)] at a fixed step.

    rows need strike, type (CALL/PUT), iv, years, open_interest, contract_size; invalid rows are skipped.
    """
    valid = [r for r in rows if r.get("type") in ("CALL", "PUT") and all(
        isinstance(r.get(k), (int, float)) and math.isfinite(r[k]) and r[k] > 0
        for k in ("strike", "iv", "years", "open_interest", "contract_size"))]
    out = {"method": "full_revaluation_fixed_grid", "band": band, "step": step, "contracts": len(valid),
           "crossings": [], "nearest": None, "regime": None}
    if not valid or not reference > 0 or not step > 0:
        return {**out, "reason": "NO_VALID_INPUT"}
    strike = np.array([r["strike"] for r in valid], dtype=float)
    years = np.array([r["years"] for r in valid], dtype=float)
    iv = np.array([r["iv"] for r in valid], dtype=float)
    weight = np.array([(1 if r["type"] == "CALL" else -1) * r["open_interest"] * r["contract_size"]
                       for r in valid], dtype=float)
    start = math.ceil(reference * (1 - band) / step) * step
    grid = start + step * np.arange(math.floor((reference * (1 + band) - start) / step + 1e-9) + 1)
    crossings = [round(x, 2) for x in zero_crossings(grid, total_at(grid, strike, years, iv, weight))]
    at_ref = total_at(np.array([reference]), strike, years, iv, weight)[0]
    gross = total_at(np.array([reference]), strike, years, iv, np.abs(weight))[0]
    regime = "MIXED" if gross <= 0 or abs(at_ref) < NEUTRAL_FRAC * gross else ("POSITIVE" if at_ref > 0 else "NEGATIVE")
    nearest = min(crossings, key=lambda z: (abs(z - reference), z)) if crossings else None
    return {**out, "crossings": crossings, "nearest": nearest, "regime": regime,
            "net_at_reference": float(at_ref), "gross_at_reference": float(gross)}
