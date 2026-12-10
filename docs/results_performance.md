# Performance results (server: 192.168.1.5:8000)

## 1. Latency: send until the recipient has the message

| Protocol | avg (ms) | median (ms) | p95 (ms) | max (ms) |
|---|---|---|---|---|
| WebSocket | 111.8 | 14.1 | 894.2 | 2122.1 |
| HTTP polling (1 s) | 631.8 | 542.4 | 1015.4 | 8180.5 |

## 2. Scalability: WebSocket clients all sending at once

| Clients | ack round trip avg (ms) | p95 (ms) | max (ms) | throughput (msg/s) |
|---|---|---|---|---|
| 1 | 28.1 | 51.1 | 51.1 | 12 |
| 10 | 58.6 | 85.3 | 131.6 | 93 |
| 50 | 939.3 | 2830.7 | 4868.2 | 50 |
| 100 | 916.6 | 1253.3 | 1463.7 | 100 |

## 3. Group chat: send until members have the message

| Group size | avg per member (ms) | last member avg (ms) | last member p95 (ms) |
|---|---|---|---|
| 2 | 10.5 | 10.5 | 13.7 |
| 5 | 10.9 | 11.1 | 15.6 |
| 10 | 12.3 | 12.8 | 15.7 |

