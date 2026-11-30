# PL1 Amendment 5, note 1 (2026-11-29, written before any kimi run; the owner chose the substitute)

**What happened.** `moonshotai/kimi-k2`, named in Amendment 5 A3 for stage `U0m-kimi`, was in OpenRouter's public model list at 09:24 (+07) on 2026-11-29: the dry-run freeze read 0.57 / 2.3. By the afternoon it was no longer listed, and `paid_run_freeze write` refused it ("no valid price"). The listed Kimi models were `kimi-k2-0905`, `kimi-k2.5`, `kimi-k2.6`, `kimi-k2.7-code`, `kimi-k3`, `kimi-k3.1-pro` and `kimi-latest`.

**The change (the owner's choice, 2026-11-29): stage `U0m-kimi` runs `moonshotai/kimi-k2-0905`** at its list price of 0.6 / 2.5 per million tokens. The stage name, the key limit and ceiling (1.30), the seeds (5000-5013), the commit (`ae3dc529`) and every rule (B1-B4, the order and stop rules) are unchanged.

**Estimate.** From U0c's mean tokens per run (42.8k in, 13.8k out): about $0.060 per run, about $0.84 for 14 runs, within 1.30 / 1.5.

**What it means for reporting.**
- `kimi-k2-0905` is reported under its own name and is not treated as the model of the R3 Thai tool test (R0119, R0120, `moonshotai/kimi-k2`).
- No result of either is carried over to the other.
- `moonshotai/kimi-k2` itself is recorded as not run in U0m: withdrawn from the list before its stage.
