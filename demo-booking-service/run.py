"""Starts all demo tenant services: uv run python run.py. A crashed one is restarted."""
import os
import signal
import subprocess
import sys
import time

SERVICES = {"flight-service": 8101, "hotel-service": 8102, "payment-service": 8103,
    "inventory-service": 8104, "merchant-webhook": 8105}

def main():
    os.chdir(os.path.dirname(os.path.abspath(__file__)))
    running = {}
    # `kill` should clean up the children the same way Ctrl+C does
    signal.signal(signal.SIGTERM, signal.default_int_handler)
    try:
        while True:
            for name, port in SERVICES.items():
                if name not in running or running[name].poll() is not None:
                    running[name] = subprocess.Popen([sys.executable, "-m", "uvicorn", "main:app",
                        "--app-dir", name, "--port", str(port)])
                    print(f"[run] {name} on {port}, pid {running[name].pid}", flush=True)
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
