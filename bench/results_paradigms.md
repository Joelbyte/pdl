Seconds (evaluation; MPS: second run, compilation excluded); `ok`: the answer was checked against an independent computation.


**N-queens (CSPLib 54)**

| problem | size | encoding | system | answer | ok | s |
|---|---|---|---|---|---|---|
| count all solutions | 10 | sets + counting semiring | pdl cpu | 724 | ✓ | 0.031 |
| count all solutions | 10 | sets + counting semiring | pdl mps | 724 | ✓ | 0.036 |
| count all solutions | 10 | list terms, complete | pdl cpu | 724 | ✓ | 0.087 |
| count all solutions | 10 | list terms, complete | pdl mps | 724 | ✓ | 0.051 |
| count all solutions | 10 | list terms, on demand | pdl cpu | 724 | ✓ | 0.318 |
| count all solutions | 10 | list terms, on demand | pdl mps | 724 | ✓ | 0.244 |
| count all solutions | 10 | CLP(FD) search | fastfd | 724 | ✓ | 0.007 |
| count all solutions | 12 | sets + counting semiring | pdl cpu | 14200 | ✓ | 0.313 |
| count all solutions | 12 | sets + counting semiring | pdl mps | 14200 | ✓ | 0.139 |
| count all solutions | 12 | list terms, complete | pdl cpu | 14200 | ✓ | 1.472 |
| count all solutions | 12 | list terms, complete | pdl mps | 14200 | ✓ | 0.435 |
| count all solutions | 12 | list terms, on demand | pdl cpu | 14200 | ✓ | 7.090 |
| count all solutions | 12 | CLP(FD) search | fastfd | 14200 | ✓ | 0.153 |
| count all solutions | 13 | sets + counting semiring | pdl cpu | 73712 | ✓ | 1.888 |
| count all solutions | 13 | sets + counting semiring | pdl mps | 73712 | ✓ | 0.687 |
| count all solutions | 13 | list terms, complete | pdl cpu | 73712 | ✓ | 9.219 |
| count all solutions | 13 | list terms, complete | pdl mps | 73712 | ✓ | 3.107 |
| count all solutions | 13 | list terms, on demand | pdl cpu | > 60 s |  |  |
| count all solutions | 13 | CLP(FD) search | fastfd | 73712 | ✓ | 0.837 |

**8-puzzle**

| problem | size | encoding | system | answer | ok | s |
|---|---|---|---|---|---|---|
| BFS distances, whole space | 9!/2 | integer state (div/mod) | pdl cpu | (181440, 31) | ✓ | 0.106 |
| BFS distances, whole space | 9!/2 | 9 columns, 24 rules | pdl cpu | (181440, 31) | ✓ | 0.140 |
| BFS distances, whole space | 9!/2 | integer state (div/mod) | pdl mps | (181440, 31) | ✓ | 0.100 |
| BFS distances, whole space | 9!/2 | 9 columns, 24 rules | pdl mps | (181440, 31) | ✓ | 0.064 |
| BFS distances, depth 14 | 14 | integer state (div/mod) | pdl cpu | (4767, 14) | ✓ | 0.012 |
| BFS distances, depth 14 | 14 | list terms | pdl cpu | (4767, 14) | ✓ | 1.089 |
| BFS distances, depth 17 | 17 | integer state (div/mod) | pdl cpu | (17402, 17) | ✓ | 0.020 |
| BFS distances, depth 17 | 17 | list terms | pdl cpu | (17402, 17) | ✓ | 2.830 |
| BFS distances, depth 17 | 17 | list terms | pdl mps | (17402, 17) | ✓ | 1.604 |
| BFS distances, depth 20 | 20 | integer state (div/mod) | pdl cpu | (54802, 20) | ✓ | 0.033 |
| BFS distances, depth 20 | 20 | list terms | pdl cpu | (54802, 20) | ✓ | 9.479 |
| BFS distances, depth 20 | 20 | list terms | pdl mps | (54802, 20) | ✓ | 3.487 |
| BFS distances, depth 22 | 22 | integer state (div/mod) | pdl cpu | (95864, 22) | ✓ | 0.049 |
| BFS distances, depth 22 | 22 | list terms | pdl cpu | (95864, 22) | ✓ | 16.374 |
| BFS distances, whole space | 9!/2 | dict BFS | Python | (181440, 31) | ✓ | 0.109 |

