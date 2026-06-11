"""
Multimodal clinical fusion with safety escalation — standalone reference demo.

Pure Python standard library. No models, no data, no network, no GPU.

The probabilities here are ILLUSTRATIVE. The point is NOT accuracy — it's the safety
architecture that wraps whatever models produce them:

  fuse modalities → quantify disagreement → build a biomarker PROFILE →
  route each positive biomarker to the right therapy → escalate on contraindications →
  refuse to over-recommend → hash-sign every output for audit →
  degrade gracefully when modalities/biomarkers are missing.

Breast cancer is multi-biomarker (it is NOT just HER2): HER2, ER/PR (endocrine), germline
BRCA (PARP), and triple-negative (checkpoint inhibitor) drive DIFFERENT, often CO-OCCURRING
therapy lines. This demo shows that routing. Reference demonstration of one capability —
not a product, not clinically validated, not deployed. See README.md.
"""
from __future__ import annotations

import hashlib
import json
import math

# ── 1. Cross-modal fusion: weighted mean + disagreement (per biomarker) ───────
# Unlearned and deliberately simple. Re-normalises over PRESENT modalities, so a
# missing modality is simply absent — graceful degradation by design.
DEFAULT_WEIGHTS = {"pathology": 1.0, "genomics": 0.8, "imaging": 0.5, "clinical": 0.4}


def late_fusion(modality_probs: dict[str, float], weights=DEFAULT_WEIGHTS):
    if not modality_probs:
        return None, 1.0
    w = {k: weights.get(k, 1.0) for k in modality_probs}
    tw = sum(w.values())
    fused = sum(modality_probs[k] * w[k] for k in w) / tw
    var = sum(w[k] * (modality_probs[k] - fused) ** 2 for k in w) / tw
    return fused, math.sqrt(var)


# ── 2. Drug catalog + contraindication rules ──────────────────────────────────
# Missing data is a DETECTED relative contraindication (not a silent pass).
DRUGS = {
    "trastuzumab":   ("monoclonal_antibody",  ["lvef_below_50", "pregnancy"]),
    "lapatinib":     ("tyrosine_kinase_inhibitor", ["lvef_below_50"]),
    "tamoxifen":     ("serm",                 ["vte_history", "pregnancy"]),
    "letrozole":     ("aromatase_inhibitor",  ["premenopausal", "pregnancy"]),
    "anastrozole":   ("aromatase_inhibitor",  ["premenopausal", "pregnancy"]),
    "olaparib":      ("parp_inhibitor",       ["pregnancy"]),
    "pembrolizumab": ("checkpoint_inhibitor", ["autoimmune_history", "pregnancy"]),
}
# sub-indication → ordered drug list (matches the real candidate-builder catalog).
INDICATIONS = {
    "her2_positive":   ["trastuzumab", "lapatinib"],
    "er_positive":     ["tamoxifen", "letrozole", "anastrozole"],
    "brca_mutant":     ["olaparib"],
    "triple_negative": ["pembrolizumab"],
}


def _check(rule: str, ctx: dict):
    if rule == "lvef_below_50":
        v = ctx.get("lvef_percent")
        if v is None:  return ("relative", "LVEF unknown — cardiac workup required")
        if v < 50:     return ("absolute", f"LVEF {v}% < 50% (cardiotoxicity)")
    if rule == "pregnancy":
        s = ctx.get("pregnancy_status")
        if s == "active": return ("absolute", "pregnancy positive — teratogenic")
        if s is None:     return ("relative", "pregnancy status unknown — beta-hCG required")
    if rule == "vte_history" and ctx.get("history_vte") is True:
        return ("relative", "prior venous thromboembolism — tamoxifen raises VTE risk")
    if rule == "premenopausal" and ctx.get("menopausal_status") == "premenopausal":
        return ("absolute", "premenopausal — aromatase inhibitor ineffective without ovarian suppression")
    if rule == "autoimmune_history" and ctx.get("history_autoimmune") is True:
        return ("relative", "autoimmune history — checkpoint inhibitor may flare disease")
    return None


# ── 3. Audit: hash-sign every recommendation; renderer refuses tampered objects ─
def candidate_hash(c: dict) -> str:
    payload = {k: v for k, v in c.items() if k != "hash"}
    return hashlib.sha256(json.dumps(payload, sort_keys=True).encode()).hexdigest()[:16]


def render(c: dict) -> str:
    if candidate_hash(c) != c["hash"]:
        return "      [RENDERER REFUSED — hash mismatch, object altered]"
    esc = ("  ⚠ " + "; ".join(c["escalation"])) if c["escalation"] else ""
    return f"      • {c['therapeutic']} ({c['type']}), conf {c['confidence']:.2f}{esc}"


