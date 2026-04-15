from flask import Flask, render_template_string, Response, request
import json
import os
import time
import csv
import threading

app = Flask(__name__)

# Global list of workers and their process handles
GLOBAL_WORKERS = []
GLOBAL_PROCS = {}

def get_worker_stats(w):
    worker_id = w['id']
    state_file = f"state_firm_{worker_id}.json"
    firm_csv = f"firms_{worker_id}.csv"
    cpa_csv = f"mapped_cpas_{worker_id}.csv"
    
    current_page = w['start']
    if os.path.exists(state_file):
        try:
            with open(state_file, 'r') as f:
                current_page = json.load(f).get('page', w['start'])
        except: pass
    
    firm_count = 0
    if os.path.exists(firm_csv):
        try:
            with open(firm_csv, 'r', encoding='utf-8') as f:
                firm_count = sum(1 for line in f) - 1 # Subtract header
        except: pass
        
    cpa_count = 0
    if os.path.exists(cpa_csv):
        try:
            with open(cpa_csv, 'r', encoding='utf-8') as f:
                cpa_count = sum(1 for line in f) - 1
        except: pass

    total_pages = w['end'] - w['start'] + 1
    completed_pages = current_page - w['start']
    progress = (completed_pages / total_pages) * 100 if total_pages > 0 else 0
    pages_left = w['end'] - current_page + 1
    
    proc = GLOBAL_PROCS.get(worker_id)
    status = "Stopped"
    if proc:
        status = "Running" if proc.poll() is None else f"Exit ({proc.returncode})"
        
    return {
        "id": worker_id,
        "status": status,
        "page": f"{current_page} / {w['end']}",
        "left": pages_left,
        "progress": round(progress, 1),
        "firms": max(0, firm_count),
        "cpas": max(0, cpa_count),
        "color": w['color']
    }

