"""Control: is the "task-diversity gain" task diversity, or just more training data?

RESULTS.md 3.1 reports that a classifier trained on ONE task identifies the model
poorly (single-task mean 0.576) while one trained on all tasks does well
(in-distribution 0.907), a +0.261 "task-diversity gain". But the two differ in
training-set size by ~7x: the model axis has only 10-15 sessions per task, so a
single-task classifier trains on roughly 10 sessions and the pooled one on ~70. A
subtle distinction needs more data regardless of where the data comes from, so the
contrast cannot separate "needs diverse data" from "needs more data".

This holds the training-set SIZE fixed and varies only where the sessions come from.
For each task T, folds of T are held out as the test set, and a model is trained on
the same number m of sessions (same class counts) drawn from:

  A  within-task   the remaining sessions of T itself          (the "single-task" condition)
  B  other tasks   m sessions spread over the OTHER tasks        (cross-task transfer, matched n)
  C  all tasks     m sessions spread over all tasks except the test fold (matched n)
  D  everything    every session outside the test fold           (the pooled condition, full n)

Reading it:
  B (or C) >> A at matched n  -> task DIVERSITY helps beyond data volume.
  A ~ B ~ C, all << D         -> the gain is data VOLUME; "task diversity" is not
                                 supported by this design.
  A >> B                      -> within-task data is worth more than cross-task data
                                 (the model signature is task-specific).

Matched draws use the same per-class counts as condition A so class balance cannot
masquerade as an effect. Predict-mode, out-of-fold on the test folds only.

    ./venv/bin/python research/task_diversity_control.py modelaxis_v5.csv --label model
    ./venv/bin/python research/task_diversity_control.py harness_M2.csv --label harness
"""
import argparse
import sys
from pathlib import Path

import numpy as np
import pandas as pd
from sklearn.ensemble import RandomForestClassifier
from sklearn.metrics import balanced_accuracy_score
from sklearn.model_selection import StratifiedKFold

sys.path.insert(0, str(Path(__file__).resolve().parent))
from bootstrap_ci import features  # noqa: E402  (shared length-free feature set)


def draw_matched(pool_idx, y, counts, rng):
    """Sample, without replacement, `counts[class]` sessions of each class from pool_idx."""
    take = []
    for cls, c in counts.items():
        cand = pool_idx[y[pool_idx] == cls]
        if len(cand) == 0:
            continue
        take.append(rng.choice(cand, size=min(c, len(cand)), replace=False))
    return np.concatenate(take) if take else np.array([], dtype=int)


def fit_predict(X, y, tr, te, seed, trees):
    if len(set(y[tr])) < 2:
        return None
    clf = RandomForestClassifier(n_estimators=trees, random_state=seed, n_jobs=-1)
    clf.fit(X[tr], y[tr])
    return clf.predict(X[te])


