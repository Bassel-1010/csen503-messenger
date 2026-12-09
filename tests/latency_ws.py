# tests/latency_ws.py - round-trip latency: send chat -> receive ack, 100 messages
# usage: python tests/latency_ws.py <server-ip>:8000
import asyncio, json, time, statistics, uuid, sys
import websockets


async def main(host):
    rtts = []
    async with websockets.connect(f"ws://{host}/ws?token=latency_user") as ws:
        for i in range(100):
            cid = str(uuid.uuid4())
            t0 = time.perf_counter()
            await ws.send(json.dumps({"type": "chat", "client_msg_id": cid,
                                      "to": "nobody", "text": f"ping {i}"}))
            while True:
                m = json.loads(await ws.recv())
                if m.get("type") == "ack" and m["client_msg_id"] == cid:
                    break
            rtts.append((time.perf_counter() - t0) * 1000)
    rtts.sort()
    print(f"avg {statistics.mean(rtts):.2f} ms | median {statistics.median(rtts):.2f} | "
          f"p95 {rtts[94]:.2f} | min {rtts[0]:.2f} | max {rtts[-1]:.2f}")


asyncio.run(main(sys.argv[1] if len(sys.argv) > 1 else "localhost:8000"))