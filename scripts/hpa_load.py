import argparse
import asyncio
import json
import time
from pathlib import Path

import httpx


async def run(args):
    token = Path(args.token_file).read_text().strip()
    statuses = {}
    latencies = []
    started = time.monotonic()
    semaphore = asyncio.Semaphore(40)
    tasks = set()

    async def request(client):
        async with semaphore:
            before = time.monotonic()
            try:
                response = await client.get(args.url)
                code = str(response.status_code)
            except httpx.TransportError:
                code = "transport-error"
            statuses[code] = statuses.get(code, 0) + 1
            latencies.append(time.monotonic() - before)

    async with httpx.AsyncClient(headers={"Authorization": "Bearer " + token}, timeout=5, limits=httpx.Limits(max_connections=40)) as client:
        sequence = 0
        while time.monotonic() - started < args.seconds:
            if len(tasks) < 80:
                task = asyncio.create_task(request(client))
                tasks.add(task)
                task.add_done_callback(tasks.discard)
            sequence += 1
            await asyncio.sleep(max(0, started + sequence / args.rps - time.monotonic()))
        await asyncio.gather(*tasks)
    elapsed = time.monotonic() - started
    print(json.dumps({"requestedRps": args.rps, "elapsedSeconds": round(elapsed, 2), "statuses": statuses, "requests": sum(statuses.values()), "meanLatencyMs": round(sum(latencies) / max(len(latencies), 1) * 1000, 2)}), flush=True)


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--url", default="http://shipping-nginx-hpa/api/shipments")
    parser.add_argument("--token-file", default="/credentials/token")
    parser.add_argument("--rps", type=float, required=True)
    parser.add_argument("--seconds", type=int, default=300)
    settings = parser.parse_args()
    if not 0 < settings.rps <= 500 or not 1 <= settings.seconds <= 900:
        parser.error("Bounded load only: 0 < rps <= 500 and 1 <= seconds <= 900")
    asyncio.run(run(settings))
