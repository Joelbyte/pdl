| workload | operation | library(gpu) | SWI-Prolog tabling |
|---|---|---|---|
| TC random graph (2.6M answers) | bulk load 4k facts from Prolog DB | 1 ms | – |
|  | full evaluation | 39 ms (run 39 ms) | 1020 ms |
|  | build CPU index for path(+,-) and path(-,+) (once per evaluation) | 119 ms | – |
|  | point query path(+,-), first answer | 15.1 µs | 204.4 µs (new table per call) |
|  | point query path(+,-), all ≈1046 answers | 210 µs | 34 µs |
|  | membership path(+,+) | 9.3 µs | 26.8 µs |
|  | enumerate all answers into Prolog | 712 ms | 85 ms |
|  | count all answers (gpu_count/3) | 0 ms | – |
|  | assert 1 new edge, then path(0,_) — incremental | 13.3 ms (engine update 3.0 ms; median 1 new answers; incremental) | 0.5 ms re-tabling path(0,_) only; 1047 ms for all of path |
|  | assert 1 edge to a new node, then path(0,_) — incremental | 17.5 ms (engine update 3.4 ms; median 2 new answers; incremental) | – |
|  | gpu_load 100 new edges, then path(0,_) — incremental | 76.3 ms (engine update 39.8 ms; median 145,024 new answers; incremental) | – |
|  | any retract, then path(0,_) — full re-evaluation | 57.2 ms (engine update 42.6 ms; median 0 new answers; full) | – |
| Points-to (3.8M answers) | bulk load 1.0M facts from Prolog DB (consult: 4.3 s) | 531 ms | – |
|  | full evaluation | 535 ms (run 507 ms) | > 120 s (did not finish) |
|  | point query pts(+,-), first answer | 8.0 µs | – |
|  | point query pts(+,-), all answers | 8 µs | – |
|  | enumerate all answers into Prolog | 999 ms | – |
|  | assert 1 assign/2 fact, then pts(0,_) — incremental | 40.2 ms (engine update 31.3 ms; median 22 new answers; incremental) | – |
