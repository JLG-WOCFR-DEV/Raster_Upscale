# Contributing

1. Keep benchmark-core dependencies small.
2. Do not import research repositories into the core environment.
3. Add or update a manifest before adding an adapter or worker.
4. Record code, checkpoint and base-model licences separately.
5. Pin repository revisions and hash downloaded artifacts.
6. Every adapter must preserve the run protocol and emit deterministic metadata even when the model itself is stochastic.
7. External worker outputs and artifacts must remain inside the run directory.
8. Quality changes require corpus evidence by family, not a single attractive image.
9. Keep best-of-n and output-altering safeguards out of baseline model comparisons.
10. Add a non-regression test for every schema or execution-contract change.
