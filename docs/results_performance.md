# Performance results (server: 192.168.1.5:8000)

## 1. Latency: send until the recipient has the message

| Protocol | avg (ms) | median (ms) | p95 (ms) | max (ms) |
|---|---|---|---|---|
| WebSocket | 111.8 | 14.1 | 894.2 | 2122.1 |
| HTTP polling (1 s) | 631.8 | 542.4 | 1015.4 | 8180.5 |

## 2. Scalability: WebSocket clients all sending at once

Re-measured with 3 runs per level: see `results_scalability.md` (report section 4.2).
This single run gave inconsistent numbers (50 clients slower than 100), so it is no longer used.

## 3. Group chat: send until members have the message

| Group size | avg per member (ms) | last member avg (ms) | last member p95 (ms) |
|---|---|---|---|
| 2 | 10.5 | 10.5 | 13.7 |
| 5 | 10.9 | 11.1 | 15.6 |
| 10 | 12.3 | 12.8 | 15.7 |

