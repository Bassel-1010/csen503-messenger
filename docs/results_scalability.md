# Scalability results (server: 127.0.0.1:8000)

Each client sends 20 messages of 4 characters ("load"), 50 ms apart, and times send -> ack. 3 run(s) per level; avg and p95 are the mean over the runs, max is the worst single message, 'avg range' is the lowest..highest run average.

| Clients | samples | ack round trip avg (ms) | avg range (ms) | p95 (ms) | max (ms) | throughput (msg/s) |
|---|---|---|---|---|---|---|
| 1 | 60 | 7.7 | 7.3..8.1 | 11.2 | 12.0 | 16 |
| 10 | 600 | 16.6 | 16.0..17.6 | 28.6 | 37.1 | 141 |
| 50 | 3000 | 66.9 | 62.5..71.8 | 96.4 | 143.9 | 434 |
| 100 | 6000 | 166.4 | 163.1..170.2 | 237.2 | 316.9 | 456 |
