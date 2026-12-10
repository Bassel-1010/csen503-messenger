# tests/load_test.py - performance evaluation (Person D)
#
# Run the server first, then:   python tests/load_test.py localhost:8000
# Only the scalability experiment, repeated 3 times:   python tests/load_test.py localhost:8000 --only scale --runs 3
# (run from another laptop on the same Wi-Fi, with the server's IP, to include the Wi-Fi in the measurement;
#  on the server laptop itself even its own IP goes through loopback, so that measures the server alone)
#
# Three experiments:
#   1. Latency, WebSocket vs HTTP polling (send -> recipient actually has the message)
#   2. Scalability: 1, 10, 50, 100 simultaneous WebSocket clients
#   3. Extra feature (group chat): groups of 2, 5 and 10 members
#
# Everything runs in ONE process on ONE machine, so all timestamps share the same clock.
# That is why we measure "send -> recipient received" and not phone-to-phone time.
import argparse
import asyncio
import json
import random
import statistics
import time
import uuid

import httpx
import websockets

PASSWORD = "loadtest1"


def stats(values_ms):
    v = sorted(values_ms)
    return {"avg": statistics.mean(v), "median": statistics.median(v),
            "p95": v[min(len(v) - 1, int(len(v) * 0.95))], "max": v[-1]}


def row(label, s):
    return f"| {label} | {s['avg']:.1f} | {s['median']:.1f} | {s['p95']:.1f} | {s['max']:.1f} |"


HEADER = "| {} | avg (ms) | median (ms) | p95 (ms) | max (ms) |\n|---|---|---|---|---|"


async def get_tokens(http, count):
    """Create (or reuse) users lt0..lt{count-1} and return {username: token}."""
    sem = asyncio.Semaphore(8)          # bcrypt is slow on purpose, so do not flood the server

    async def one(i):
        name = f"lt{i}"
        async with sem:
            await http.post("/register", json={"username": name, "password": PASSWORD})  # 409 if it exists: fine
            r = await http.post("/login", json={"username": name, "password": PASSWORD})
            r.raise_for_status()
            return name, r.json()["token"]

    return dict(await asyncio.gather(*(one(i) for i in range(count))))


# ---------- experiment 1: WebSocket vs HTTP ----------

async def latency_ws(host, tokens, n):
    sender, receiver = list(tokens)[:2]
    arrived = {}
    got = asyncio.Event()

    async with websockets.connect(f"ws://{host}/ws?token={tokens[receiver]}") as rws, \
               websockets.connect(f"ws://{host}/ws?token={tokens[sender]}") as sws:
        async def receive():
            async for raw in rws:
                m = json.loads(raw)
                if m.get("type") == "message":
                    arrived[m["text"]] = time.perf_counter()
                    got.set()
        task = asyncio.create_task(receive())
        results = []
        for i in range(n):
            text = f"ws-{i}-{uuid.uuid4().hex[:6]}"
            got.clear()
            t0 = time.perf_counter()
            await sws.send(json.dumps({"type": "chat", "client_msg_id": text, "to": receiver, "text": text}))
            await asyncio.wait_for(got.wait(), 5)
            results.append((arrived[text] - t0) * 1000)
            await asyncio.sleep(random.uniform(0, 0.05))
        task.cancel()
    return results


async def latency_http(http, tokens, n):
    sender, receiver = list(tokens)[:2]
    arrived = {}
    got = asyncio.Event()
    since = 0
    # Start after what the receiver already has, so old messages do not count.
    r = await http.get("/api/poll", params={"since": 0}, headers={"Authorization": "Bearer " + tokens[receiver]})
    since = max([m["server_id"] for m in r.json()["messages"]] or [0])

    async def poll_loop():          # the same behaviour as client/js/http_client.js: poll, wait 1 s, poll...
        nonlocal since
        while True:
            r = await http.get("/api/poll", params={"since": since},
                               headers={"Authorization": "Bearer " + tokens[receiver]})
            for m in r.json()["messages"]:
                since = max(since, m["server_id"])
                arrived[m["text"]] = time.perf_counter()
                got.set()
            await asyncio.sleep(1.0)

    task = asyncio.create_task(poll_loop())
    results = []
    for i in range(n):
        # Random start time, otherwise we would always send right after a poll and hide the average wait.
        await asyncio.sleep(random.uniform(0, 1.0))
        text = f"http-{i}-{uuid.uuid4().hex[:6]}"
        got.clear()
        t0 = time.perf_counter()
        await http.post("/api/send", json={"client_msg_id": text, "to": receiver, "text": text},
                        headers={"Authorization": "Bearer " + tokens[sender]})
        await asyncio.wait_for(got.wait(), 5)
        results.append((arrived[text] - t0) * 1000)
    task.cancel()
    return results


# ---------- experiment 2: scalability ----------

