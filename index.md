---
layout: default
title: Charweb Research
---

# Stack Attribution for Autonomous Web Agents

Fingerprinting **harness**, **model** and **perception modality** from ordinary
web interaction traces — then treating the attribution as a security control and
attacking it.

**Live testbed:** [social.charweb.net](https://social.charweb.net) · **Repo:** [github.com/Sg-fit/Charweb](https://github.com/Sg-fit/Charweb)
*Testbed runs on a local server and is intermittently unavailable; the repo may lag the local state.*

*Revised November 2026. Source of truth for every number in this page is `RESULTS.md` in the repo.*

---

## 1. The question

Existing bot detection asks whether a session was automated. That is one bit,
and it is becoming less useful in both directions: capable agents pass
conventional heuristics, and an operator who wants to make graded decisions —
rate-limit this stack, allow that one, attribute an abuse campaign to a
toolchain — needs more resolution than one bit.

So agent identity is decomposed into three axes, each varied independently:

- **harness** — how actions are executed: deterministic script, script with injected noise, script shaped to imitate human kinematics, or a live LLM control loop
- **model** — which language model decides, with harness and perception held fixed
- **perception** — how the page is represented: DOM listing with index clicking, screenshot with numbered badges (set-of-marks), or raw screenshot with pixel coordinates

Each is a design decision a real agent builder makes. None appears in the HTTP
request.

**Zero human participants.** Every session is software, so every label is ground
truth by construction rather than by annotation.

## 2. Corpus

**244,225 events across 1,808 sessions**, plus 360 adversarial sessions and a
crossed cell collected afterwards.

| run | purpose | certified n |
|---|---|---|
| `harness_M2` | 4-class harness axis | 190 |
| `modelaxis_v5` | 2-class model axis | 86 |
| `percept_M2` | 3-class perception axis | 138 |
| E3 adversarial | 3 conditions × balanced cells of 24 | 360 |
| `crossed_cell` | harness × model crossing | 38 ungated / 34 gated |

```
harness      scripted_plain 49  scripted_noisy 49  scripted_humanlike 49  llm_driven 43
model        gpt-oss-20b 45     llama-3.2-11b-vision 41
perception   percept_vision 48  percept_som 47     percept_dom 43
```

All seven classes cleared the pre-set ≥40 certified-session bar, on one
instrument, across **7 instruction conditions** (`checklist`, `free_explore`,
`targeted_search`, `reading_visit`, `single_action`, `deep_dungeon`,
`impossible_goal`), collected interleaved within each round with shuffled order
so no class is confounded with time.

Length proxies (`struct_n_events`, `struct_duration_s`, `timing_rate`) are
excluded by construction everywhere, so no result can be a session-length
artifact.

## 3. Attribution results

Random forest, out-of-fold predictions, balanced accuracy, permutation test with
the +1 correction (B = 200, floor p = 0.0050), stratified bootstrap CIs.

| axis | n | balanced accuracy | 95% CI | chance | p |
|---|---|---|---|---|---|
| harness (4-class) | 190 | **1.000** | ≥ 0.984 (rule of three) | 0.250 | 0.0050 |
| model (2-class) | 86 | **0.895** | [0.825, 0.953] | 0.500 | 0.0050 |
| perception mechanism (dom vs vision) | 91 | **0.879** | [0.810, 0.936] | 0.500 | 0.0050 |
| perception (3-class) | 138 | **0.860** | [0.800, 0.913] | 0.333 | 0.0050 |

`p = 0.0050` is the permutation **floor**, not a measured value: no permutation
beat the observed statistic in 200 draws. The harness interval is a rule-of-three
bound on zero errors in 190 sessions, not a bootstrap percentile — a percentile
bootstrap on zero observed errors can only resample zero errors.

### 3.1 Leave-one-task-out

| axis | in-distribution | LOTO mean | cost of unseen task | single-task mean | task-diversity gain |
|---|---|---|---|---|---|
| harness | 0.995 ± 0.011 | 0.994 | +0.001 | 0.916 | +0.078 |
| model | 0.907 ± 0.054 | 0.837 | +0.070 | 0.576 | **+0.261** |

The contrast is itself the result: **task diversity helps in proportion to how
subtle the distinction is.** Harness classes separate from almost any single
task. Model classes do not — the single-task mean of 0.576 sits barely above the
0.500 chance line, so no single task identifies the model and only the
combination makes it learnable.

## 4. One mechanism, four appearances

On PC1, harness (0.064) outweighs model (0.012) by about 5×. On the median
individual feature the ordering reverses: model (0.049) outweighs harness
(0.028). The harness signal lies **along** the dominant direction of variation;
the model signal is **distributed across many features, off PC1**, and small in
any one of them.

| measurement | harness | model |
|---|---|---|
| variance share on PC1 | 0.064 — on the dominant axis | 0.012 — off it |
| single-task balanced accuracy | 0.916 — any task suffices | 0.576 — none does |
| LOTO task-diversity gain | +0.078 | **+0.261** — pooling required |
| TPR at a ~2% false-positive budget | 1.000 | 0.622–0.707 |

Coarse-and-aligned versus fine-and-distributed. The last row is why balanced
accuracy alone would have been misleading: the model axis is the one that
collapses first under a deployment constraint.

`instruction_condition` is the largest effect throughout — 0.480 of PC1, roughly
7× harness and 40× model. Everything that works here works *despite* the
assigned task mattering more than the identity being inferred, which
retroactively justifies the seven-condition design.

### 4.1 Are the axes independent?

On a genuinely crossed design, the **harness × model interaction accounts for
0.7% of PC1, 95% CI [0.0%, 4.3%]** — indistinguishable from zero. This licenses
an additive two-axis model as adequate, within the two LLM-driven harnesses and
two models where crossing was achievable. It is a **bound, not a proof of
independence**, and it is stated as such.

## 5. Attribution as a security control

### 5.1 Threat model

`track.js` runs in the adversary's browser, so every feature is
attacker-supplied. A forgeability audit finds **26 of 29 features
client-forgeable**, with `geom_*` the most trivial — velocity is computed in the
page and shipped as a float, so forging it means changing a literal. Only
features derived from `server_ts` (per-batch receipt time) and `seq`
(server-assigned monotonic sequence) are outside the adversary's control.

### 5.2 Client trust versus server trust, on clean traffic

| axis | client-trust | server clock, all features | **server clock, timing only** | chance |
|---|---|---|---|---|
| harness | 1.000 | 1.000 | **0.994** | 0.250 |
| model | 0.895 | 0.859 | **0.766** | 0.500 |
| perception (3-class) | 0.860 | 0.869 | **0.702** | 0.333 |
| mechanism (dom vs vision) | 0.879 | 0.890 | **0.825** | 0.500 |

The last column is the security claim: an adversary who forges every timestamp,
fabricates every velocity and rewrites every reported event is still attributed
to their harness at **0.994** and their model at **0.766**, because those numbers
are computed from quantities the adversary never held.

### 5.3 The attack ladder

Each attack was defeated by a server-side rule, and each defeat forced a stronger
attack. That loop is the methodology, following the Carlini–Wagner adaptive
evaluation standard.

| rung | attack | order violations | defeated by |
|---|---|---|---|
| 1 | `forge_human` | 1 | 20-second backwards jump at page boundaries |
| 2 | `forge_human_matched` | 14 / 32 sessions | timestamp order vs server `seq` |
| 3 | `forge_human_ordered` (per-page clock) | 4–7 / session | the same rule, weakly |
| 4 | `forge_human_ordered` (localStorage clock) | **0** | **nothing rule-based** |

Rung 4 persists a monotonic forged clock in `localStorage`, so it survives page
transitions and produces zero order violations.

### 5.4 Attribution under attack

360 sessions, three conditions (`clean`, `forge_human_ordered`,
`suppress_mouse`), interleaved within each round, every cell balanced at 24.

**No measurable degradation on either axis under any attack.** On the model axis
all three conditions returned identical bootstrap intervals [0.771, 0.958] and
identical per-class recalls. The apparent 0.875 → 0.833 movement is
quantization: one session at n = 48, step size 1/24 ≈ 0.042.

> The correct claim is **"no detectable effect at a resolution of ±0.04"**, not
> "the attack had no effect." The harness axis had no headroom — clean was
> already 1.000 — and the model axis cannot resolve effects smaller than about
> two sessions.

The sharpest single finding: client-trust accuracy is unchanged at 0.875 across
all three conditions. Rung 4 rewrote every client timestamp and every mouse
velocity and the classifier did not notice. **Model identity is not carried by
what the agent reports about its timing or kinematics. It is carried by what the
agent decides to do.**

### 5.5 Two defenses, honestly scored

**Sequence-order violation rate works, but needs calibration.** Clean LLM-driven
traffic is not zero — 2 of 48 sessions — because event batches interleave across
a navigation. A `> 0` rule flags **4–8% of honest sessions**, which at realistic
agent prevalence is an unusable false-positive rate. This is Axelsson's base-rate
argument reproduced in the project's own data. The detector retains value against
weaker adversaries: rung 2 produced 14 violations in a single session against a
base rate near 0.08.

**Client–server clock skew fails entirely.** Clean traffic shows +3.1 to +4.4 s
of skew purely from batch-flush offset, swamping any signal a forgery would
introduce. Recorded because it is the kind of plausible defense that only fails
when it is measured.

### 5.6 Mimicry: a prediction, not a result

Harness-level mimicry knobs were built and piloted and did not converge. The
think knob delivered ~45% of its configured effect, diluted by unparseable
replies short-circuiting before the dwell. The navigation hint worked in one
direction only — "stay longer" obeyed, "move more often" refused because it
conflicts with completing the task. And the target model's own baseline drifted
between phases, so a perfect knob would have aimed at a profile that no longer
described the model.

The prediction stands and is testable: **mimicry of latency-carried features
should be one-directional**, because a harness can always add delay and can never
remove inference time. That is the same one-sided structure as the server
timestamps, which makes it a theme of the threat model rather than a coincidence.

## 6. A reliability finding from a failed class

`percept_som` has the **highest AUC of the three perception classes (0.978)**
despite — and because of — a **17.6% click-failure rate**, against dom 1.8% and
vision 0.0%. A classifier separating set-of-marks is partly reading "the mode
that fails a lot," so `som` was excluded as a clean class and `dom` vs `vision`
is reported as the mechanism result instead.

| mode | click failure rate | why |
|---|---|---|
| pixel coordinates | 0.0% | coordinates carry no page state |
| DOM listing | 1.8% | the element list is rebuilt every step |
| set-of-marks | 17.6% | badges are computed against a viewport and die when the page moves |

This was not for want of trying: an initial 65 timeouts traced to a real bug, in
which the badging script annotated only viewport elements and never cleared stale
index attributes. Fixing the bug and tightening the action timeout *raised* the
measured rate to 17.6%. The failures are not an implementation defect; they are
what viewport-limited set-of-marks addressing costs on a page that moves.

**As a standalone finding:** a set-of-marks agent loses roughly one action in six
on a live page, a DOM-listing agent one in fifty-five, a pixel-clicking agent
none. Set-of-marks is widely adopted because it gives a vision model a discrete
action space. This measures what that discretization costs when the page is not
static, and it needs no classifier and no statistics to state.

## 7. Confounds ruled out, one at a time

- **Temporal.** Arms interleave one session at a time with reshuffled round order. A classifier given only wall-clock features scores 0.090 on harness (chance 0.250), 0.431 on model (chance 0.500) and 0.229 on perception (chance 0.333) — at or below chance on all three. The pre-interleaving baseline reached 0.751 on harness, which is the measurement that justifies the protocol.
- **Provider latency.** Harness is 1.000 with every timing feature removed.
- **Session length.** Length proxies excluded by construction throughout.
- **A model-correlated provider error asymmetry.** 503s on 4.3% of llama calls and 0.0% of gpt-oss calls. Tested by deleting every affected session: timing-only moved 0.743 → 0.760, geometry-only 0.890 → 0.887. The retries are not what the classifier reads.
- **Certification threshold.** One uniform rule, with a zero-tolerance cut reported alongside; where the two differ the stricter rule scores higher.
- **An instrument quirk disclosed rather than defended.** Playwright attaches custom request headers to cross-origin requests, so a CDN preflight rejected the attribution headers and a third-party date library failed to load in every session ever collected. Uniform across all classes, so not a confound — but a property of the instrument.

## 8. Site facts that constrain interpretation

Confirmed against `routes.py` and the live site.

- Login is deterministic and harness-performed with a fresh per-session account, so **login keystrokes are constant across every class and not part of the fingerprint**.
- There is no `/search` route — search is a `q` field posted through the feed view, so `targeted_search` requires finding the nav search box.
- All `/daily/*` action routes are POST-only, so an agent that *navigates* to one gets a 405. `deep_dungeon` is therefore the condition most exposed to model weakness — a property of the site, not of any model.

## 9. Limitations

Every item below is measured, and all of it is on the board.

1. **Two models, one provider family.** Five candidate third models were attempted across two providers and all five failed collection for provider-side reasons — 3-step stubs, 7–17 rate-limited calls per session, 503 retry storms, daily quota exhaustion. In each case the model's most distinguishing feature would have been its retry gaps. A collection-feasibility limit of free-tier inference, not a statement about any model.
2. **Three of four harness classes are deterministic scripts**, so perfect harness separation is partly by construction. The load-bearing claim is narrower: `llm_driven` separates perfectly from all three scripted variants, including from `scripted_humanlike`, and does so without timing features.
3. **One website.** The largest external-validity gap. A fair reading of the strongest objection — "are you detecting agents, or detecting your own test harness?" — is that this study is partly detecting the latter, and nothing in it distinguishes them.
4. **Attack resolution is ±0.04, and the harness axis had no headroom.**
5. **The server-trust figures are measurements, not bounds.** Four of the features behind 0.994 are statistics of individual inter-arrival gaps, and a single delayed batch inflates one gap while deflating its neighbour. Only total elapsed time and the mean gap inherit the one-sidedness without qualification.
6. **Every attack built is in the zero-cost class** — all of them change what is reported and never what the agent does. The attack programme never probed delay. An adversary willing to run slower manipulates the arrival vector itself, which is the one channel the server-trust feature set depends on.
7. **The three-way perception split is unresolved**, since `som` is confounded by a 17.6% action-failure rate that cannot be filtered out.
8. **The non-interaction result is a bound**, [0.0%, 4.3%], scoped to two harnesses and two models.
9. **Variance share is not classifiability.** The model term sits at 0.012 of PC1 and still classifies at 0.895. A factor can shift many features slightly but consistently: nearly invisible to a per-feature decomposition, trivial for an ensemble.
10. **κ = 0.863 is intra-annotator** — one annotator, two passes — and must be described that way.
11. **Mimicry did not converge** (§5.6).

## 10. Next

- **Certified attribution.** The one-sidedness of §5.1 is an order relation between an honest trace and every trace reachable from it by tampering, which is the structure a worst-case bound requires. Constraining the classifier to be monotone in the features that inherit that relation and propagating interval bounds through it would replace the measured robustness of §5.4 with a per-session guarantee over the whole adversary class. **This needs no new collection** and is the only remaining experiment that converts the result from a measurement into a method.
- A third model class, to tighten the model main effect and the interaction bound.
- A second website, to separate agent signatures from test-harness signatures.
- A second annotator, to upgrade κ to inter-annotator.
- A harness contrast with headroom, so the robustness margin can be sized rather than bounded below.
- A set-of-marks implementation that re-anchors badges on DOM mutation.

## 11. Status and ethics

Active, unpublished, not yet reviewed — feedback and issues welcome.

All sessions were generated by software agents against a website built and
operated by the author for this purpose. The study involves **no human subjects**
and no collection of data from third-party sites or their users. Ground-truth
labels are assigned by the collection driver rather than inferred. Analysis
scripts, permutation and bootstrap procedures, certification rules and per-run
logs are retained alongside the event database; every number here is traceable
to a named run identifier and a certification rule in `RESULTS.md`.

*An archived copy of the earlier human-versus-AI detection write-up (summer 2026,
AUC ≈ 0.865 under grouped validation) is kept in the repo history. Its
methodological finding — that an ungrouped leave-one-out evaluation inflated AUC
from 0.865 to 0.97 — is the origin of the evaluation design used throughout the
work above.*