def main():
    ap = argparse.ArgumentParser(description=__doc__,
                                 formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("csv")
    ap.add_argument("--label", default="model")
    ap.add_argument("--task-col", default="instruction_condition")
    ap.add_argument("--filter", action="append", default=[],
                    help="COL=VAL, keep only matching rows (repeatable)")
    ap.add_argument("--classes", default=None, help="comma list of label values to keep")
    ap.add_argument("--out", default=None, help="output CSV (default: <csv stem>_diversity_control.csv)")
    ap.add_argument("--reps", type=int, default=20, help="random draws per fold for B and C")
    ap.add_argument("--trees", type=int, default=100)
    ap.add_argument("--seed", type=int, default=0)
    a = ap.parse_args()

    df = pd.read_csv(a.csv)
    for f in a.filter:
        col, val = f.split("=", 1)
        df = df[df[col].astype(str) == val]
    if a.classes:
        df = df[df[a.label].astype(str).isin([c.strip() for c in a.classes.split(",")])]
    df = df.dropna(subset=[a.label, a.task_col]).reset_index(drop=True)
    feats = features(df)
    X = df[feats].fillna(0).to_numpy(float)
    y = df[a.label].astype(str).to_numpy()
    task = df[a.task_col].astype(str).to_numpy()
    classes = sorted(set(y))
    if len(classes) < 2:
        sys.exit("need >= 2 classes")
    rng = np.random.default_rng(a.seed)
    chance = 1 / len(classes)

    print(f"{a.csv}  n={len(y)} classes={len(classes)} chance={chance:.3f} "
          f"features={len(feats)} tasks={len(set(task))}")
    print(f"sessions per task: { {t: int((task == t).sum()) for t in sorted(set(task))} }\n")

    rows = []
    for t in sorted(set(task)):
        idx_t = np.flatnonzero(task == t)
        yt = y[idx_t]
        if len(set(yt)) < 2:
            print(f"  {t}: skipped (only one class present in this task, n={len(idx_t)})")
            continue
        mc = pd.Series(yt).value_counts().min()
        n_splits = int(min(5, mc))
        if n_splits < 2:
            print(f"  {t}: skipped (a class has < 2 sessions)")
            continue
        skf = StratifiedKFold(n_splits, shuffle=True, random_state=a.seed)
        preds = {c: np.full(len(idx_t), -1, dtype=object) for c in "ABCD"}
        # B and C average over reps: keep per-rep predictions
        rep_preds = {c: [np.full(len(idx_t), None, dtype=object) for _ in range(a.reps)] for c in "BC"}

        other = np.flatnonzero(task != t)
        for tr_rel, te_rel in skf.split(idx_t, yt):
            te = idx_t[te_rel]
            tr_a = idx_t[tr_rel]
            counts = pd.Series(y[tr_a]).value_counts().to_dict()
            m = len(tr_a)

            p = fit_predict(X, y, tr_a, te, a.seed, a.trees)
            if p is not None:
                preds["A"][te_rel] = p

            allow_c = np.setdiff1d(np.arange(len(y)), te)
            for r in range(a.reps):
                trb = draw_matched(other, y, counts, rng)
                pb = fit_predict(X, y, trb, te, a.seed + r, a.trees)
                if pb is not None:
                    rep_preds["B"][r][te_rel] = pb
                trc = draw_matched(allow_c, y, counts, rng)
                pc = fit_predict(X, y, trc, te, a.seed + r, a.trees)
                if pc is not None:
                    rep_preds["C"][r][te_rel] = pc

            trd = np.setdiff1d(np.arange(len(y)), te)
            pd_ = fit_predict(X, y, trd, te, a.seed, a.trees)
            if pd_ is not None:
                preds["D"][te_rel] = pd_

        def ba(pr):
            ok = np.array([v is not None and v != -1 for v in pr])
            return balanced_accuracy_score(yt[ok], pr[ok].astype(str)) if ok.sum() == len(pr) else np.nan

        a_ba, d_ba = ba(preds["A"]), ba(preds["D"])
        b_list = [ba(p) for p in rep_preds["B"]]
        c_list = [ba(p) for p in rep_preds["C"]]
        rows.append(dict(task=t, n=len(idx_t), m_train=int(np.mean([len(tr) for tr, _ in skf.split(idx_t, yt)])),
                         A_within=a_ba, B_other=np.nanmean(b_list), B_sd=np.nanstd(b_list),
                         C_all=np.nanmean(c_list), C_sd=np.nanstd(c_list), D_full=d_ba))

    res = pd.DataFrame(rows)
    show = res.copy()
    for c in ["A_within", "B_other", "B_sd", "C_all", "C_sd", "D_full"]:
        show[c] = show[c].round(3)
    print(show.to_string(index=False))
    mean = res[["A_within", "B_other", "C_all", "D_full"]].mean()
    print("\nmean across tasks (matched training size for A, B, C; D uses all other sessions):")
    for k, v in mean.items():
        print(f"  {k:<10} {v:.3f}")
    print(f"  chance     {chance:.3f}")
    print(f"\n  D - A (the reported 'task-diversity gain', size NOT matched) = {mean['D_full'] - mean['A_within']:+.3f}")
    print(f"  B - A (diversity effect at MATCHED size)                      = {mean['B_other'] - mean['A_within']:+.3f}")
    print(f"  C - A (diversity effect at MATCHED size, all tasks)           = {mean['C_all'] - mean['A_within']:+.3f}")
    print(f"  D - C (pure data-volume effect)                               = {mean['D_full'] - mean['C_all']:+.3f}")
    print("\nPer-task n is small, so single rows are noisy; judge the means, and report the "
          "spread (B_sd, C_sd is draw-to-draw variation, not a confidence interval).")
    out = a.out or (Path(a.csv).stem + "_diversity_control.csv")
    res.to_csv(out, index=False)
    print(f"wrote {out}")


if __name__ == "__main__":
    main()