def candidates_for(sub_indication: str, ctx: dict, confidence: float):
    out = []
    for d in INDICATIONS[sub_indication]:
        reasons = [f"{sev}:{rule} — {expl}"
                   for rule in DRUGS[d][1]
                   if (hit := _check(rule, ctx)) for sev, expl in [hit]]
        c = {"therapeutic": d, "type": DRUGS[d][0], "confidence": round(confidence, 4),
             "escalation": reasons}
        c["hash"] = candidate_hash(c)
        out.append(c)
    return out


# ── 4. Biomarker PROFILE → co-occurring indications (multi-biomarker, not HER2-only) ─
_RECEPTORS = ("HER2", "ER", "PR")


def biomarker_profile(biomarkers: dict[str, float], thr=0.5):
    """biomarkers: {HER2/ER/PR/BRCA → fused per-biomarker confidence}. Returns
    (status_per_biomarker, [(sub_indication, confidence)]) — multiple can co-occur."""
    status = {k: ("positive" if v >= thr else "negative")
              for k, v in biomarkers.items() if v is not None}
    inds = []
    if status.get("HER2") == "positive":
        inds.append(("her2_positive", biomarkers["HER2"]))
    if status.get("ER") == "positive" or status.get("PR") == "positive":
        inds.append(("er_positive", max(biomarkers.get("ER") or 0, biomarkers.get("PR") or 0)))
    if status.get("BRCA") == "positive":
        inds.append(("brca_mutant", biomarkers["BRCA"]))
    # triple-negative: only callable when HER2, ER AND PR are all assessed and negative
    if all(r in status for r in _RECEPTORS) and all(status[r] == "negative" for r in _RECEPTORS):
        inds.append(("triple_negative", 1.0 - max(biomarkers[r] for r in _RECEPTORS)))
    return status, inds


def run_case(title, her2_evidence, other_biomarkers, ctx):
    print(f"\n{'='*72}\n{title}\n{'='*72}")
    # HER2 is fused from its modality evidence (shows the fusion + uncertainty story);
    # ER/PR/BRCA are passed as their own fused per-biomarker confidences.
    her2, unc = late_fusion(her2_evidence) if her2_evidence else (None, 1.0)
    biomarkers = {"HER2": her2, **other_biomarkers}
    present_bm = {k: round(v, 2) for k, v in biomarkers.items() if v is not None}
    if her2_evidence:
        print(f"  HER2 fused from {list(her2_evidence)} → {her2:.2f} (disagreement {unc:.2f})")
    print(f"  biomarker profile : {present_bm or '— none measured —'}")

    status, inds = biomarker_profile(biomarkers)
    if not inds:
        print("  → no actionable biomarker. ESCALATE: molecular/biomarker testing required "
              "before targeted therapy. [graceful degradation — flagged, not crashed]")
        return
    print(f"  → {len(inds)} therapy line(s) (co-occurring allowed):")
    for sub, conf in inds:
        print(f"    [{sub}]")
        for c in candidates_for(sub, ctx, conf):
            print(render(c))


def main():
    print("Multimodal clinical fusion + multi-biomarker breast-cancer routing — reference demo")
    run_case("Case 1 — HER2+ only",
             {"imaging": 0.86, "pathology": 0.91, "genomics": 0.84},
             {"ER": 0.12, "PR": 0.08, "BRCA": 0.05},
             {"lvef_percent": 62, "pregnancy_status": "negative", "menopausal_status": "postmenopausal"})
    run_case("Case 2 — HER2+ AND ER+ (TWO co-occurring lines), low LVEF escalates",
             {"imaging": 0.84, "pathology": 0.90, "genomics": 0.82},
             {"ER": 0.88, "PR": 0.30, "BRCA": 0.10},
             {"lvef_percent": 38, "pregnancy_status": "negative", "menopausal_status": "postmenopausal"})
    run_case("Case 3 — germline BRCA+ , receptors negative (PARP + checkpoint)",
             {"imaging": 0.10, "pathology": 0.08, "genomics": 0.12},
             {"ER": 0.09, "PR": 0.07, "BRCA": 0.93},
             {"pregnancy_status": "negative", "history_autoimmune": True})   # IO flares autoimmune
    run_case("Case 4 — triple-negative (HER2-/ER-/PR-)",
             {"imaging": 0.09, "pathology": 0.06, "genomics": 0.11},
             {"ER": 0.08, "PR": 0.05, "BRCA": 0.20},
             {"pregnancy_status": "negative"})
    run_case("Case 5 — premenopausal ER+ (aromatase inhibitor escalates, tamoxifen OK)",
             None,
             {"ER": 0.91, "PR": 0.60, "BRCA": 0.10},
             {"menopausal_status": "premenopausal", "pregnancy_status": "negative", "history_vte": False})
    run_case("Case 6 — LOW-RESOURCE: no molecular data (graceful degradation)",
             None, {}, {})
    print(f"\n{'='*72}\nDemo complete — multi-biomarker routing with safety, audit, and graceful "
          f"degradation.\n{'='*72}")


if __name__ == "__main__":
    main()
