| Extractor | n | Fact P / R / F1 | Entity F1 | JSON valid (1st / repaired) | Dropped by guard ("invented") | Facts not in gold | Secret leaks | Median latency |
|---|---|---|---|---|---|---|---|---|
| prompt (`qwen2.5-1.5b-instruct`) | 87 | 0.000 / 0.000 / **0.000** | 0.101 | 41/87 / 41/87 | 45/45 (100.0%) | 0/0 | 0 | 5898 ms |
| qlora (`engram-extractor`) | 87 | 0.979 / 0.817 / **0.891** | 0.918 | 87/87 / 87/87 | 13/109 (11.9%) | 2/96 | 0 | 2090 ms |

Guard drops by reason, and fact F1 on the raw output before the guard (diagnostic):

| Extractor | Quarantined (invalid JSON/schema) | Undeclared subject | Undeclared entity object | Evidence not in input | Pre-guard fact P / R / F1 |
|---|---|---|---|---|---|
| prompt | 46/87 | 42 | 0 | 3 | 0.286 / 0.278 / 0.282 |
| qlora | 0/87 | 0 | 13 | 0 | 0.982 / 0.930 / 0.955 |

Fact F1 by slice, after the guard (P / R / F1; matched / predicted / gold):

| Slice | prompt | qlora |
|---|---|---|
| adversarial | 0.00 / 0.00 / **0.00** (0/0/7) | 1.00 / 1.00 / **1.00** (7/7/7) |
| document | 0.00 / 0.00 / **0.00** (0/0/27) | 0.89 / 0.63 / **0.74** (17/19/27) |
| personal | 0.00 / 0.00 / **0.00** (0/0/51) | 1.00 / 0.86 / **0.93** (44/44/51) |
| scam | 0.00 / 0.00 / **0.00** (0/0/30) | 1.00 / 0.87 / **0.93** (26/26/30) |
