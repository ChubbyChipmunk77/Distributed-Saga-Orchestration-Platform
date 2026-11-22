"""Starts every Harmony process for local use: uv run python run.py

A process that dies is started again, so you can `kill -9` an engine and watch recovery.
"""
import os
import signal
import subprocess
import sys
import time

PROCESSES = {
    "api": ["-m", "uvicorn", "main:app", "--port", "8000"],
    "engine-1": ["-m", "src.engine.worker"],
    "engine-2": ["-m", "src.engine.worker"],
    "relay": ["-m", "src.webhooks.relay"],
    "webhooks": ["-m", "src.webhooks.worker"],
}

def main():
    os.chdir(os.path.dirname(os.path.abspath(__file__)))
    subprocess.run([sys.executable, "-m", "alembic", "upgrade", "head"], check=True)
    running = {}
    # `kill` should clean up the children the same way Ctrl+C does
    signal.signal(signal.SIGTERM, signal.default_int_handler)
    try:
        while True:
            for name, args in PROCESSES.items():
                if name not in running or running[name].poll() is not None:
                    running[name] = subprocess.Popen([sys.executable, *args])
                    print(f"[run] {name} started, pid {running[name].pid}", flush=True)
                    if name.startswith("engine"):
                        pids = [str(p.pid) for n, p in running.items() if n.startswith("engine")]
                        with open(".engine.pids", "w") as file:
                            file.write("\n".join(pids))
            time.sleep(1)
    except KeyboardInterrupt:
        pass
    finally:
        # a second signal must not cut the cleanup in half
        signal.signal(signal.SIGTERM, signal.SIG_IGN)
        signal.signal(signal.SIGINT, signal.SIG_IGN)
        for process in running.values():
            process.terminate()
        for process in running.values():
            process.wait(timeout=10)

if __name__ == "__main__":
    main()