**points-to (Doop style)**

| problem | size | encoding | system | answer | ok | s |
|---|---|---|---|---|---|---|
| 2-call-site, 1-heap | 100 | contexts as columns | pdl cpu | (13041, 4190) |  | 0.144 |
| 2-call-site, 1-heap | 100 | contexts as list terms | pdl cpu | (13041, 4190) |  | 0.046 |
| 2-call-site, 1-heap | 100 | contexts as columns | pdl mps | (13041, 4190) |  | 0.139 |
| 2-call-site, 1-heap | 100 | contexts as list terms | pdl mps | (13041, 4190) |  | 0.066 |
| 2-call-site, 1-heap | 100 | contexts as columns | Soufflé | (13041, 4190) |  | 0.141 |
| 2-call-site, 1-heap | 100 | contexts as records | Soufflé | (13041, 4190) |  | 0.136 |
| 2-call-site, 1-heap | 200 | contexts as columns | pdl cpu | (157675, 33304) |  | 0.716 |
| 2-call-site, 1-heap | 200 | contexts as list terms | pdl cpu | (157675, 33304) |  | 1.386 |
| 2-call-site, 1-heap | 200 | contexts as columns | pdl mps | (157675, 33304) |  | 0.803 |
| 2-call-site, 1-heap | 200 | contexts as list terms | pdl mps | (157675, 33304) |  | 1.348 |
| 2-call-site, 1-heap | 200 | contexts as columns | Soufflé | (157675, 33304) |  | 0.450 |
| 2-call-site, 1-heap | 200 | contexts as records | Soufflé | (157675, 33304) |  | 0.775 |
| 3-call-site, 1-heap | 100 | contexts as list terms | pdl cpu | (24454, 4190) |  | 0.538 |
| 3-call-site, 1-heap | 100 | contexts as list terms | pdl mps | (24454, 4190) |  | 0.560 |

**Prolog classics**

| problem | size | encoding | system | answer | ok | s |
|---|---|---|---|---|---|---|
| nrev | 30 | list terms, on demand | pdl cpu | 30 | ✓ | 0.253 |
| nrev | 30 | list terms, on demand | pdl mps | 30 | ✓ | 0.318 |
| nrev | 30 | plain Prolog | SWI | 30 | ✓ | 0.000 |
| nrev | 60 | list terms, on demand | pdl cpu | 60 | ✓ | 0.977 |
| nrev | 60 | list terms, on demand | pdl mps | 60 | ✓ | 1.034 |
| nrev | 60 | plain Prolog | SWI | 60 | ✓ | 0.000 |
| hanoi with move list | 8 | list terms, on demand | pdl cpu | 255 | ✓ | 0.300 |
| hanoi with move list | 8 | plain Prolog | SWI | 255 | ✓ | 0.000 |
| hanoi with move list | 11 | list terms, on demand | pdl cpu | 2047 | ✓ | 2.213 |
| hanoi with move list | 11 | list terms, on demand | pdl mps | 2047 | ✓ | 2.287 |
| hanoi with move list | 11 | plain Prolog | SWI | 2047 | ✓ | 0.000 |
| tak(18, 12, 6) |  | integers, on demand | pdl cpu | 7 | ✓ | 0.624 |
| tak(18, 12, 6) |  | tabled Prolog | SWI | 7 | ✓ | 0.000 |
| deriv (van Roy) |  | terms + type tests, on demand | pdl cpu | 1*3*x^2+((1/x*exp(x)-log(x)*(exp(x)*1))/exp(x)^2*x+log(x)/exp(x)*1)-(0*x+3*1) | ✓ | 0.021 |
| deriv (van Roy) |  | plain Prolog | SWI | 1*3*x^2+((1/x*exp(x)-log(x)*(exp(x)*1))/exp(x)^2*x+log(x)/exp(x)*1)-(0*x+3*1) |  | 0.000 |

