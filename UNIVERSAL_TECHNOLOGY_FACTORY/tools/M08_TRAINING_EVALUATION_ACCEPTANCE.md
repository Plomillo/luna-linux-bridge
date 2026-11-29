# M08 — Reproducible training and held-out evaluation

Status: **FUNCTIONAL ACCEPTANCE PASS — NOT CERTIFIED**

## CI witness

- Workflow: [UF specification validation run #1267](https://github.com/Plomillo/luna-linux-bridge/actions/runs/46276213114)
- Branch head: `ffd82f3d3ed5197bb0f0e119000ef1034a699f82`
- Full specification suite: **298/298 tests passed**
- M08 training/evaluation acceptance: **PASS**
- Evidence artifact: `uf-m08-training-evaluation-acceptance`
- GitHub Actions artifact SHA-256: `58212a47fda439694547fcd38b796eeefdf547b0e6b06d32ab62287b96be713f`

## Demonstrated behavior

M08 trained a bounded linear-regression model on 11 training samples for 1,000 epochs. Repeating the same training request produced identical model parameters and the same canonical model SHA-256.

A separate four-sample holdout set was evaluated through the new `EVALUATE_REGRESSION` operation. Measured metrics:

- Mean absolute error: **0.002033366550513449**
- Mean squared error: **0.000004302003754978967**
- Root mean squared error: **0.0020741272272883763**
- R-squared: **0.999999139599249**

The acceptance thresholds were R-squared >= 0.99, MAE <= 0.1 and RMSE <= 0.1. All passed. A mismatched `y_true`/`y_pred` length was rejected.

## Scope limits

- This proves reproducible execution and held-out regression metrics for the bounded linear-regression implementation; it does not prove general-purpose model training or production-scale ML training.
- The synthetic linear dataset is a functional acceptance fixture, not evidence of real-world model quality.
- Dataset provenance, leakage controls, statistical confidence intervals, model-card review and independent evaluation remain outstanding.
- Certification remains **NOT_CERTIFIED**; no automatic certification propagation occurs.
