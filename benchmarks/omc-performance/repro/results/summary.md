| configuration | T1 ms/read | T2 extra ms/read | T3 ms/sample | T1 | T2 | T3 | T4 | T5 (guard) | T6 (guard) |
|---|---|---|---|---|---|---|---|---|---|
| `omc-1.27.2` | -0.054 | -0.070 | 0.163 | PASS | PASS | PASS | PASS | FAIL | PASS |
| `omc-1.28.0` | 4.202 | 45.630 | 21.578 | FAIL | FAIL | FAIL | FAIL | PASS | PASS |
| `omc-1.28.0-rust` | 2.512 | 78.410 | 17.932 | FAIL | FAIL | FAIL | FAIL | PASS | PASS |
| `omc-1.28.0 --loadMissingLibraries=false` | 0.004 | 45.430 | 4.289 | PASS | FAIL | FAIL | PASS | FAIL | PASS |
| `omc-1.28.0 -d=-nfScripting` | -0.044 | -0.010 | 0.171 | PASS | PASS | PASS | PASS | FAIL | PASS |
| `omc-1.28.0-rust --loadMissingLibraries=false` | -0.002 | 107.590 | 7.878 | PASS | FAIL | FAIL | PASS | FAIL | PASS |
| `omc-1.28.0-rust -d=-nfScripting` | -0.054 | 0.080 | 0.388 | PASS | PASS | PASS | PASS | FAIL | PASS |

Limits: T1 < 0.5 ms, T2 < 0.5 ms, T3 < 2 ms. Times are medians of 3 rounds; values near zero or below it are timing noise.
