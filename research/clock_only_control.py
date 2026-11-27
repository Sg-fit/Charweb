"""Batch / temporal confound control: can the label be guessed from WHEN alone?

If a classifier is given nothing but a session's collection time (or its run id) and
still beats chance, then time is interchangeable with the label in that data, and any
behavioural result may be reading "which day" instead of "which stack". Collection was
interleaved (one session of each class in turn, order reshuffled every round) precisely
to kill this, and this script measures whether it worked.

Three feature sets, the same random forest and cross-validation for each:

  clock      first_seen as epoch seconds, one feature          (the control)
  run_id     the run id as a categorical code, one feature     (batch-level confound)
  behaviour  the length-free behavioural features              (the reference score)

For a null result to mean anything the control must be able to FIND a confound, so the
script also reports a POSITIVE CONTROL: the same clock-only classifier on the data
re-ordered into blocks (all of class A, then all of B, ...). That version must score
well above chance; if it does not, the test has no power and a low clock-only score on
the real data proves nothing.

    ./venv/bin/python research/clock_only_control.py harness_M2.csv --label harness
    ./venv/bin/python research/clock_only_control.py modelaxis_v5.csv --label model
    ./venv/bin/python research/clock_only_control.py percept_M2.csv --label harness

Predict-mode: out-of-fold predictions from one cross-validation, bootstrap CI resampled
within class. Chance is 1 / number of classes, never the majority rate.
"""
import argparse
import sys
from pathlib import Path

import numpy as np
import pandas as pd
from sklearn.ensemble import RandomForestClassifier
from sklearn.metrics import balanced_accuracy_score
from sklearn.model_selection import StratifiedKFold, cross_val_predict

sys.path.insert(0, str(Path(__file__).resolve().parent))
from bootstrap_ci import features  # noqa: E402  (shared length-free feature set)


def oof_ba(X, y, seed, trees, reps):
    """Mean out-of-fold balanced accuracy over `reps` shuffled 5-fold CVs, plus the
    last repetition's predictions for the bootstrap."""
    k = int(min(5, pd.Series(y).value_counts().min()))
    scores, last = [], None
    for r in range(reps):
        cv = StratifiedKFold(k, shuffle=True, random_state=seed + r)
        pred = cross_val_predict(
            RandomForestClassifier(n_estimators=trees, random_state=seed + r, n_jobs=-1),
            X, y, cv=cv)
        scores.append(balanced_accuracy_score(y, pred))
        last = pred
    return float(np.mean(scores)), float(np.std(scores)), last


def boot_ci(y, pred, boots, alpha, rng):
    pools = [np.flatnonzero(y == c) for c in np.unique(y)]
    out = np.empty(boots)
    for b in range(boots):
        idx = np.concatenate([rng.choice(p, len(p), replace=True) for p in pools])
        out[b] = balanced_accuracy_score(y[idx], pred[idx])
    return np.percentile(out, [100 * alpha / 2, 100 * (1 - alpha / 2)])


def epoch_seconds(series):
    t = pd.to_datetime(series, format="mixed", errors="coerce", utc=True)
    return (t - pd.Timestamp("1970-01-01", tz="UTC")).dt.total_seconds()


def blocked_clock(y, rng):
    """Positive control: replace each session's time with its position in a version of
    the data sorted BY CLASS, i.e. a fully blocked collection schedule."""
    order = np.argsort(y, kind="stable")
    t = np.empty(len(y))
    t[order] = np.arange(len(y)) + rng.normal(0, 0.1, len(y))
    return t


def main():
    ap = argparse.ArgumentParser(description=__doc__,
                                 formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("csv")
    ap.add_argument("--label", default="harness")
    ap.add_argument("--time-col", default="first_seen")
    ap.add_argument("--run-col", default="run_id")
    ap.add_argument("--classes", default=None, help="comma list to keep")
    ap.add_argument("--run-prefix", default=None,
                    help="keep only rows whose run id starts with this (e.g. 'interleaved')")
    ap.add_argument("--trees", type=int, default=300)
    ap.add_argument("--reps", type=int, default=5, help="repeated CVs to average")
    ap.add_argument("--boots", type=int, default=1000)
    ap.add_argument("--alpha", type=float, default=0.05)
    ap.add_argument("--seed", type=int, default=0)
    a = ap.parse_args()

    df = pd.read_csv(a.csv)
    for c in (a.label, a.time_col):
        if c not in df.columns:
            sys.exit(f"{a.csv}: no '{c}' column")
    if a.classes:
        df = df[df[a.label].astype(str).isin([c.strip() for c in a.classes.split(",")])]
    if a.run_prefix:
        df = df[df[a.run_col].astype(str).str.startswith(a.run_prefix)]
    df = df.dropna(subset=[a.label, a.time_col]).reset_index(drop=True)

    y = df[a.label].astype(str).to_numpy()
    classes = sorted(set(y))
    k = len(classes)
    if k < 2 or len(y) < 20:
        sys.exit(f"need >= 2 classes and >= 20 rows; got k={k}, n={len(y)}")
    chance = 1 / k
    rng = np.random.default_rng(a.seed)

    t = epoch_seconds(df[a.time_col]).to_numpy()
    if np.isnan(t).any():
        sys.exit(f"{int(np.isnan(t).sum())} rows have an unparseable {a.time_col}")

    print(f"{a.csv} | label={a.label} | n={len(y)} classes={k} chance={chance:.3f}")
    print(f"  class counts: {dict(sorted(pd.Series(y).value_counts().items()))}")
    span_h = (t.max() - t.min()) / 3600
    print(f"  collection span: {span_h:.1f} h\n")

    sets = {"clock (first_seen)": t.reshape(-1, 1)}
    if a.run_col in df.columns and df[a.run_col].notna().any():
        codes = pd.factorize(df[a.run_col].astype(str))[0].reshape(-1, 1).astype(float)
        sets["run_id (categorical)"] = codes
        print(f"  distinct run ids: {df[a.run_col].nunique()}")
    feats = features(df)
    sets["behaviour (length-free)"] = df[feats].fillna(0).to_numpy(float)
    # Positive control, built from the true labels:
    sets["POSITIVE CONTROL: blocked clock"] = blocked_clock(y, rng).reshape(-1, 1)

    print(f"\n  {'feature set':<34}{'BA':>8}{'95% CI':>20}{'vs chance':>12}")
    results = {}
    for name, X in sets.items():
        ba, sd, pred = oof_ba(X, y, a.seed, a.trees, a.reps)
        lo, hi = boot_ci(y, pred, a.boots, a.alpha, rng)
        results[name] = (ba, lo, hi)
        print(f"  {name:<34}{ba:>8.3f}   [{lo:.3f}, {hi:.3f}]{ba - chance:>+12.3f}")

    pos = results["POSITIVE CONTROL: blocked clock"][0]
    clk = results["clock (first_seen)"]
    print()
    if pos < chance + 0.15:
        print("WARNING: the positive control scored near chance, so this test has little "
              "power; a low clock-only score below does NOT show time is uninformative.")
    if clk[1] > chance:
        print(f"CONFOUND SIGNAL: the clock-only lower bound ({clk[1]:.3f}) is above chance "
              f"({chance:.3f}). Time carries information about the label here; behavioural "
              f"scores on this data cannot be separated from collection order.")
    else:
        print(f"clock-only is consistent with chance (CI [{clk[1]:.3f}, {clk[2]:.3f}] "
              f"includes {chance:.3f}); the positive control ({pos:.3f}) shows the test "
              f"could have detected a schedule confound.")


if __name__ == "__main__":
    main()
