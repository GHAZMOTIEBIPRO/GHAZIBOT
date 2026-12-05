# Cost report — cycle 1

## Paid services (ACTUAL)
0 SAR. No subscription, API purchase or paid model was used. The Cost Guard (`engines/control.py`) refuses any
paid call while `configs/budget.json` says 0.

## Compute (ACTUAL, measured)
| Video | Length | Render wall time (4 CPU cores) | File |
|---|---|---|---|
| gk-001-count-apples | 28.2 s | 49 s | 3.8 MB |
| gk-002-planets | 46.9 s | 76 s | 5.2 MB |
| gk-003-tower-together | 34.0 s | 56 s | 5.0 MB |

## Running costs (ESTIMATE — the project is not "free")
| Item | Estimate | Note |
|---|---|---|
| Electricity, home PC rendering 3 videos/day | ≈ 0.1 kWh/day → well under 1 SAR/month | 3 × ~1–2 min at ~150 W; plus idle time if the PC stays on for the scheduler (≈ 50–100 W × 24 h ≈ 36–72 kWh/month ≈ 6–13 SAR/month at ~0.18 SAR/kWh). |
| Small VPS for dashboard + worker (optional) | ≈ 20–40 SAR/month | 2 vCPU/4 GB is enough for CPU rendering at this volume. |
| GitHub Actions | 0 for public repos; private repos use the free minutes quota | CI renders all scripts (~4 min/run). |
| YouTube Data API | 0 money; quota-limited | 10,000 units/day default. |
| Your time | review of each video before publishing | Required by policy in this project. |

Electricity tariff and hardware wattage are assumptions; replace them with your bill/hardware to make this ACTUAL.