**MU puzzle (Hofstadter)**

| problem | size | encoding | system | answer | ok | s |
|---|---|---|---|---|---|---|
| strings reachable, length <= L | 12 | list terms, on demand (app/3) | pdl cpu | 216 | ✓ | 0.614 |
| strings reachable, length <= L | 12 | list terms, complete (hand-made splits) | pdl cpu | 216 | ✓ | 0.490 |
| strings reachable, length <= L | 12 | tabled Prolog | SWI | 216 | ✓ | 0.002 |
| strings reachable, length <= L | 12 | set BFS | Python | 216 | ✓ | 0.000 |
| strings reachable, length <= L | 16 | list terms, on demand (app/3) | pdl cpu | 1741 | ✓ | 1.635 |
| strings reachable, length <= L | 16 | list terms, complete (hand-made splits) | pdl cpu | 1741 | ✓ | 1.306 |
| strings reachable, length <= L | 16 | tabled Prolog | SWI | 1741 | ✓ | 0.019 |
| strings reachable, length <= L | 16 | set BFS | Python | 1741 | ✓ | 0.002 |
| strings reachable, length <= L | 20 | list terms, on demand (app/3) | pdl cpu | 13494 | ✓ | 4.366 |
| strings reachable, length <= L | 20 | list terms, complete (hand-made splits) | pdl cpu | 13494 | ✓ | 3.690 |
| strings reachable, length <= L | 20 | tabled Prolog | SWI | 13494 | ✓ | 0.195 |
| strings reachable, length <= L | 20 | set BFS | Python | 13494 | ✓ | 0.021 |

**CHC safety (CHC-COMP style)**

| problem | size | encoding | system | answer | ok | s |
|---|---|---|---|---|---|---|
| counter |  | CLP dbm | pdl cpu | safe | ✓ | 0.021 |
| counter |  | CLP oct | pdl cpu | safe | ✓ | 0.028 |
| sync |  | CLP dbm | pdl cpu | safe | ✓ | 0.002 |
| sync |  | CLP oct | pdl cpu | safe | ✓ | 0.003 |
| octagon |  | CLP dbm | pdl cpu | rejected (not a difference-bound constraint) |  |  |
| octagon |  | CLP oct | pdl cpu | safe | ✓ | 0.042 |
| wrap |  | CLP dbm | pdl cpu | unsafe | ✓ | 0.004 |
| wrap |  | CLP oct | pdl cpu | unsafe | ✓ | 0.006 |
| lock |  | CLP dbm | pdl cpu | safe | ✓ | 0.002 |
| lock |  | CLP oct | pdl cpu | safe | ✓ | 0.003 |

**Fischer mutual exclusion**

| problem | size | encoding | system | answer | ok | s |
|---|---|---|---|---|---|---|
| zones, safety | 4 | CLP dbm | pdl cpu | 3077 zones, mutex holds | ✓ | 0.271 |
| zones, safety | 4 | CLP dbm | pdl mps | 3077 zones, mutex holds | ✓ | 0.067 |
| zones, safety | 5 | CLP dbm | pdl cpu | 46361 zones, mutex holds | ✓ | 6.856 |
| zones, safety | 5 | CLP dbm | pdl mps | 46361 zones, mutex holds | ✓ | 0.320 |
| zones, safety | 6 | CLP dbm | pdl cpu | > 60 s |  |  |
| zones, safety | 6 | CLP dbm | pdl mps | 835735 zones, mutex holds | ✓ | 9.800 |
