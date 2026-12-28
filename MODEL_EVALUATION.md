# Paired historical evaluation

The production archive checkpoint leaves these results in private research. No additional training or promotion was performed. The paired results below remain the measured evidence for the 1D, 5D and 20D comparisons. No paired 60D result qualified.

Private research only. Panel v3 SHA-256 `07a0c2697774138904e0a50f0f9cb06b79d84d55510fa673d98df55bb546f659`. Paired metrics SHA-256 `98e5eab63005a230de427444aa684bfc39f7f214cb96a4cd6ab2ee1553f90cf9`. Earlier report SHA-256 `81c3d403ad1ddc56628592235cb0c62854657f4022ec803bde637fbcd786f65c`.

Compared daily-purged-v3 (control) with lagged-regime-research-v1 (candidate) on identical per-series split dates and indices. All 44 paired artifacts matched their recorded digests. All recorded nonempty folds and chronological partitions had gaps exceeding the label horizon between inclusive endpoints. No retraining or artifact loading. Existing private checkpoints retain the model files and per-series reports. These checks cannot establish original publication vintages or that an analyst never saw these dates before.

Each metric is an equal-weight mean across series of the validation-selected model’s holdout result, or the named diagnostic. N sums stock-origins. Errors and widths are fractional returns. Screen is the fraction below 60% confidence, separate from 100% release abstention. Split intervals are nominally 90%. Ensemble intervals use empirical offsets only. Earlier five-stock results use a different universe and are not paired.

