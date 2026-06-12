# Multimodal Clinical Fusion with Safety Escalation

### ▶ **[Try it live →](https://harry-potter20.github.io/safe-clinical-fusion-demo/)** &nbsp; *(interactive, no install)*

A tiny, self-contained demonstration of **clinical decision support that is safe by
construction** — for low-resource healthcare settings. It fuses
per-modality signals, quantifies disagreement, escalates to a clinician on
contraindications, refuses to over-recommend, hash-signs every output for audit, and
**degrades gracefully when modalities are missing**.

```bash
python demo.py
```
**Pure Python standard library.** No dependencies, no GPU, no data, no network. One file.

**Or just open [`index.html`](index.html) in a browser** — the same fusion → escalation →
audit logic as a **clickable patient card** (move sliders, watch the recommendation,
escalation, and hash update live). No install, no server — built this way because clinicians
don't use terminals.

> Reference demonstration of *one capability* — not a product, not clinically validated,
> not deployed. The per-modality probabilities are **illustrative**; the point is the
> safety architecture that wraps whatever models produce them.

## What it shows (6 cases — breast cancer is multi-biomarker, not just HER2)
| Case | Profile | Behavior |
|---|---|---|
| 1 | HER2+ | trastuzumab + lapatinib, hash-signed |
| 2 | HER2+ **and** ER+, LVEF 38% | **two co-occurring lines** (anti-HER2 + endocrine); HER2 drugs **⚠ escalated** (cardiotoxicity) |
| 3 | germline BRCA+ | **olaparib** (PARP) + **pembrolizumab** (the receptors are negative → also triple-negative); IO **⚠ escalated** (autoimmune history) |
| 4 | triple-negative (HER2−/ER−/PR−) | **pembrolizumab** — derived from all-receptor-negative |
| 5 | premenopausal ER+ | tamoxifen OK; aromatase inhibitors **⚠ escalated** (ineffective premenopausal) |
| 6 | no molecular data | **no therapy** — escalates for biomarker testing (**graceful degradation**, flagged not crashed) |

HER2 is fused from imaging + pathology + genomics (with a disagreement/uncertainty score);
ER/PR/BRCA are passed as their own per-biomarker confidences. A patient can match **several
indications at once** (HER2+ ∧ ER+ → both lines), and triple-negative is derived only when
HER2, ER *and* PR are all measured and negative.

The four properties that matter more than any single accuracy number:
1. **Cross-modal fusion** — re-normalises over *present* modalities (so a missing one is simply absent).
2. **Safety by construction** — contraindications (incl. *missing data*) escalate; a negative call yields no therapy.
3. **Auditability** — every recommendation carries a SHA-256 hash; the renderer refuses a tampered object.
4. **Graceful degradation** — clinical history alone still yields a flagged recommendation, never a crash.

## Why this design
In many low-resource clinics the only available modality is the patient's history. A system
that *requires* imaging + pathology + genomics is useless there. So absence is first-class:
the fuser works with whatever exists, and the safety layer surfaces what's missing rather
than silently proceeding. The reasoning core is deterministic and rule-based; a language
model can slot in behind the same contract (no free-text medical fields) without touching
the safety core.

## What this is NOT
This demo is **weighted-mean fusion + a rules engine + a hash** — deliberately simple, so
you can read it in one sitting. The interesting *results* (e.g. a genomic-panel encoder
where HER2 prediction goes from chance to AUROC 0.77 once you encode ERBB2 *copy-number*
rather than point mutations; a first on-population result on real Sub-Saharan African MRI)
come from separate work on public/Western cohorts + one African dataset — not from this
file. This is the safety *plumbing*, shown honestly.

## License
MIT — see [LICENSE](LICENSE). (Copyright holder is set to "ERYON"; change it to your legal
name/entity if you prefer.)
