"""Start (or stop) the local model servers. python -m sim_lab_v6.serve [stop]"""
import os, subprocess, sys, time
from pathlib import Path
import httpx
from .config import CACHE, EMBED_LOCAL_GGUF, EMBED_LOCAL_PORT, MODELS


def main(stop=False):
    if stop:
        subprocess.run(["pkill", "-x", "llama-server"]); return
    binary = next(Path(CACHE / "llama").glob("*/llama-server"))
    env = {**os.environ, "LD_LIBRARY_PATH": str(binary.parent)}
    # LFM2: one slot each for Fetcher, Cleaner, Verifier, so every role keeps its cached system prompt.
    # Qwen3 (Judge + Filler): its KV cache costs ~114 KB/token, so it gets a single 2k slot, 8-bit, to fit a 2 GB machine.
    shape = {8101: ["-c", "5376", "-np", "3", "-ub", "256"], 8102: ["-c", "2048", "-np", "1", "-ctk", "q8_0", "-ctv", "q8_0", "-fa", "on", "-ub", "128"]}
    jobs = [(m.port, m.gguf, [*shape[m.port], "--jinja", "--cache-ram", "0", "-lm", "none", "-b", "512"]) for m in MODELS.values() if m.backend == "local"]
    jobs.append((EMBED_LOCAL_PORT, EMBED_LOCAL_GGUF, ["--embedding", "-c", "2048", "-np", "1", "-ub", "512", "--pooling", "cls", "-lm", "none"]))
    for port, gguf, extra in jobs:
        try:
            if httpx.get(f"http://127.0.0.1:{port}/health", timeout=1).status_code == 200:
                print(port, "already up"); continue
        except httpx.HTTPError:
            pass
        log = open(f"/tmp/llama_{port}.log", "w")
        subprocess.Popen([str(binary), "-m", str(CACHE / "models" / gguf), "--host", "127.0.0.1", "--port", str(port), "-t", "2", "-fit", "off", "--no-ui", *extra],
                         env=env, stdout=log, stderr=log, stdin=subprocess.DEVNULL, start_new_session=True)
        for _ in range(60):
            try:
                if httpx.get(f"http://127.0.0.1:{port}/health", timeout=1).status_code == 200:
                    print(port, gguf, "up"); break
            except httpx.HTTPError:
                pass
            time.sleep(1)
        else:
            print(port, "FAILED, see", log.name)


if __name__ == "__main__":
    main("stop" in sys.argv)
