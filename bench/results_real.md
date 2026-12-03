| workload | dataset | input | output | iters | pdl MPS (s) | pdl MPS host loop (s) | Soufflé 15T (s) | pdl vs Soufflé |
|---|---|---|---|---|---|---|---|---|
| reach | fe_sphere | 49,152 | 78,557,912 | 189 | 1.82 | 1.11 | 12.22 | 6.7× |
| reach | CA-HepTh | 51,971 | 74,619,885 | 19 | 2.68 | 5.45 | 10.64 | 4.0× |
| reach | ego-Facebook | 88,234 | 2,508,102 | 18 | 0.11 | 0.06 | 0.29 | 2.7× |
| reach | Gnutella31 | 147,892 | – |  | OOM | OOM | OOM | – |
| reach | fe_body | 163,734 | 156,120,489 | 189 | 4.46 | 2.87 | 18.18 | 4.1× |
| reach | usroads | 165,435 | – |  | OOM | OOM | OOM | – |
| reach | loc-Brightkite | 214,078 | 138,269,412 | 25 | 7.61 | 2.30 | 15.82 | 2.1× |
| reach | SF.cedge | 221,802 | 80,498,014 | 288 | 1.41 | 1.06 | 8.13 | 5.8× |
| reach | fe_ocean | 409,593 | – |  | OOM | OOM | OOM | – |
| reach | vsp_finan | 552,020 | – |  | OOM | OOM | OOM | – |
| reach | com-dblp | 1,049,866 | – |  | OOM | OOM | OOM | – |
| sg | fe_sphere | 49,152 | 205,814,096 | 128 | 16.90 | 4.58 | 31.34 | 1.9× |
| sg | CA-HepTh | 51,971 | 74,618,689 | 10 | 11.04 | OOM | 20.39 | 1.8× |
| sg | ego-Facebook | 88,234 | 15,018,986 | 14 | 16.84 | 6.34 | 21.17 | 1.3× |
| sg | Gnutella31 | 147,892 | – |  | OOM | OOM | OOM | – |
| sg | fe_body | 163,734 | 408,443,204 | 126 | 43.62 | OOM | 53.19 | 1.2× |
| sg | usroads | 165,435 | – |  | OOM | OOM | OOM | – |
| sg | loc-Brightkite | 214,078 | 92,398,050 | 19 | 26.70 | 11.56 | 50.31 | 1.9× |
| sg | SF.cedge | 221,802 | 382,418,182 | 270 | 8.68 | OOM | 37.66 | 4.3× |
| sg | fe_ocean | 409,593 | 65,941,441 | 78 | 1.90 | 1.06 | 9.81 | 5.2× |
| cspa | httpd | 1,510,411 | 1,365,306 |  | OOM | OOM | 22.54 | – |
| cspa | linux | 9,484,215 | 5,509,641 | 29 | 4.58 | 0.90 | 5.01 | 1.1× |
| cspa | postgresql | 4,678,543 | 3,712,452 | 35 | 7.83 | OOM | 26.61 | 3.4× |
