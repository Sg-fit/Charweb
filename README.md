# Charweb: Stack Attribution for Autonomous Web Agents

Charweb identifies **which agent stack** is driving a browser session, not just
whether the session is automated. It fingerprints three design choices that never
appear in an HTTP request, then treats that attribution as a security control and
attacks it.

- **Harness**: how actions are executed (plain script, noisy script, human-like
  script, or a live LLM control loop)
- **Model**: which language model decides, with harness and perception held fixed
- **Perception**: how the page is shown to the agent (DOM list, set-of-marks
  screenshot, or raw screenshot with pixel coordinates)

**Write-up:** [sg-fit.github.io/Charweb](https://sg-fit.github.io/Charweb/) ·
**Testbed:** [chat.charweb.net](https://chat.charweb.net) (may be offline)

## Results at a glance

1,808 agent sessions (244,225 events), seven instruction conditions, **zero human
participants**, so every label is ground truth by construction. Random forest,
out-of-fold balanced accuracy, permutation-tested.

| axis | sessions | balanced accuracy | chance |
|---|---|---|---|
| harness (4-class) | 190 | 1.000 | 0.250 |
| model (2-class) | 86 | 0.895 | 0.500 |
| perception (3-class) | 138 | 0.860 | 0.333 |

**Under attack.** 26 of 29 client-side features can be forged by the agent. Using
only server-side timing (receipt time and server sequence numbers), attribution
still reaches **0.994** on harness and **0.766** on model. In 360 adversarial
sessions, including an attacker that rewrites every client timestamp and mouse
velocity, there was no detectable drop at a resolution of ±0.04. Model identity is
carried by what the agent decides to do, not by what it reports about its timing.

The [write-up](https://sg-fit.github.io/Charweb/) gives the methods, confidence
intervals and limits behind every number.

## What's in this repo

| folder | contents |
|---|---|
| `app/` | the testbed: Flask + Flask-SocketIO social site (feed, forms, chat, a small RPG) with `track.js` instrumentation |
| `research/` | agents, run harnesses, feature extraction, attribution and robustness analyses, figure scripts |
| `models/`, `migrations/` | database models and Alembic migrations |
| `deploy/` | systemd, nginx and backup files; [`deploy/DEPLOY.md`](deploy/DEPLOY.md) is the VPS runbook |
| `scripts/` | batch and analysis shell scripts |

## Reproduce the analysis

```bash
python -m venv venv && . venv/bin/activate
pip install -r app/requirements.txt -r research/requirements.txt
python research/make_figures.py        # figures from the exported feature tables
```

To run your own testbed, follow [`deploy/DEPLOY.md`](deploy/DEPLOY.md). API keys
for LLM-driven agents are read from environment variables at run time and are never
stored in the repo.

## Ethics

The attribution corpus contains only software agents running against a testbed the
author owns. An earlier human-vs-AI version of the project is kept in the git
history only; its human data is not in this repo.

## Citation

```
@misc{niu2027charweb,
  title  = {Stack Attribution for Autonomous Web Agents},
  author = {Niu, Zimu},
  year   = {2027},
  note   = {https://github.com/Sg-fit/Charweb}
}
```

## License

Code: MIT (see [`LICENSE`](LICENSE)).