async def one_client(host, token, to, msgs, out):
    async with websockets.connect(f"ws://{host}/ws?token={token}", max_queue=None) as ws:
        for _ in range(msgs):
            cid = uuid.uuid4().hex
            t0 = time.perf_counter()
            await ws.send(json.dumps({"type": "chat", "client_msg_id": cid, "to": to, "text": "load"}))
            while True:                         # skip incoming chat messages, wait for OUR ack
                m = json.loads(await ws.recv())
                if m.get("type") == "ack" and m["client_msg_id"] == cid:
                    break
            out.append((time.perf_counter() - t0) * 1000)
            await asyncio.sleep(0.05)


async def scalability(host, tokens, clients, msgs):
    names = list(tokens)[:clients]
    out = []
    t0 = time.perf_counter()
    await asyncio.gather(*(one_client(host, tokens[u], names[(i + 1) % clients], msgs, out)
                           for i, u in enumerate(names)))
    seconds = time.perf_counter() - t0
    return out, len(out) / seconds


CLIENT_LEVELS = (1, 10, 50, 100)


async def scale_only(args):
    """Scalability alone, repeated args.runs times per level; writes docs/results_scalability.md/.png."""
    async with httpx.AsyncClient(base_url=f"http://{args.host}", timeout=30) as http:
        print("Creating test users (first run takes a while: bcrypt is slow on purpose)...")
        tokens = await get_tokens(http, max(CLIENT_LEVELS))
    lines = [f"# Scalability results (server: {args.host})\n",
             f"Each client sends {args.msgs} messages of 4 characters (\"load\"), 50 ms apart, and times "
             f"send -> ack. {args.runs} run(s) per level; avg and p95 are the mean over the runs, max is the "
             f"worst single message, 'avg range' is the lowest..highest run average.\n",
             "| Clients | samples | ack round trip avg (ms) | avg range (ms) | p95 (ms) | max (ms) | throughput (msg/s) |",
             "|---|---|---|---|---|---|---|"]
    chart = []
    for clients in CLIENT_LEVELS:
        runs = []
        for r in range(args.runs):
            lat, rate = await scalability(args.host, tokens, clients, args.msgs)
            runs.append((stats(lat), rate, len(lat)))
            print(f"   {clients} clients, run {r + 1}: avg {runs[-1][0]['avg']:.1f} ms, {rate:.0f} msg/s")
        avgs = [s["avg"] for s, _, _ in runs]
        avg, p95 = statistics.mean(avgs), statistics.mean(s["p95"] for s, _, _ in runs)
        worst, rate, samples = max(s["max"] for s, _, _ in runs), statistics.mean(r for _, r, _ in runs), \
            sum(n for _, _, n in runs)
        lines.append(f"| {clients} | {samples} | {avg:.1f} | {min(avgs):.1f}..{max(avgs):.1f} | {p95:.1f} "
                     f"| {worst:.1f} | {rate:.0f} |")
        chart.append((clients, avg, p95))
    text = "\n".join(lines)
    print("\n" + text)
    with open("docs/results_scalability.md", "w") as f:
        f.write(text + "\n")
    print("Saved docs/results_scalability.md")
    try:
        import matplotlib
        matplotlib.use("Agg")
        import matplotlib.pyplot as plt
        fig, ax = plt.subplots(figsize=(5, 2.4))
        xs = [c for c, _, _ in chart]
        ax.plot(xs, [a for _, a, _ in chart], marker="o", lw=2, color="#257de0", label="average")
        ax.plot(xs, [p for _, _, p in chart], marker="o", lw=2, color="#f47230", label="p95")
        ax.set_xlabel("simultaneous WebSocket clients"); ax.set_ylabel("ack round trip (ms)")
        ax.set_xticks(xs); ax.grid(axis="y", color="#e7e7e7"); ax.legend(frameon=False)
        for side in ("top", "right"):
            ax.spines[side].set_visible(False)
        fig.tight_layout()
        fig.savefig("docs/results_scalability.png", dpi=200)
        print("Saved docs/results_scalability.png")
    except ImportError:
        print("matplotlib not installed: skipping chart")


# ---------- experiment 3: group chat ----------

async def group_latency(host, http, tokens, size, n):
    names = list(tokens)[:size]
    r = await http.post("/groups", json={"name": f"load{size}-{uuid.uuid4().hex[:4]}", "members": names},
                        headers={"Authorization": "Bearer " + tokens[names[0]]})
    r.raise_for_status()
    gid = r.json()["id"]
    sender, others = names[0], names[1:]
    arrivals = {}                                # text -> [arrival times of each member]
    done = asyncio.Event()

    async def listen(ws):
        async for raw in ws:
            m = json.loads(raw)
            if m.get("type") == "message":
                arrivals.setdefault(m["text"], []).append(time.perf_counter())
                if len(arrivals[m["text"]]) == len(others):
                    done.set()

    socks = [await websockets.connect(f"ws://{host}/ws?token={tokens[u]}") for u in names]
    tasks = [asyncio.create_task(listen(ws)) for ws in socks[1:]]
    avg_member, last_member = [], []
    for i in range(n):
        text = f"grp-{size}-{i}-{uuid.uuid4().hex[:6]}"
        done.clear()
        t0 = time.perf_counter()
        await socks[0].send(json.dumps({"type": "chat", "client_msg_id": text, "to": gid,
                                        "is_group": True, "text": text}))
        await asyncio.wait_for(done.wait(), 5)
        times = [(t - t0) * 1000 for t in arrivals[text]]
        avg_member.append(statistics.mean(times))
        last_member.append(max(times))
        await asyncio.sleep(0.02)
    for t in tasks:
        t.cancel()
    for ws in socks:
        await ws.close()
    return avg_member, last_member