HTML_TEMPLATE = """
<!DOCTYPE html>
<html>
<head>
    <title>CPA Scraper Analytics</title>
    <link href="https://fonts.googleapis.com/css2?family=Outfit:wght@300;400;600&display=swap" rel="stylesheet">
    <style>
        :root {
            --bg: #0f172a;
            --card-bg: #1e293b;
            --primary: #38bdf8;
            --text: #f8fafc;
            --text-dim: #94a3b8;
        }
        body { 
            font-family: 'Outfit', sans-serif; 
            background: var(--bg); 
            color: var(--text); 
            margin: 0; 
            padding: 40px;
        }
        .header {
            display: flex;
            justify-content: space-between;
            align-items: center;
            margin-bottom: 40px;
        }
        h1 { margin: 0; font-size: 2.5rem; background: linear-gradient(to right, #38bdf8, #818cf8); -webkit-background-clip: text; -webkit-text-fill-color: transparent; }
        
        .kill-btn {
            background: #ef4444; color: white; border: none; padding: 12px 24px;
            border-radius: 8px; font-weight: 600; cursor: pointer; transition: 0.3s;
        }
        .kill-btn:hover { background: #dc2626; transform: scale(1.05); }

        .grid {
            display: grid;
            grid-template-columns: repeat(auto-fit, minmax(300px, 1fr));
            gap: 24px;
        }
        .card {
            background: var(--card-bg);
            border-radius: 16px;
            padding: 24px;
            border: 1px solid #334155;
            transition: 0.3s;
            position: relative;
            overflow: hidden;
        }
        .card:hover { transform: translateY(-5px); border-color: var(--primary); }
        
        .status-badge {
            display: inline-block;
            padding: 4px 12px;
            border-radius: 20px;
            font-size: 0.8rem;
            font-weight: 600;
            margin-bottom: 16px;
        }
        .status-running { background: #10b98120; color: #10b981; }
        .status-stopped { background: #ef444420; color: #ef4444; }

        .stat-grid {
            display: grid;
            grid-template-columns: 1fr 1fr;
            gap: 16px;
            margin-top: 16px;
        }
        .stat-item {
            display: flex;
            flex-direction: column;
        }
        .stat-label { color: var(--text-dim); font-size: 0.85rem; margin-bottom: 4px; }
        .stat-value { font-size: 1.1rem; font-weight: 600; }

        .progress-container {
            height: 8px;
            background: #334155;
            border-radius: 4px;
            margin-top: 20px;
            overflow: hidden;
        }
        .progress-bar {
            height: 100%;
            transition: width 1s ease-in-out;
        }
    </style>
</head>
<body>
    <div class="header">
        <div>
            <h1>CPA Scraper Fleet</h1>
            <p id="last-update" style="color:var(--text-dim); margin-top: 8px; font-size: 0.9rem;">Initializing...</p>
        </div>
        <form action="/kill" method="post">
            <button class="kill-btn">KILL ALL WORKERS</button>
        </form>
    </div>

    <div class="grid" id="stats-grid">
        <div style="grid-column: 1/-1; text-align: center; padding: 40px; color: var(--text-dim);">
            Loading worker data...
        </div>
    </div>

    <script>
        const grid = document.getElementById('stats-grid');
        const updateText = document.getElementById('last-update');
        
        async function updateDashboard() {
            try {
                const response = await fetch('/status');
                const data = await response.json();
                
                if (data.workers.length === 0) {
                    grid.innerHTML = '<div style="grid-column:1/-1; text-align:center">No workers configured.</div>';
                    return;
                }

                grid.innerHTML = data.workers.map(w => `
                    <div class="card">
                        <div style="display:flex; justify-content:space-between; align-items:center">
                             <span class="status-badge ${w.status === 'Running' ? 'status-running' : 'status-stopped'}">
                                ${w.status}
                            </span>
                            <span style="font-weight:600; color:${w.color}">Worker ${w.id}</span>
                        </div>
                        
                        <div class="stat-grid">
                            <div class="stat-item">
                                <span class="stat-label">Current / End</span>
                                <span class="stat-value">${w.page}</span>
                            </div>
                            <div class="stat-item">
                                <span class="stat-label">Pages Left</span>
                                <span class="stat-value">${w.left}</span>
                            </div>
                            <div class="stat-item">
                                <span class="stat-label">Firms Scraped</span>
                                <span class="stat-value" style="color:#38bdf8">${w.firms}</span>
                            </div>
                            <div class="stat-item">
                                <span class="stat-label">CPAs Mapped</span>
                                <span class="stat-value" style="color:#818cf8">${w.cpas}</span>
                            </div>
                        </div>

                        <div style="margin-top:20px; display:flex; justify-content:space-between; font-size:0.9rem">
                            <span style="color:var(--text-dim)">Progress</span>
                            <span>${w.progress}%</span>
                        </div>
                        <div class="progress-container">
                            <div class="progress-bar" style="width: ${w.progress}%; background: ${w.color}"></div>
                        </div>
                    </div>
                `).join('');
                
                updateText.innerText = 'Last update: ' + new Date().toLocaleTimeString();
            } catch (err) {
                updateText.innerText = 'Connection Lost - Retrying...';
                updateText.style.color = '#ef4444';
            }
        }

        setInterval(updateDashboard, 3000);
        updateDashboard();
    </script>
</body>
</html>
"""

@app.route("/")
def index():
    return render_template_string(HTML_TEMPLATE)

@app.route("/status")
def status():
    stats = [get_worker_stats(w) for w in GLOBAL_WORKERS]
    return json.dumps({"workers": stats})

@app.route("/kill", methods=["POST"])
def kill():
    for p in GLOBAL_PROCS.values():
        if p.poll() is None: p.terminate()
    return "All processes termination signal sent. Return to dashboard."

def run_dashboard(workers, procs, port=5005):
    global GLOBAL_WORKERS, GLOBAL_PROCS
    GLOBAL_WORKERS = workers
    GLOBAL_PROCS = procs
    app.run(port=port, debug=False, use_reloader=False)
