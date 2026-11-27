"""Control: what does the "task-diversity gain" in RESULTS.md actually measure?

research/m3_loto.py reports, per held-out task T:

    single-task   train on ONE other task, test on T          (~10-15 sessions)
    LOTO          train on ALL other tasks, test on T         (~70+ sessions)

and calls LOTO - single-task (+0.261 on the model axis) "the gain from task
diversity". But the two differ in training-set SIZE as well as in diversity (~6x), so
the contrast cannot say which one is responsible. This script holds the size fixed and
varies only where the sessions come from. For each task T, folds of T are the test
set, and m = the number of sessions a within-task training fold would have. Training
sets (class counts matched to the within-task fold, so class balance cannot
masquerade as an effect):

  E  single other task   m sessions from ONE other task            <- m3_loto's "single-task", size-matched
  B  other tasks, mixed  m sessions spread over ALL other tasks     <- diversity added, size unchanged
  F  LOTO                every session from the other tasks         <- m3_loto's LOTO (size NOT matched)

  A  within-task         the remaining sessions of T itself         (task-matched reference)
  C  all tasks, mixed    m sessions over all tasks incl. T          (size-matched, T diluted)
  D  everything          every session outside the test fold        (pooled CV; T is in training)

The reported gain then splits into two parts:

  F - E   =  the reported "task-diversity gain"                    (size NOT matched)
  B - E   =  DIVERSITY effect at matched size (one task -> many tasks, same n)
  F - B   =  VOLUME effect (same tasks, more sessions)

and A (and D, which contains T) show how much task-MATCHED training data is worth.

Predict-mode, out-of-fold on the test folds only. Per-task n is 10-28, so judge the
means and the draw-to-draw spread (E_sd, B_sd), not single rows; the spread is NOT a
confidence interval.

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
    """Sample, without replacement, up to counts[class] sessions of each class."""
    take = []
    for cls, c in counts.items():
        cand = pool_idx[y[pool_idx] == cls]
        if len(cand):
            take.append(rng.choice(cand, size=min(c, len(cand)), replace=False))
    return np.concatenate(take) if take else np.array([], dtype=int)


CLASS_WEIGHT = None   # set from --m3-config


def fit_predict(X, y, tr, te, seed, trees):
    if len(tr) == 0 or len(set(y[tr])) < 2:
        return None
    clf = RandomForestClassifier(n_estimators=trees, random_state=seed, n_jobs=-1,
                                 class_weight=CLASS_WEIGHT)
    clf.fit(X[tr], y[tr])
    return clf.predict(X[te])


def nanmean_safe(v):
    v = [x for x in v if x == x]            # drop NaN
    return float(np.mean(v)) if v else float('nan')


def nanstd_safe(v):
    v = [x for x in v if x == x]
    return float(np.std(v)) if v else float('nan')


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
    ap.add_argument("--reps", type=int, default=20, help="random draws per fold for E, B, C")
    ap.add_argument("--trees", type=int, default=100)
    ap.add_argument("--seed", type=int, default=0)
    ap.add_argument("--m3-config", action="store_true",
                    help="use m3_model_axis.py's classifier exactly (500 trees, "
                         "class_weight=balanced) so F reproduces the reported LOTO. "
                         "Overrides --trees. The default (100 trees, unweighted) moved the "
                         "model-axis LOTO from 0.837 to 0.777.")
    a = ap.parse_args()
    global CLASS_WEIGHT
    if a.m3_config:
        a.trees, CLASS_WEIGHT = 500, "balanced"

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
    all_tasks = sorted(set(task))

    print(f"{a.csv}  n={len(y)} classes={len(classes)} chance={chance:.3f} "
          f"features={len(feats)} tasks={len(all_tasks)}")
    print(f"sessions per task: { {t: int((task == t).sum()) for t in all_tasks} }\n")

    rows = []
    for t in all_tasks:
        idx_t = np.flatnonzero(task == t)
        yt = y[idx_t]
        if len(set(yt)) < 2:
            print(f"  {t}: skipped (only one class present in this task, n={len(idx_t)})")
            continue
        n_splits = int(min(5, pd.Series(yt).value_counts().min()))
        if n_splits < 2:
            print(f"  {t}: skipped (a class has < 2 sessions)")
            continue
        skf = StratifiedKFold(n_splits, shuffle=True, random_state=a.seed)

        n_t = len(idx_t)
        pred_A = np.empty(n_t, dtype=object)
        pred_F = np.empty(n_t, dtype=object)
        pred_D = np.empty(n_t, dtype=object)
        rep_pred = {c: [np.empty(n_t, dtype=object) for _ in range(a.reps)] for c in "EBC"}
        e_sizes, m_sizes = [], []

        other_idx = np.flatnonzero(task != t)
        # donor tasks for E must themselves contain both classes, or a single-task
        # training set cannot be fit at all
        other_tasks = [u for u in all_tasks
                       if u != t and len(set(y[task == u])) >= 2]
        if not other_tasks:
            print(f"  {t}: skipped (no other task has both classes)")
            continue
        task_idx = {u: np.flatnonzero(task == u) for u in other_tasks}

        for tr_rel, te_rel in skf.split(idx_t, yt):
            te = idx_t[te_rel]
            tr_a = idx_t[tr_rel]
            counts = pd.Series(y[tr_a]).value_counts().to_dict()
            m_sizes.append(len(tr_a))
            not_test = np.setdiff1d(np.arange(len(y)), te)

            for tr, store in ((tr_a, pred_A), (other_idx, pred_F), (not_test, pred_D)):
                p = fit_predict(X, y, tr, te, a.seed, a.trees)
                store[te_rel] = p if p is not None else None

            for r in range(a.reps):
                u = other_tasks[rng.integers(len(other_tasks))]
                tre = draw_matched(task_idx[u], y, counts, rng)
                e_sizes.append(len(tre))
                p = fit_predict(X, y, tre, te, a.seed + r, a.trees)
                rep_pred["E"][r][te_rel] = p if p is not None else None

                trb = draw_matched(other_idx, y, counts, rng)
                p = fit_predict(X, y, trb, te, a.seed + r, a.trees)
                rep_pred["B"][r][te_rel] = p if p is not None else None

                trc = draw_matched(not_test, y, counts, rng)
                p = fit_predict(X, y, trc, te, a.seed + r, a.trees)
                rep_pred["C"][r][te_rel] = p if p is not None else None

        def ba(pr):
            if any(v is None for v in pr):
                return np.nan
            return balanced_accuracy_score(yt, np.array(pr, dtype=str))

        e = [ba(p) for p in rep_pred["E"]]
        b = [ba(p) for p in rep_pred["B"]]
        c = [ba(p) for p in rep_pred["C"]]
        rows.append(dict(task=t, n=n_t, m_train=round(float(np.mean(m_sizes)), 1),
                         E_size=round(float(np.mean(e_sizes)), 1),
                         A_within=ba(pred_A), E_single=nanmean_safe(e), E_sd=nanstd_safe(e),
                         B_mixed=nanmean_safe(b), B_sd=nanstd_safe(b),
                         C_all=nanmean_safe(c), F_loto=ba(pred_F), D_full=ba(pred_D)))

    res = pd.DataFrame(rows)
    show = res.copy()
    for col in ["A_within", "E_single", "E_sd", "B_mixed", "B_sd", "C_all", "F_loto", "D_full"]:
        show[col] = show[col].round(3)
    print(show.to_string(index=False))

    if res.empty:
        sys.exit("no task had both classes and a usable donor task")
    m = res[["A_within", "E_single", "B_mixed", "C_all", "F_loto", "D_full"]].mean(skipna=True)
    print("\nmean across tasks:")
    print(f"  A  within-task (task-matched, size m)            {m['A_within']:.3f}")
    print(f"  E  one other task, size m   [m3_loto 'single']   {m['E_single']:.3f}")
    print(f"  B  all other tasks, size m                       {m['B_mixed']:.3f}")
    print(f"  F  all other tasks, full    [m3_loto 'LOTO']     {m['F_loto']:.3f}")
    print(f"  C  all tasks incl. T, size m                     {m['C_all']:.3f}")
    print(f"  D  everything incl. T, full [pooled CV]          {m['D_full']:.3f}")
    print(f"  chance                                           {chance:.3f}\n")
    print(f"  F - E  reported 'task-diversity gain' (size NOT matched)   {m['F_loto'] - m['E_single']:+.3f}")
    print(f"    B - E  diversity effect at matched size                  {m['B_mixed'] - m['E_single']:+.3f}")
    print(f"    F - B  volume effect (same tasks, more sessions)         {m['F_loto'] - m['B_mixed']:+.3f}")
    print(f"  A - B  value of task-MATCHED vs task-diverse data (size m) {m['A_within'] - m['B_mixed']:+.3f}")
    print(f"  D - A  pooled (T in training) minus within-task            {m['D_full'] - m['A_within']:+.3f}")
    print("\nThe split of F - E into B - E and F - B is exact by construction. Per-task n is "
          "small: report the means with their draw-to-draw spread, not as confidence intervals.")
    out = a.out or (Path(a.csv).stem + "_diversity_control.csv")
    res.to_csv(out, index=False)
    print(f"wrote {out}")


if __name__ == "__main__":
    main()