async def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("host", nargs="?", default="localhost:8000")
    ap.add_argument("--n", type=int, default=100, help="messages per latency test")
    ap.add_argument("--msgs", type=int, default=20, help="messages per client in the scalability test")
    ap.add_argument("--out", default="docs/results_performance.md")
    ap.add_argument("--only", choices=["all", "scale"], default="all",
                    help="'scale' runs only the scalability experiment (own results file and chart)")
    ap.add_argument("--runs", type=int, default=1, help="repeat the scalability experiment this many times")
    args = ap.parse_args()
    if args.only == "scale":
        await scale_only(args)
        return

    report = [f"# Performance results (server: {args.host})\n"]
    async with httpx.AsyncClient(base_url=f"http://{args.host}", timeout=30) as http:
        print("Creating test users (first run takes a while: bcrypt is slow on purpose)...")
        tokens = await get_tokens(http, 100)

        print(f"1/3 latency WebSocket vs HTTP ({args.n} messages each; HTTP takes ~{args.n // 2} s)...")
        ws = stats(await latency_ws(args.host, tokens, args.n))
        ht = stats(await latency_http(http, tokens, args.n))
        report += ["## 1. Latency: send until the recipient has the message\n", HEADER.format("Protocol"),
                   row("WebSocket", ws), row("HTTP polling (1 s)", ht), ""]

        print("2/3 scalability...")
        report += ["## 2. Scalability: WebSocket clients all sending at once\n",
                   "| Clients | ack round trip avg (ms) | p95 (ms) | max (ms) | throughput (msg/s) |", "|---|---|---|---|---|"]
        for c in CLIENT_LEVELS:
            lat, rate = await scalability(args.host, tokens, c, args.msgs)
            s = stats(lat)
            report.append(f"| {c} | {s['avg']:.1f} | {s['p95']:.1f} | {s['max']:.1f} | {rate:.0f} |")
            print(f"   {c} clients: avg {s['avg']:.1f} ms")
        report.append("")

        print("3/3 group chat...")
        report += ["## 3. Group chat: send until members have the message\n",
                   "| Group size | avg per member (ms) | last member avg (ms) | last member p95 (ms) |", "|---|---|---|---|"]
        groups = []
        for size in (2, 5, 10):
            avg_m, last_m = await group_latency(args.host, http, tokens, size, args.n)
            l = stats(last_m)
            groups.append((size, statistics.mean(avg_m)))
            report.append(f"| {size} | {statistics.mean(avg_m):.1f} | {l['avg']:.1f} | {l['p95']:.1f} |")
        report.append("")

    text = "\n".join(report)
    print("\n" + text)
    with open(args.out, "w") as f:
        f.write(text + "\n")
    print(f"Saved {args.out}")

    save_summary_chart(ws["avg"], ht["avg"], groups)


def save_summary_chart(ws_avg, http_avg, groups):
    """docs/results_chart.png: latency per protocol and group latency. Scalability has its own chart
    (docs/results_scalability.png, from --only scale), so it is not repeated here."""
    try:                                         # optional chart for the PDF (pip install matplotlib)
        import matplotlib
        matplotlib.use("Agg")
        import matplotlib.pyplot as plt
    except ImportError:
        print("matplotlib not installed: skipping chart")
        return
    fig, ax = plt.subplots(1, 2, figsize=(8, 2.6))
    panels = [(ax[0], ["WebSocket", "HTTP polling"], [ws_avg, http_avg], "Average latency per protocol", None),
              (ax[1], [str(size) for size, _ in groups], [avg for _, avg in groups],
               "Group chat: average latency per member", "members in the group")]
    for a, labels, values, title, xlabel in panels:
        bars = a.bar(labels, values, width=0.5, color="#257de0")
        a.bar_label(bars, fmt="%.1f ms", fontsize=9)          # value on each bar
        a.set_title(title, fontsize=10); a.set_ylabel("ms")
        if xlabel:
            a.set_xlabel(xlabel)
        a.margins(y=0.15); a.grid(axis="y", color="#e7e7e7"); a.set_axisbelow(True)
        for side in ("top", "right"):
            a.spines[side].set_visible(False)
    fig.tight_layout()
    fig.savefig("docs/results_chart.png", dpi=200)
    print("Saved docs/results_chart.png")


if __name__ == "__main__":      # guard: pytest also imports files ending in _test.py
    asyncio.run(main())
