import subprocess
import os
import sys
import time
import re
import threading
from dashboard import run_dashboard

# Configuration
TOTAL_PAGES = 1895
NUM_WORKERS = 5
DASHBOARD_PORT = 5005

WORKERS = [
    {"id": 1, "start": 1,    "end": 380,  "color": "#4facfe"},
    {"id": 2, "start": 381,  "end": 760,  "color": "#00f2fe"},
    {"id": 3, "start": 761,  "end": 1140, "color": "#f093fb"},
    {"id": 4, "start": 1141, "end": 1520, "color": "#f5576c"},
    {"id": 5, "start": 1521, "end": 1895, "color": "#43e97b"},
]

PROCS = {}

def start_tunnel():
    print("[Cloudflare] Starting tunnel...")
    proc = subprocess.Popen(
        ['cloudflared', 'tunnel', '--url', f'http://localhost:{DASHBOARD_PORT}'],
        stdout=subprocess.PIPE,
        stderr=subprocess.PIPE,
        text=True
    )
    
    def monitor_tunnel(pipe):
        for line in pipe:
            if 'trycloudflare.com' in line:
                match = re.search(r'https://[\w-]+\.trycloudflare\.com', line)
                if match:
                    print(f"\n{'='*60}")
                    print(f"🌍 PUBLIC DASHBOARD: {match.group(0)}")
                    print(f"{'='*60}\n")
    
    threading.Thread(target=monitor_tunnel, args=(proc.stderr,), daemon=True).start()

def main():
    print("🚀 Initializing CPA Firm Scraper System...")
    
    # Start Workers
    for w in WORKERS:
        print(f"[Launcher] Starting Worker {w['id']} (Pages {w['start']}-{w['end']})...")
        proc = subprocess.Popen([
            sys.executable, "worker.py", str(w['start']), str(w['end']), str(w['id'])
        ])
        PROCS[w['id']] = proc
        
    # Start Cloudflare Tunnel
    start_tunnel()
    
    # Start Dashboard (Blocking)
    print(f"[Dashboard] Starting on port {DASHBOARD_PORT}...")
    run_dashboard(WORKERS, PROCS)

if __name__ == "__main__":
    try:
        main()
    except KeyboardInterrupt:
        print("\nShutting down...")
        for p in PROCS.values():
            if p.poll() is None: p.terminate()
        sys.exit(0)
