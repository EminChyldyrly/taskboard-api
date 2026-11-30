"""Run a bounded concurrent smoke check against a local Taskboard instance."""
import argparse
from concurrent.futures import ThreadPoolExecutor
from statistics import quantiles
from time import perf_counter
from urllib.request import urlopen


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--port", type=int, default=8000)
    args = parser.parse_args()
    url = f"http://127.0.0.1:{args.port}/ready"

    def request(_):
        start = perf_counter()
        with urlopen(url, timeout=5) as response:
            if response.status != 200:
                raise RuntimeError(f"Unexpected status {response.status}")
            response.read()
        return (perf_counter() - start) * 1000

    with ThreadPoolExecutor(max_workers=8) as pool:
        latencies = list(pool.map(request, range(100)))
    print(f"{len(latencies)} successful requests, p95 {quantiles(latencies, n=20)[18]:.1f} ms")


if __name__ == "__main__":
    main()