| Horizon | Run | Series | N | Accuracy | Balanced | Precision | Recall | F1 | MAE | RMSE | Brier | ECE | MCE | Coverage | Width | Screen |
|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|
| 1D | Control | 8 | 1103 | 0.5151 | 0.5005 | 0.1215 | 0.1100 | 0.1136 | 0.0107 | 0.0148 | 0.2531 | 0.0568 | 0.0966 | 0.8689 | 0.0422 | 0.8878 |
| 1D | Candidate | 8 | 1103 | 0.5151 | 0.4998 | 0.0938 | 0.0717 | 0.0692 | 0.0107 | 0.0148 | 0.2524 | 0.0434 | 0.1184 | 0.8671 | 0.0418 | 0.9293 |
| 1D | frequency | 8 | 1103 | 0.4857 | 0.5000 | 0.4220 | 0.8750 | 0.5686 | 0.0107 | 0.0148 | 0.2512 | 0.0439 | 0.0439 | 0.8537 | 0.0404 | 1.0000 |
| 1D | persistence | 8 | 1103 | 0.4990 | 0.4963 | 0.4789 | 0.4820 | 0.4804 | 0.0137 | 0.0173 | 0.5010 | 0.5010 | 0.5331 | 0.8820 | 0.0534 | 0.0000 |
| 1D | ensemble | 8 | 1103 | 0.5021 | 0.4878 | 0.1215 | 0.0820 | 0.0841 | 0.0107 | 0.0148 | 0.2545 | 0.0639 | 0.1201 | 0.8382 | 0.0390 | 0.8638 |
| 1D | Earlier | 5 | 709 | 0.5273 | 0.4957 | 0.1927 | 0.2269 | 0.1745 | 0.0122 | 0.0162 | 0.2502 | 0.0470 | 0.0486 | 0.8184 | 0.0419 | 1.0000 |
| 5D | Control | 7 | 1028 | 0.5808 | 0.5134 | 0.1975 | 0.0886 | 0.1110 | 0.0246 | 0.0324 | 0.2410 | 0.0577 | 0.1040 | 0.9056 | 0.1027 | 0.6071 |
| 5D | Candidate | 7 | 1028 | 0.5905 | 0.5230 | 0.2829 | 0.1515 | 0.1750 | 0.0247 | 0.0325 | 0.2417 | 0.0667 | 0.1863 | 0.9027 | 0.1023 | 0.7961 |
| 5D | frequency | 7 | 1028 | 0.4991 | 0.5000 | 0.3224 | 0.7143 | 0.4423 | 0.0251 | 0.0327 | 0.2540 | 0.1044 | 0.1044 | 0.8915 | 0.1016 | 0.8571 |
| 5D | persistence | 7 | 1028 | 0.5198 | 0.5163 | 0.4478 | 0.5026 | 0.4703 | 0.0306 | 0.0388 | 0.4802 | 0.4802 | 0.5522 | 0.8891 | 0.1222 | 0.0000 |
| 5D | ensemble | 7 | 1028 | 0.5754 | 0.5068 | 0.1833 | 0.0449 | 0.0691 | 0.0247 | 0.0325 | 0.2424 | 0.0532 | 0.1898 | 0.8133 | 0.0889 | 0.8299 |
| 5D | Earlier | 5 | 704 | 0.5657 | 0.5081 | 0.2244 | 0.2559 | 0.2269 | 0.0265 | 0.0345 | 0.2491 | 0.0515 | 0.1009 | 0.8285 | 0.0933 | 0.5953 |
| 20D | Control | 7 | 1007 | 0.5498 | 0.5000 | 0.2209 | 0.4286 | 0.2903 | 0.0553 | 0.0681 | 0.2686 | 0.1893 | 0.2821 | 0.8424 | 0.1947 | 0.1668 |
| 20D | Candidate | 7 | 1007 | 0.5498 | 0.5000 | 0.2209 | 0.4286 | 0.2903 | 0.0552 | 0.0670 | 0.2477 | 0.1148 | 0.1374 | 0.8496 | 0.1886 | 0.6064 |
| 20D | frequency | 7 | 1007 | 0.4635 | 0.5000 | 0.4635 | 1.0000 | 0.6258 | 0.0577 | 0.0692 | 0.2737 | 0.1357 | 0.1357 | 0.8327 | 0.1864 | 0.7143 |
| 20D | persistence | 7 | 1007 | 0.5141 | 0.5110 | 0.4727 | 0.5044 | 0.4823 | 0.0647 | 0.0803 | 0.4859 | 0.4859 | 0.5702 | 0.8625 | 0.2458 | 0.0000 |
| 20D | ensemble | 7 | 1007 | 0.5689 | 0.5222 | 0.2337 | 0.4269 | 0.2997 | 0.0550 | 0.0669 | 0.2460 | 0.1555 | 0.2253 | 0.6653 | 0.1586 | 0.5410 |
| 20D | Earlier | 5 | 689 | 0.6332 | 0.4961 | 0.1527 | 0.2000 | 0.1732 | 0.0571 | 0.0692 | 0.2516 | 0.1496 | 0.4020 | 0.7546 | 0.1656 | 0.4027 |
| 60D | Earlier | 1 | 141 | 0.0780 | 0.5000 | 0.0780 | 1.0000 | 0.1447 | 0.1965 | 0.2119 | 0.4581 | 0.6209 | 0.6469 | 0.5532 | 0.4340 | 0.2482 |

## Candidate diagnostics

Pooled directional accuracy by trailing volatility relative to the training median. Counts in parentheses. Spaced origins sum each series sampled every horizon. They can remain cross-correlated. Drawdown is the mean underlying asset maximum drawdown, not strategy performance.

| Horizon | Positive labels | Higher volatility | Lower or equal | Spaced origins | Drawdown |
|---|---|---|---|---|---|
| 1D | 47.87% | 50.47% (640) | 54.00% (463) | 1103 | -16.33% |
| 5D | 42.90% | 58.85% (627) | 59.10% (401) | 210 | -17.57% |
| 20D | 45.98% | 50.52% (669) | 63.61% (338) | 54 | -18.40% |

All 22 candidates are evaluation-only with unverified historical vintage. Repeated overlapping return windows do not add independent labels. No release was authorized.

- 1D — 8/8 unstable walk-forward results and low confidence, 7/8 failed a baseline gate.
- 5D — 7/7 insufficient calibration, 6/7 unstable and 6/7 failed a baseline gate.
- 20D — 7/7 failed calibration and stability, with only 6–8 spaced origins per series against 30 required.
- 60D — no paired estimate. Six segments lacked class support and five lacked history. Only INFY was measurable in the earlier experiment, with three spaced origins, poor coverage and unstable folds.

Verified historical inputs remain research evidence only. Historical replay requires a release valid at the requested cutoff. Do not substitute a current model or change thresholds.
