"""
CivicFix AI - EXP11-P4-C3 Dashboard Builder (Lifecycle & Rejection Separation Corrected)
Generates visualizations/EXP11_P4_IMAGE_REVIEW_DASHBOARD.html with:
1. ACCEPT behavior:
   - Automatically selects IN_PROCESS by default
   - Displays Workflow Status section
   - Never automatically marks as COMPLETED
   - Reopening allows updating IN_PROCESS to COMPLETED when work is finished
2. REJECT behavior:
   - Hides Workflow Status section completely
   - Does not require a workflow status (saves empty workflow_status)
   - Displays only OWNER: REJECT badge (no workflow badge)
   - Excluded from workflow status metric counters
3. NEEDS REVIEW behavior:
   - Automatically selects IN_PROCESS by default
   - Displays Workflow Status section with options: IN_PROCESS, COMPLETED, IMMEDIATE_ACTION
4. Easy reopening and state restoration for all candidates
5. Metric counters and filters excluding rejected/duplicate candidates from workflow metrics
"""

import sys
import os
import csv
import json
from pathlib import Path

repo_root = Path("C:/CivicFix_AI")
exp11_root = repo_root / "EXP11_RealWorld_Domain_Adaptation"
meta_dir = exp11_root / "acquisition" / "metadata"
vis_dir = exp11_root / "visualizations"
c2_registry_path = meta_dir / "EXP11_P4_C2_HUMAN_REVIEW_REGISTRY.csv"
dashboard_path = vis_dir / "EXP11_P4_IMAGE_REVIEW_DASHBOARD.html"

def load_c2_data():
    with open(c2_registry_path, "r", encoding="utf-8") as f:
        rows = list(csv.DictReader(f))
    return rows

def build_dashboard():
    rows = load_c2_data()
    json_data = json.dumps(rows)
    
    html = f"""<!DOCTYPE html>
<html lang="en">
<head>
<meta charset="UTF-8">
<meta name="viewport" content="width=device-width, initial-scale=1.0">
<title>CivicFix AI -- EXP11-P4 Owner Image Review Dashboard</title>
<style>
  body {{
    font-family: -apple-system, BlinkMacSystemFont, "Segoe UI", Roboto, Helvetica, Arial, sans-serif;
    margin: 0;
    padding: 24px;
    background: #0f172a;
    color: #f8fafc;
  }}
  h1, h2, h3 {{ color: #38bdf8; margin-top: 0; }}
  
  .header-bar {{
    display: flex;
    justify-content: space-between;
    align-items: center;
    flex-wrap: wrap;
    gap: 15px;
    margin-bottom: 20px;
    padding-bottom: 15px;
    border-bottom: 1px solid #334155;
  }}
  .header-actions {{ display: flex; gap: 10px; align-items: center; flex-wrap: wrap; }}
  .btn-header {{
    background: #1e293b;
    border: 1px solid #475569;
    color: #f8fafc;
    padding: 8px 14px;
    border-radius: 6px;
    font-size: 13px;
    font-weight: 600;
    cursor: pointer;
    display: flex;
    align-items: center;
    gap: 6px;
    transition: all 0.15s ease;
  }}
  .btn-header:hover {{ background: #334155; border-color: #64748b; }}
  .btn-header-primary {{
    background: #0284c7;
    border-color: #0369a1;
    color: #ffffff;
  }}
  .btn-header-primary:hover {{ background: #0369a1; }}
  
  .status-badge-server {{
    font-size: 12px;
    padding: 6px 12px;
    border-radius: 20px;
    font-weight: 600;
    display: inline-flex;
    align-items: center;
    gap: 8px;
    background: #1e293b;
    border: 1px solid #334155;
    cursor: pointer;
  }}
  .status-dot {{ width: 9px; height: 9px; border-radius: 50%; background: #94a3b8; display: inline-block; }}
  .status-online {{ background: #10b981; box-shadow: 0 0 8px #10b981; }}
  .status-offline {{ background: #ef4444; box-shadow: 0 0 8px #ef4444; }}
  .status-checking {{ background: #f59e0b; }}

  /* Metric Cards */
  .metrics-grid {{
    display: grid;
    grid-template-columns: repeat(auto-fit, minmax(130px, 1fr));
    gap: 12px;
    margin-bottom: 25px;
  }}
  .card {{
    background: #1e293b;
    border-radius: 8px;
    padding: 12px 14px;
    border: 1px solid #334155;
  }}
  .card h3 {{
    font-size: 11px;
    text-transform: uppercase;
    color: #94a3b8;
    margin-bottom: 6px;
    letter-spacing: 0.5px;
  }}
  .card .val {{ font-size: 22px; font-weight: bold; color: #38bdf8; }}

  /* Filters */
  .filters {{
    display: flex;
    gap: 10px;
    margin-bottom: 20px;
    flex-wrap: wrap;
    background: #1e293b;
    padding: 14px;
    border-radius: 8px;
    border: 1px solid #334155;
    align-items: center;
  }}
  select, input {{
    background: #0f172a;
    border: 1px solid #475569;
    color: #f8fafc;
    padding: 8px 12px;
    border-radius: 6px;
    font-size: 13px;
  }}
  select:focus, input:focus {{ outline: none; border-color: #38bdf8; }}

  /* Table */
  .table-container {{
    overflow-x: auto;
    background: #1e293b;
    border-radius: 8px;
    border: 1px solid #334155;
  }}
  table {{
    width: 100%;
    border-collapse: collapse;
    font-size: 13px;
    min-width: 1100px;
  }}
  th, td {{
    padding: 10px 12px;
    text-align: left;
    border-bottom: 1px solid #334155;
    vertical-align: middle;
  }}
  th {{
    background: #0f172a;
    color: #94a3b8;
    font-weight: 600;
    text-transform: uppercase;
    font-size: 11px;
    letter-spacing: 0.5px;
  }}
  tr:hover {{ background: #273549; }}
  
  .thumb-img {{
    width: 60px;
    height: 45px;
    object-fit: cover;
    border-radius: 4px;
    border: 1px solid #475569;
    cursor: pointer;
    transition: transform 0.1s ease;
  }}
  .thumb-img:hover {{ transform: scale(1.05); border-color: #38bdf8; }}

  /* Badges */
  .badge {{
    padding: 3px 8px;
    border-radius: 4px;
    font-size: 11px;
    font-weight: 600;
    display: inline-block;
  }}
  .badge-accept {{ background: #065f46; color: #34d399; border: 1px solid #059669; }}
  .badge-reject {{ background: #881337; color: #fda4af; border: 1px solid #e11d48; }}
  .badge-review {{ background: #854d0e; color: #fde047; border: 1px solid #ca8a04; }}
  .badge-dup {{ background: #4c1d95; color: #c084fc; border: 1px solid #7c3aed; }}
  .badge-burst {{ background: #1e3a8a; color: #60a5fa; border: 1px solid #2563eb; }}
  .badge-unreviewed {{ background: #334155; color: #94a3b8; border: 1px dashed #64748b; }}
  .cluster-tag {{ font-family: monospace; background: #334155; padding: 2px 6px; border-radius: 4px; font-size: 11px; }}

  /* Workflow Status Badges */
  .badge-wf {{
    font-size: 10px;
    font-weight: 700;
    padding: 2px 6px;
    border-radius: 4px;
    letter-spacing: 0.3px;
    display: inline-block;
    margin-top: 4px;
    text-transform: uppercase;
  }}
  .badge-wf-inprocess {{
    background: #1e3a8a;
    color: #93c5fd;
    border: 1px solid #3b82f6;
  }}
  .badge-wf-completed {{
    background: #064e3b;
    color: #6ee7b7;
    border: 1px solid #10b981;
  }}
  .badge-wf-immediate {{
    background: #881337;
    color: #fecdd3;
    border: 1px solid #e11d48;
  }}
  .badge-wf-unset {{
    background: #1e293b;
    color: #64748b;
    border: 1px dashed #475569;
  }}

  /* Decision Action Buttons */
  .action-btn-group {{
    display: flex;
    gap: 4px;
    flex-wrap: nowrap;
  }}
  .btn-action {{
    padding: 5px 8px;
    border-radius: 4px;
    font-size: 10px;
    font-weight: 700;
    cursor: pointer;
    border: 1px solid transparent;
    transition: all 0.15s ease;
    text-transform: uppercase;
    white-space: nowrap;
  }}
  .btn-act-accept {{ background: #065f46; color: #34d399; border-color: #059669; }}
  .btn-act-accept:hover {{ background: #059669; color: #ffffff; box-shadow: 0 0 6px rgba(52,211,153,0.5); }}
  
  .btn-act-reject {{ background: #881337; color: #fda4af; border-color: #e11d48; }}
  .btn-act-reject:hover {{ background: #e11d48; color: #ffffff; box-shadow: 0 0 6px rgba(253,164,175,0.5); }}
  
  .btn-act-review {{ background: #854d0e; color: #fde047; border-color: #ca8a04; }}
  .btn-act-review:hover {{ background: #ca8a04; color: #ffffff; box-shadow: 0 0 6px rgba(253,224,71,0.5); }}
  
  .btn-act-dup {{ background: #4c1d95; color: #c084fc; border-color: #7c3aed; }}
  .btn-act-dup:hover {{ background: #7c3aed; color: #ffffff; box-shadow: 0 0 6px rgba(192,132,252,0.5); }}
  
  .btn-act-notdup {{ background: #1e3a8a; color: #60a5fa; border-color: #2563eb; }}
  .btn-act-notdup:hover {{ background: #2563eb; color: #ffffff; box-shadow: 0 0 6px rgba(96,165,250,0.5); }}

  .btn-inspect {{
    background: #0284c7;
    color: white;
    border: none;
    padding: 6px 12px;
    border-radius: 4px;
    cursor: pointer;
    font-size: 12px;
    font-weight: 600;
  }}
  .btn-inspect:hover {{ background: #0369a1; }}

  /* Modal Windows */
  .modal {{
    display: none;
    position: fixed;
    z-index: 1000;
    left: 0;
    top: 0;
    width: 100%;
    height: 100%;
    background: rgba(0,0,0,0.85);
    backdrop-filter: blur(4px);
  }}
  .modal-content {{
    position: relative;
    background: #1e293b;
    margin: 3% auto;
    padding: 24px;
    width: 88%;
    max-width: 1100px;
    border-radius: 8px;
    border: 1px solid #334155;
    max-height: 90vh;
    overflow-y: auto;
  }}
  .modal-body-layout {{
    display: flex;
    gap: 24px;
    flex-wrap: wrap;
  }}
  .modal-img-container {{
    flex: 3;
    min-width: 380px;
    background: #0f172a;
    border: 1px solid #334155;
    border-radius: 6px;
    padding: 12px;
    display: flex;
    flex-direction: column;
    align-items: center;
    justify-content: center;
    overflow: hidden;
    position: relative;
  }}
  .modal-img-container img {{
    max-width: 100%;
    max-height: 60vh;
    object-fit: contain;
    border-radius: 4px;
    transition: transform 0.2s cubic-bezier(0.2, 0.8, 0.2, 1);
  }}
  .zoom-controls {{
    margin-top: 12px;
    display: flex;
    gap: 8px;
  }}
  .zoom-btn {{
    background: #334155;
    color: white;
    border: 1px solid #475569;
    padding: 6px 12px;
    border-radius: 4px;
    cursor: pointer;
    font-size: 12px;
  }}
  .zoom-btn:hover {{ background: #475569; }}
  
  .modal-info {{
    flex: 2;
    min-width: 320px;
    display: flex;
    flex-direction: column;
    gap: 10px;
    font-size: 13px;
  }}
  .modal-info-card {{
    background: #0f172a;
    border: 1px solid #334155;
    padding: 12px;
    border-radius: 6px;
  }}
  .modal-close {{
    position: absolute;
    right: 18px;
    top: 14px;
    font-size: 26px;
    color: #94a3b8;
    cursor: pointer;
    line-height: 1;
  }}
  .modal-close:hover {{ color: white; }}

  /* Modal Decision Dock */
  .modal-decision-dock {{
    margin-top: 18px;
    padding: 16px;
    background: #0f172a;
    border-radius: 8px;
    border: 1px solid #38bdf8;
  }}
  .modal-dock-title {{
    font-size: 13px;
    text-transform: uppercase;
    color: #38bdf8;
    font-weight: 700;
    margin-bottom: 10px;
    display: flex;
    justify-content: space-between;
    align-items: center;
  }}
  .modal-dock-buttons {{
    display: flex;
    gap: 8px;
    flex-wrap: wrap;
    margin-bottom: 12px;
  }}
  .btn-dock-action {{
    flex: 1;
    min-width: 140px;
    padding: 10px 14px;
    border-radius: 6px;
    font-size: 12px;
    font-weight: 700;
    cursor: pointer;
    text-align: center;
    border: 1px solid transparent;
    transition: all 0.15s ease;
  }}
  
  .notes-textarea {{
    width: 100%;
    height: 60px;
    background: #1e293b;
    border: 1px solid #475569;
    color: #f8fafc;
    border-radius: 6px;
    padding: 8px;
    font-size: 12px;
    box-sizing: border-box;
    font-family: inherit;
    resize: vertical;
  }}
  .notes-textarea:focus {{ outline: none; border-color: #38bdf8; }}

  /* Confirmation Dialog */
  .confirm-box {{
    position: relative;
    background: #1e293b;
    margin: 8% auto;
    padding: 24px;
    width: 90%;
    max-width: 560px;
    border-radius: 8px;
    border: 1px solid #38bdf8;
    box-shadow: 0 25px 50px -12px rgba(0, 0, 0, 0.7);
  }}
  .btn-cancel {{
    background: #334155;
    border: 1px solid #475569;
    color: #cbd5e1;
    padding: 8px 16px;
    border-radius: 6px;
    font-size: 13px;
    font-weight: 600;
    cursor: pointer;
  }}
  .btn-cancel:hover {{ background: #475569; color: white; }}
  .btn-commit {{
    background: #0284c7;
    border: 1px solid #0369a1;
    color: white;
    padding: 8px 20px;
    border-radius: 6px;
    font-size: 13px;
    font-weight: 700;
    cursor: pointer;
    transition: all 0.15s ease;
  }}
  .btn-commit:hover {{ background: #0369a1; }}
  .btn-commit:disabled {{ background: #475569; border-color: #64748b; cursor: not-allowed; }}

  /* Workflow Status Section in Confirmation Dialog */
  .workflow-status-container {{
    background: #0f172a;
    border: 1px solid #334155;
    border-radius: 8px;
    padding: 14px 16px;
    margin: 14px 0;
    transition: border-color 0.2s ease, box-shadow 0.2s ease;
  }}
  .workflow-status-container.has-error {{
    border-color: #ef4444 !important;
    box-shadow: 0 0 10px rgba(239, 68, 68, 0.35);
  }}
  .wf-header {{
    display: flex;
    justify-content: space-between;
    align-items: center;
    margin-bottom: 10px;
  }}
  .wf-title {{
    font-size: 12px;
    font-weight: 700;
    text-transform: uppercase;
    letter-spacing: 0.6px;
    color: #38bdf8;
  }}
  .wf-required {{
    font-size: 11px;
    font-weight: 600;
    color: #38bdf8;
    background: rgba(56, 189, 248, 0.15);
    padding: 2px 6px;
    border-radius: 4px;
    border: 1px solid rgba(56, 189, 248, 0.3);
  }}
  .wf-button-group {{
    display: grid;
    grid-template-columns: repeat(3, 1fr);
    gap: 8px;
    margin-bottom: 8px;
  }}
  .btn-wf {{
    background: #1e293b;
    border: 1px solid #475569;
    color: #94a3b8;
    padding: 10px 6px;
    border-radius: 6px;
    font-size: 11px;
    font-weight: 700;
    cursor: pointer;
    display: flex;
    align-items: center;
    justify-content: center;
    gap: 6px;
    letter-spacing: 0.3px;
    transition: all 0.15s ease;
    white-space: nowrap;
    user-select: none;
  }}
  .btn-wf:hover {{
    background: #273549;
    border-color: #64748b;
    color: #f8fafc;
  }}
  .wf-radio-dot {{
    width: 8px;
    height: 8px;
    border-radius: 50%;
    border: 1.5px solid #64748b;
    display: inline-block;
    transition: all 0.15s ease;
  }}
  
  /* Selected Workflow Status Button Styles */
  .btn-wf-inprocess.selected {{
    background: #1e3a8a !important;
    border: 2px solid #38bdf8 !important;
    color: #ffffff !important;
    box-shadow: 0 0 12px rgba(56, 189, 248, 0.45);
  }}
  .btn-wf-inprocess.selected .wf-radio-dot {{
    border-color: #ffffff;
    background: #38bdf8;
    box-shadow: 0 0 6px #38bdf8;
  }}

  .btn-wf-completed.selected {{
    background: #064e3b !important;
    border: 2px solid #34d399 !important;
    color: #ffffff !important;
    box-shadow: 0 0 12px rgba(52, 211, 153, 0.45);
  }}
  .btn-wf-completed.selected .wf-radio-dot {{
    border-color: #ffffff;
    background: #34d399;
    box-shadow: 0 0 6px #34d399;
  }}

  .btn-wf-immediate.selected {{
    background: #881337 !important;
    border: 2px solid #f43f5e !important;
    color: #ffffff !important;
    box-shadow: 0 0 12px rgba(244, 63, 94, 0.45);
  }}
  .btn-wf-immediate.selected .wf-radio-dot {{
    border-color: #ffffff;
    background: #f43f5e;
    box-shadow: 0 0 6px #f43f5e;
  }}

  .wf-description {{
    font-size: 11px;
    color: #94a3b8;
    min-height: 18px;
    line-height: 1.4;
    padding-left: 2px;
  }}
  .wf-error {{
    margin-top: 6px;
    padding: 6px 10px;
    background: rgba(239, 68, 68, 0.15);
    border: 1px solid #ef4444;
    border-radius: 4px;
    color: #fca5a5;
    font-size: 12px;
    font-weight: 600;
  }}

  /* Feedback Alerts */
  .save-feedback {{
    margin: 12px 0;
    padding: 10px 14px;
    border-radius: 6px;
    font-size: 13px;
    line-height: 1.4;
    display: none;
  }}
  .save-success {{
    background: #064e3b;
    border: 1px solid #059669;
    color: #34d399;
  }}
  .save-error {{
    background: #4c0519;
    border: 1px solid #e11d48;
    color: #fda4af;
  }}

  /* Toast Notification */
  .toast-container {{
    position: fixed;
    bottom: 24px;
    right: 24px;
    z-index: 2000;
    display: flex;
    flex-direction: column;
    gap: 8px;
  }}
  .toast-item {{
    background: #1e293b;
    color: #f8fafc;
    border: 1px solid #38bdf8;
    padding: 12px 18px;
    border-radius: 6px;
    box-shadow: 0 10px 25px rgba(0,0,0,0.5);
    font-size: 13px;
    font-weight: 600;
    display: flex;
    align-items: center;
    gap: 8px;
    animation: slideIn 0.2s ease-out;
  }}
  @keyframes slideIn {{
    from {{ transform: translateX(100%); opacity: 0; }}
    to {{ transform: translateX(0); opacity: 1; }}
  }}
</style>
</head>
<body>

  <!-- Toast Container -->
  <div id="toastContainer" class="toast-container"></div>

  <!-- Header -->
  <div class="header-bar">
    <div>
      <h1 style="margin: 0; font-size: 24px;">CivicFix AI -- EXP11-P4 Owner Image Review Dashboard</h1>
      <p style="margin: 4px 0 0 0; color: #94a3b8; font-size: 13px;">
        Owner Decision Lifecycle & Workflow Status Controller (600 Candidates)
      </p>
    </div>
    <div class="header-actions">
      <div class="status-badge-server" id="serverStatusBadge" onclick="checkBackendServer()">
        <span class="status-dot status-checking" id="serverStatusDot"></span>
        <span id="serverStatusText">Detecting Server...</span>
      </div>
      <button class="btn-header btn-header-primary" onclick="jumpToNextUnreviewed()">
        ⏭️ Next Unreviewed Image
      </button>
      <button class="btn-header" onclick="exportRegistryCSV()">
        💾 Export C3 CSV
      </button>
      <input type="file" id="importFileInput" accept=".csv" style="display:none;" onchange="importRegistryCSV(event)">
      <button class="btn-header" onclick="document.getElementById('importFileInput').click()">
        📂 Import C3 CSV
      </button>
    </div>
  </div>

  <!-- Progress Counters -->
  <div class="metrics-grid">
    <div class="card">
      <h3>Total Images</h3>
      <div class="val" id="cntTotal">600</div>
    </div>
    <div class="card">
      <h3>Reviewed by Owner</h3>
      <div class="val" id="cntReviewed" style="color: #38bdf8;">0</div>
    </div>
    <div class="card">
      <h3>Not Yet Reviewed</h3>
      <div class="val" id="cntUnreviewed" style="color: #94a3b8;">600</div>
    </div>
    <div class="card">
      <h3>Owner Accepted</h3>
      <div class="val" id="cntAccept" style="color: #34d399;">0</div>
    </div>
    <div class="card">
      <h3>Owner Rejected</h3>
      <div class="val" id="cntReject" style="color: #fda4af;">0</div>
    </div>
    <div class="card">
      <h3>Needs Review</h3>
      <div class="val" id="cntNeedsReview" style="color: #fde047;">0</div>
    </div>
    <div class="card">
      <h3>Duplicate Confirmed</h3>
      <div class="val" id="cntDupConfirmed" style="color: #c084fc;">0</div>
    </div>
    <div class="card">
      <h3>Not A Duplicate</h3>
      <div class="val" id="cntNotDup" style="color: #60a5fa;">0</div>
    </div>
    <div class="card" style="border-color: #3b82f6;">
      <h3>Workflow: In Process</h3>
      <div class="val" id="cntWfInProcess" style="color: #38bdf8;">0</div>
    </div>
    <div class="card" style="border-color: #10b981;">
      <h3>Workflow: Completed</h3>
      <div class="val" id="cntWfCompleted" style="color: #34d399;">0</div>
    </div>
    <div class="card" style="border-color: #e11d48;">
      <h3>Workflow: Immediate Action</h3>
      <div class="val" id="cntWfImmediateAction" style="color: #fb7185;">0</div>
    </div>
  </div>

  <!-- Filters -->
  <div class="filters">
    <input type="text" id="searchBox" placeholder="Search ID or Filename..." onkeyup="filterTable()">
    
    <select id="classFilter" onchange="filterTable()">
      <option value="">All Classes (600)</option>
      <option value="pothole">Potholes Only (300)</option>
      <option value="clean_road">Clean Roads Only (300)</option>
    </select>

    <select id="ownerDecisionFilter" onchange="filterTable()">
      <option value="">All Owner Statuses</option>
      <option value="NOT_YET_REVIEWED">Not Yet Reviewed</option>
      <option value="ACCEPT">Owner Accepted</option>
      <option value="REJECT">Owner Rejected</option>
      <option value="NEEDS REVIEW">Needs Review</option>
      <option value="CONFIRM DUPLICATE">Duplicate Confirmed</option>
      <option value="NOT A DUPLICATE">Not A Duplicate</option>
    </select>

    <select id="workflowFilter" onchange="filterTable()">
      <option value="">All Workflow Statuses</option>
      <option value="IN_PROCESS">Workflow: In Process</option>
      <option value="COMPLETED">Workflow: Completed</option>
      <option value="IMMEDIATE_ACTION">Workflow: Immediate Action</option>
      <option value="NO_STATUS">No Workflow Status</option>
    </select>

    <select id="p4c2Filter" onchange="filterTable()">
      <option value="">All P4-C2 Baselines</option>
      <option value="HUMAN_ACCEPT">P4-C2 Accept</option>
      <option value="HUMAN_REVIEW_REQUIRED">P4-C2 Review Required</option>
      <option value="HUMAN_REJECT">P4-C2 Reject</option>
      <option value="EXACT_DUPLICATE_EXCLUDED">P4-C2 Exact Dup Excluded</option>
      <option value="BURST_DUPLICATE_PENDING_CONFIRMATION">P4-C2 Burst Pending</option>
    </select>

    <select id="clusterFilter" onchange="filterTable()">
      <option value="">All Duplicate Clusters</option>
      <option value="HAS_CLUSTER">In Duplicate Cluster</option>
      <option value="NONE">No Cluster</option>
    </select>
  </div>

  <!-- Table -->
  <div class="table-container">
    <table id="dataTable">
      <thead>
        <tr>
          <th>Preview</th>
          <th>Candidate ID</th>
          <th>Filename</th>
          <th>Class</th>
          <th>P4-C2 Baseline</th>
          <th>Owner Decision & Workflow</th>
          <th style="min-width: 380px;">Owner Review Action</th>
          <th>Cluster</th>
          <th>Actions</th>
        </tr>
      </thead>
      <tbody id="tableBody"></tbody>
    </table>
  </div>

  <!-- Inspect Modal Viewer -->
  <div id="imageModal" class="modal">
    <div class="modal-content">
      <span class="modal-close" onclick="closeModal()">&times;</span>
      
      <div class="modal-body-layout">
        <!-- Left: Image Viewer & Zoom -->
        <div class="modal-img-container">
          <img id="modalImg" src="" alt="Full resolution preview">
          <div class="zoom-controls">
            <button class="zoom-btn" onclick="zoomIn()">Zoom In (+)</button>
            <button class="zoom-btn" onclick="zoomOut()">Zoom Out (-)</button>
            <button class="zoom-btn" onclick="resetZoom()">Reset (100%)</button>
            <button class="zoom-btn" onclick="prevModalImage()">← Previous</button>
            <button class="zoom-btn" onclick="nextModalImage()">Next →</button>
          </div>
        </div>

        <!-- Right: Metadata & Decision Controls -->
        <div class="modal-info">
          <div class="modal-info-card" id="modalMetadata"></div>
          
          <!-- Persistent Owner Action Dock -->
          <div class="modal-decision-dock">
            <div class="modal-dock-title">
              <span>Owner Review Action</span>
              <div id="modalCurrentOwnerBadgeContainer">
                <span class="badge badge-unreviewed">NOT YET REVIEWED</span>
              </div>
            </div>
            
            <div class="modal-dock-buttons">
              <button class="btn-dock-action btn-act-accept" onclick="promptDecision(currentModalId, 'ACCEPT')">
                ✓ ACCEPT
              </button>
              <button class="btn-dock-action btn-act-reject" onclick="promptDecision(currentModalId, 'REJECT')">
                ✗ REJECT
              </button>
              <button class="btn-dock-action btn-act-review" onclick="promptDecision(currentModalId, 'NEEDS REVIEW')">
                ⚠ NEEDS REVIEW
              </button>
              <button class="btn-dock-action btn-act-dup" onclick="promptDecision(currentModalId, 'CONFIRM DUPLICATE')">
                ⧉ CONFIRM DUP
              </button>
              <button class="btn-dock-action btn-act-notdup" onclick="promptDecision(currentModalId, 'NOT A DUPLICATE')">
                ⊘ NOT A DUP
              </button>
            </div>

            <label style="display:block; font-size:11px; color:#94a3b8; font-weight:600; margin-bottom:4px;">
              Owner Review Notes (Optional):
            </label>
            <textarea id="modalNotesInput" class="notes-textarea" placeholder="Add specific observation or justification (optional)..."></textarea>
          </div>
        </div>
      </div>
    </div>
  </div>

  <!-- Confirmation Dialog Modal -->
  <div id="confirmModal" class="modal" style="z-index: 1100;">
    <div class="confirm-box">
      <h3 style="color: #38bdf8; margin-bottom: 12px;">Confirm Owner Review Decision</h3>
      
      <div id="confirmFeedbackSuccess" class="save-feedback save-success"></div>
      <div id="confirmFeedbackError" class="save-feedback save-error"></div>

      <!-- Candidate Metadata & Selected Action -->
      <div id="confirmDetails"></div>
      
      <!-- Workflow Status Section (Visible for ACCEPT / NEEDS REVIEW / NOT A DUP; Hidden for REJECT / CONFIRM DUP) -->
      <div id="workflowStatusSection" class="workflow-status-container">
        <div class="wf-header">
          <span class="wf-title">Workflow Status</span>
          <span class="wf-required">Default: IN PROCESS</span>
        </div>
        
        <div class="wf-button-group">
          <button type="button" id="btnWf_IN_PROCESS" class="btn-wf btn-wf-inprocess" onclick="selectWorkflowStatus('IN_PROCESS')">
            <span class="wf-radio-dot"></span>
            <span>IN PROCESS</span>
          </button>
          
          <button type="button" id="btnWf_COMPLETED" class="btn-wf btn-wf-completed" onclick="selectWorkflowStatus('COMPLETED')">
            <span class="wf-radio-dot"></span>
            <span>COMPLETED</span>
          </button>
          
          <button type="button" id="btnWf_IMMEDIATE_ACTION" class="btn-wf btn-wf-immediate" onclick="selectWorkflowStatus('IMMEDIATE_ACTION')">
            <span class="wf-radio-dot"></span>
            <span>IMMEDIATE ACTION</span>
          </button>
        </div>
        
        <!-- Explanatory note matching selected button -->
        <div id="wfStatusDesc" class="wf-description">
          IN PROCESS: The review is ongoing; additional investigation is required.
        </div>
        
        <div id="wfStatusError" class="wf-error" style="display: none;"></div>
      </div>

      <!-- Confirmation Question -->
      <p id="confirmPromptText" style="margin: 14px 0 10px 0; color: #94a3b8; font-size: 13px;">
        Are you sure you want to commit this decision to the review registry?
      </p>

      <div style="margin: 12px 0 16px 0;">
        <label style="display:block; font-size:12px; font-weight:600; color:#94a3b8; margin-bottom:6px;">
          Reviewer Notes:
        </label>
        <textarea id="confirmNotesText" class="notes-textarea" placeholder="Enter notes (optional)..."></textarea>
      </div>

      <div style="display: flex; justify-content: flex-end; gap: 10px;">
        <button id="btnCancelConfirm" class="btn-cancel" onclick="closeConfirmModal()">Cancel</button>
        <button id="btnCommitConfirm" class="btn-commit" onclick="executeSaveDecision()">
          Confirm & Save Decision
        </button>
      </div>
    </div>
  </div>

<script>
  // Raw 600 records embedded
  const dataset = {json_data};
  
  // Storage for owner decisions: image_id -> record
  let ownerDecisions = {{}};
  let currentModalId = null;
  let pendingDecisionTarget = null;
  let selectedWorkflowStatus = null;
  let currentZoom = 1.0;
  
  // Dynamic port detection: try 8050 first, fallback to 8051, 8081, 8000, 8080
  let API_BASE = window.location.protocol === 'file:' ? 'http://127.0.0.1:8050' : '';
  const PROBE_PORTS = [8050, 8051, 8081, 8000, 8080];
  let isBackendConnected = false;

  // Initialize
  async function initDashboard() {{
    loadFromLocalStorage();
    updateProgressCounters();
    renderTable(dataset);
    await checkBackendServer();
  }}

  function showToast(msg, isError = false) {{
    const container = document.getElementById("toastContainer");
    const toast = document.createElement("div");
    toast.className = "toast-item";
    if (isError) {{
      toast.style.borderColor = "#e11d48";
      toast.style.color = "#fda4af";
    }}
    toast.innerText = msg;
    container.appendChild(toast);
    setTimeout(() => {{
      toast.style.opacity = '0';
      toast.style.transition = 'opacity 0.3s ease';
      setTimeout(() => container.removeChild(toast), 300);
    }}, 4000);
  }}

  // Server Health & Connection Detection
  async function checkBackendServer() {{
    const dot = document.getElementById("serverStatusDot");
    const text = document.getElementById("serverStatusText");
    dot.className = "status-dot status-checking";
    text.innerText = "Checking Server...";

    // 1. If served directly via HTTP from python server:
    if (window.location.protocol !== 'file:') {{
      try {{
        const resp = await fetch('/api/health');
        if (resp.ok) {{
          API_BASE = '';
          isBackendConnected = true;
          dot.className = "status-dot status-online";
          text.innerText = "Backend Connected (Port " + (window.location.port || '80') + ")";
          await syncDecisionsFromServer(API_BASE);
          return true;
        }}
      }} catch (e) {{}}
    }}

    // 2. If opened via file:// or another origin, probe known ports
    for (const port of PROBE_PORTS) {{
      const candidateUrl = `http://127.0.0.1:${{port}}`;
      try {{
        const resp = await fetch(`${{candidateUrl}}/api/health`, {{ method: 'GET', mode: 'cors' }});
        if (resp.ok) {{
          API_BASE = candidateUrl;
          isBackendConnected = true;
          dot.className = "status-dot status-online";
          text.innerText = `Backend Connected (${{candidateUrl}})`;
          await syncDecisionsFromServer(candidateUrl);
          return true;
        }}
      }} catch (e) {{
        // Probe next port
      }}
    }}

    isBackendConnected = false;
    dot.className = "status-dot status-offline";
    text.innerText = "Server Offline (Run python tools/exp11_p4_dashboard_server.py)";
    return false;
  }}

  async function syncDecisionsFromServer(base) {{
    try {{
      const resp = await fetch(base + '/api/owner_decisions', {{ method: 'GET', mode: 'cors' }});
      if (resp.ok) {{
        const data = await resp.json();
        if (data.decisions && Array.isArray(data.decisions)) {{
          data.decisions.forEach(d => {{
            // Clean up: REJECT and CONFIRM DUPLICATE never have workflow_status
            if (d.owner_decision === 'REJECT' || d.owner_decision === 'CONFIRM DUPLICATE' || d.owner_decision === 'CONFIRM_DUPLICATE') {{
              d.workflow_status = '';
            }} else if (d.workflow_status === 'LIMITED_ACTION') {{
              d.workflow_status = 'IMMEDIATE_ACTION';
            }} else if (!d.workflow_status && (d.owner_decision === 'ACCEPT' || d.owner_decision === 'NEEDS REVIEW' || d.owner_decision === 'NEEDS_REVIEW')) {{
              d.workflow_status = 'IN_PROCESS';
            }}
            ownerDecisions[d.image_id] = d;
          }});
          saveToLocalStorage();
          updateProgressCounters();
          renderTable(dataset);
        }}
      }}
    }} catch (e) {{
      console.warn("Could not sync decisions from server", e);
    }}
  }}

  function loadFromLocalStorage() {{
    try {{
      const raw = localStorage.getItem('EXP11_P4_C3_OWNER_DECISIONS');
      if (raw) {{
        const parsed = JSON.parse(raw);
        Object.keys(parsed).forEach(k => {{
          const d = parsed[k];
          if (d.owner_decision === 'REJECT' || d.owner_decision === 'CONFIRM DUPLICATE' || d.owner_decision === 'CONFIRM_DUPLICATE') {{
            d.workflow_status = '';
          }} else if (d.workflow_status === 'LIMITED_ACTION') {{
            d.workflow_status = 'IMMEDIATE_ACTION';
          }} else if (!d.workflow_status && (d.owner_decision === 'ACCEPT' || d.owner_decision === 'NEEDS REVIEW' || d.owner_decision === 'NEEDS_REVIEW')) {{
            d.workflow_status = 'IN_PROCESS';
          }}
        }});
        ownerDecisions = parsed;
      }}
    }} catch (e) {{
      console.warn("Could not read localStorage", e);
    }}
  }}

  function saveToLocalStorage() {{
    try {{
      localStorage.setItem('EXP11_P4_C3_OWNER_DECISIONS', JSON.stringify(ownerDecisions));
    }} catch (e) {{
      console.warn("Could not write localStorage", e);
    }}
  }}

  function updateProgressCounters() {{
    const total = 600;
    const reviewedKeys = Object.keys(ownerDecisions);
    const reviewedCount = reviewedKeys.length;
    const unreviewedCount = total - reviewedCount;
    
    let acceptCnt = 0;
    let rejectCnt = 0;
    let reviewCnt = 0;
    let dupConfirmedCnt = 0;
    let notDupCnt = 0;
    
    let wfInProcessCnt = 0;
    let wfCompletedCnt = 0;
    let wfImmediateCnt = 0;
    
    reviewedKeys.forEach(k => {{
      const d = ownerDecisions[k].owner_decision;
      if (d === 'ACCEPT') acceptCnt++;
      else if (d === 'REJECT') rejectCnt++;
      else if (d === 'NEEDS REVIEW' || d === 'NEEDS_REVIEW') reviewCnt++;
      else if (d === 'CONFIRM DUPLICATE' || d === 'CONFIRM_DUPLICATE') dupConfirmedCnt++;
      else if (d === 'NOT A DUPLICATE' || d === 'NOT_A_DUPLICATE') notDupCnt++;

      // Strict Rule: Exclude REJECT and CONFIRM DUPLICATE from workflow metrics!
      const isExcluded = (d === 'REJECT' || d === 'CONFIRM DUPLICATE' || d === 'CONFIRM_DUPLICATE');
      if (!isExcluded) {{
        const wf = ownerDecisions[k].workflow_status;
        if (wf === 'IN_PROCESS') wfInProcessCnt++;
        else if (wf === 'COMPLETED') wfCompletedCnt++;
        else if (wf === 'IMMEDIATE_ACTION' || wf === 'LIMITED_ACTION') wfImmediateCnt++;
      }}
    }});

    document.getElementById("cntTotal").innerText = total;
    document.getElementById("cntReviewed").innerText = reviewedCount;
    document.getElementById("cntUnreviewed").innerText = unreviewedCount;
    document.getElementById("cntAccept").innerText = acceptCnt;
    document.getElementById("cntReject").innerText = rejectCnt;
    document.getElementById("cntNeedsReview").innerText = reviewCnt;
    document.getElementById("cntDupConfirmed").innerText = dupConfirmedCnt;
    document.getElementById("cntNotDup").innerText = notDupCnt;
    
    document.getElementById("cntWfInProcess").innerText = wfInProcessCnt;
    document.getElementById("cntWfCompleted").innerText = wfCompletedCnt;
    document.getElementById("cntWfImmediateAction").innerText = wfImmediateCnt;
  }}

  function getDecisionBadge(decision) {{
    if (!decision) return '<span class="badge badge-unreviewed">NOT YET REVIEWED</span>';
    if (decision === 'ACCEPT') return '<span class="badge badge-accept">OWNER: ACCEPT</span>';
    if (decision === 'REJECT') return '<span class="badge badge-reject">OWNER: REJECT</span>';
    if (decision === 'NEEDS REVIEW' || decision === 'NEEDS_REVIEW') return '<span class="badge badge-review">OWNER: NEEDS REVIEW</span>';
    if (decision === 'CONFIRM DUPLICATE' || decision === 'CONFIRM_DUPLICATE') return '<span class="badge badge-dup">OWNER: CONFIRMED DUP</span>';
    if (decision === 'NOT A DUPLICATE' || decision === 'NOT_A_DUPLICATE') return '<span class="badge badge-burst">OWNER: NOT A DUP</span>';
    return `<span class="badge badge-unreviewed">${{decision}}</span>`;
  }}

  function getWorkflowBadge(wf) {{
    if (wf === 'IN_PROCESS') return '<span class="badge-wf badge-wf-inprocess">IN PROCESS</span>';
    if (wf === 'COMPLETED') return '<span class="badge-wf badge-wf-completed">COMPLETED</span>';
    if (wf === 'IMMEDIATE_ACTION' || wf === 'LIMITED_ACTION') return '<span class="badge-wf badge-wf-immediate">IMMEDIATE ACTION</span>';
    return '';
  }}

  // Workflow Status Button Selector & Descriptions
  function selectWorkflowStatus(status) {{
    selectedWorkflowStatus = status;
    
    // Clear selected state on all 3 buttons
    ['IN_PROCESS', 'COMPLETED', 'IMMEDIATE_ACTION'].forEach(s => {{
      const b = document.getElementById(`btnWf_${{s}}`);
      if (b) b.classList.remove('selected');
    }});
    
    const container = document.getElementById("workflowStatusSection");
    const errBox = document.getElementById("wfStatusError");
    if (container) container.classList.remove('has-error');
    if (errBox) errBox.style.display = 'none';
    
    const desc = document.getElementById("wfStatusDesc");
    
    if (status === 'IN_PROCESS') {{
      const btn = document.getElementById('btnWf_IN_PROCESS');
      if (btn) btn.classList.add('selected');
      if (desc) desc.innerHTML = '<strong>IN PROCESS:</strong> The review is ongoing; additional investigation or work is required.';
    }} else if (status === 'COMPLETED') {{
      const btn = document.getElementById('btnWf_COMPLETED');
      if (btn) btn.classList.add('selected');
      if (desc) desc.innerHTML = '<strong>COMPLETED:</strong> The review and actual remediation work have finished.';
    }} else if (status === 'IMMEDIATE_ACTION' || status === 'LIMITED_ACTION') {{
      selectedWorkflowStatus = 'IMMEDIATE_ACTION';
      const btn = document.getElementById('btnWf_IMMEDIATE_ACTION');
      if (btn) btn.classList.add('selected');
      if (desc) desc.innerHTML = '<strong>IMMEDIATE ACTION:</strong> An urgent issue requires immediate attention. Prioritize investigation and appropriate action to prevent potential harm.';
    }} else {{
      if (desc) desc.innerText = 'Select the workflow progress for this candidate before saving.';
    }}
  }}

  function renderTable(items) {{
    const tbody = document.getElementById("tableBody");
    tbody.innerHTML = "";
    
    items.forEach(r => {{
      const tr = document.createElement("tr");
      const folder = r.original_dataset_class === "pothole" ? "Pothole" : "Plain";
      const relPath = `../acquisition/public_research/staged/Road_Anomaly_Detection/${{folder}}/${{r.original_filename}}`;
      
      const ownerRec = ownerDecisions[r.image_id];
      const ownerDecision = ownerRec ? ownerRec.owner_decision : null;
      const ownerStatusHtml = getDecisionBadge(ownerDecision);

      // Strict Rule: Do NOT display workflow badge for REJECT or CONFIRM DUPLICATE candidates!
      let ownerWfHtml = '';
      const isExcluded = (ownerDecision === 'REJECT' || ownerDecision === 'CONFIRM DUPLICATE' || ownerDecision === 'CONFIRM_DUPLICATE');
      if (ownerRec && !isExcluded && ownerRec.workflow_status) {{
        ownerWfHtml = `<br>${{getWorkflowBadge(ownerRec.workflow_status)}}`;
      }}

      let p4c2Badge = "badge-accept";
      if (r.p4_c2_human_decision === "HUMAN_REVIEW_REQUIRED") p4c2Badge = "badge-review";
      else if (r.p4_c2_human_decision === "HUMAN_REJECT") p4c2Badge = "badge-reject";
      else if (r.p4_c2_human_decision === "EXACT_DUPLICATE_EXCLUDED") p4c2Badge = "badge-dup";
      else if (r.p4_c2_human_decision === "BURST_DUPLICATE_PENDING_CONFIRMATION") p4c2Badge = "badge-burst";

      tr.innerHTML = `
        <td><img class="thumb-img" src="${{relPath}}" alt="${{r.original_filename}}" onclick="openModal('${{r.image_id}}')"></td>
        <td><strong>${{r.image_id}}</strong></td>
        <td>${{r.original_filename}}</td>
        <td>${{r.original_dataset_class}}</td>
        <td><span class="badge ${{p4c2Badge}}">${{r.p4_c2_human_decision}}</span></td>
        <td id="status-cell-${{r.image_id}}" style="cursor:pointer;" onclick="openModal('${{r.image_id}}')" title="Click to view/reopen">
          ${{ownerStatusHtml}}
          ${{ownerWfHtml}}
        </td>
        <td>
          <div class="action-btn-group">
            <button class="btn-action btn-act-accept" onclick="promptDecision('${{r.image_id}}', 'ACCEPT')">ACCEPT</button>
            <button class="btn-action btn-act-reject" onclick="promptDecision('${{r.image_id}}', 'REJECT')">REJECT</button>
            <button class="btn-action btn-act-review" onclick="promptDecision('${{r.image_id}}', 'NEEDS REVIEW')">NEEDS REVIEW</button>
            <button class="btn-action btn-act-dup" onclick="promptDecision('${{r.image_id}}', 'CONFIRM DUPLICATE')">CONFIRM DUP</button>
            <button class="btn-action btn-act-notdup" onclick="promptDecision('${{r.image_id}}', 'NOT A DUPLICATE')">NOT DUP</button>
          </div>
        </td>
        <td><span class="cluster-tag">${{r.duplicate_cluster_id}}</span></td>
        <td><button class="btn-inspect" onclick="openModal('${{r.image_id}}')">Inspect</button></td>
      `;
      tbody.appendChild(tr);
    }});
  }}

  function filterTable() {{
    const s = document.getElementById("searchBox").value.toLowerCase();
    const c = document.getElementById("classFilter").value;
    const od = document.getElementById("ownerDecisionFilter").value;
    const wf = document.getElementById("workflowFilter").value;
    const p4 = document.getElementById("p4c2Filter").value;
    const cl = document.getElementById("clusterFilter").value;
    
    const filtered = dataset.filter(r => {{
      const matchText = r.image_id.toLowerCase().includes(s) || r.original_filename.toLowerCase().includes(s);
      const matchClass = !c || r.original_dataset_class === c;
      const matchP4 = !p4 || r.p4_c2_human_decision === p4;
      const matchCluster = !cl || (cl === "HAS_CLUSTER" ? r.duplicate_cluster_id !== "NONE" : r.duplicate_cluster_id === "NONE");
      
      const ownerRec = ownerDecisions[r.image_id];
      let matchOwner = true;
      if (od === "NOT_YET_REVIEWED") {{
        matchOwner = !ownerRec;
      }} else if (od) {{
        if (od === "CONFIRM DUPLICATE" || od === "CONFIRM_DUPLICATE") {{
          matchOwner = ownerRec && (ownerRec.owner_decision === 'CONFIRM DUPLICATE' || ownerRec.owner_decision === 'CONFIRM_DUPLICATE');
        }} else {{
          matchOwner = ownerRec && ownerRec.owner_decision === od;
        }}
      }}

      let matchWf = true;
      const isExcluded = ownerRec && (ownerRec.owner_decision === 'REJECT' || ownerRec.owner_decision === 'CONFIRM DUPLICATE' || ownerRec.owner_decision === 'CONFIRM_DUPLICATE');
      if (wf === "NO_STATUS") {{
        // Shows unreviewed candidates, or rejected/duplicate candidates (which have no workflow status)
        matchWf = !ownerRec || !ownerRec.workflow_status || isExcluded;
      }} else if (wf === "IMMEDIATE_ACTION") {{
        matchWf = ownerRec && !isExcluded && (ownerRec.workflow_status === 'IMMEDIATE_ACTION' || ownerRec.workflow_status === 'LIMITED_ACTION');
      }} else if (wf) {{
        matchWf = ownerRec && !isExcluded && ownerRec.workflow_status === wf;
      }}

      return matchText && matchClass && matchP4 && matchCluster && matchOwner && matchWf;
    }});
    renderTable(filtered);
  }}

  function jumpToNextUnreviewed() {{
    const nextItem = dataset.find(r => !ownerDecisions[r.image_id]);
    if (nextItem) {{
      openModal(nextItem.image_id);
    }} else {{
      alert("All 600 candidate images have been reviewed by the owner!");
    }}
  }}

  // Prompt Confirmation Flow
  function promptDecision(imageId, decision) {{
    const r = dataset.find(x => x.image_id === imageId);
    if (!r) return;
    
    pendingDecisionTarget = {{
      image_id: imageId,
      original_filename: r.original_filename,
      sha256: r.sha256,
      decision: decision,
      p4_c2_decision: r.p4_c2_human_decision,
      duplicate_cluster_id: r.duplicate_cluster_id
    }};

    // Clear feedback messages
    const fbSuccess = document.getElementById("confirmFeedbackSuccess");
    const fbError = document.getElementById("confirmFeedbackError");
    fbSuccess.style.display = "none";
    fbError.style.display = "none";
    
    const btnCommit = document.getElementById("btnCommitConfirm");
    btnCommit.disabled = false;
    btnCommit.innerText = "Confirm & Save Decision";

    const wfSection = document.getElementById("workflowStatusSection");
    const existing = ownerDecisions[imageId];

    // LIFECYCLE RULES:
    if (decision === 'REJECT' || decision === 'CONFIRM DUPLICATE' || decision === 'CONFIRM_DUPLICATE') {{
      // REJECT & CONFIRM DUPLICATE behaviour: Hide entire Workflow Status section, do not require workflow status
      wfSection.style.display = "none";
      selectedWorkflowStatus = "";
    }} else {{
      // ACCEPT & NEEDS REVIEW & NOT A DUPLICATE:
      // Show Workflow Status section, default to IN_PROCESS (never COMPLETED)
      wfSection.style.display = "block";
      
      const isPrevExcluded = (existing && (existing.owner_decision === 'REJECT' || existing.owner_decision === 'CONFIRM DUPLICATE' || existing.owner_decision === 'CONFIRM_DUPLICATE'));
      if (existing && existing.workflow_status && !isPrevExcluded) {{
        selectWorkflowStatus(existing.workflow_status);
      }} else {{
        // Automatically select IN_PROCESS by default!
        selectWorkflowStatus('IN_PROCESS');
      }}
    }}

    // Check if notes already in modal input or existing decision
    let prefillNotes = "";
    if (currentModalId === imageId) {{
      prefillNotes = document.getElementById("modalNotesInput").value;
    }} else if (existing) {{
      prefillNotes = existing.reviewer_notes || "";
    }}
    document.getElementById("confirmNotesText").value = prefillNotes;

    const detailsBox = document.getElementById("confirmDetails");
    detailsBox.innerHTML = `
      <div style="background: #0f172a; padding: 12px; border-radius: 6px; border: 1px solid #334155; margin-bottom: 12px;">
        <div><strong>Candidate ID:</strong> <span style="color:#38bdf8;">${{r.image_id}}</span> (${{r.original_filename}})</div>
        <div><strong>Class:</strong> ${{r.original_dataset_class}}</div>
        <div style="margin-top: 6px;"><strong>Selected Action:</strong> ${{getDecisionBadge(decision)}}</div>
      </div>
    `;
    
    document.getElementById("confirmModal").style.display = "block";
  }}

  function closeConfirmModal() {{
    document.getElementById("confirmModal").style.display = "none";
    pendingDecisionTarget = null;
    selectedWorkflowStatus = null;
  }}

  // Actual Server Save Execution with Strict Verification
  async function executeSaveDecision() {{
    if (!pendingDecisionTarget) return;
    
    const imageId = pendingDecisionTarget.image_id;
    const rawDecision = pendingDecisionTarget.decision;
    const notes = document.getElementById("confirmNotesText").value.trim();

    // Standardize decision string to canonical format
    let decision = rawDecision;
    if (rawDecision === 'CONFIRM_DUPLICATE') decision = 'CONFIRM DUPLICATE';
    else if (rawDecision === 'NOT_A_DUPLICATE') decision = 'NOT A DUPLICATE';
    else if (rawDecision === 'NEEDS_REVIEW') decision = 'NEEDS REVIEW';

    // Check workflow status for non-reject/non-duplicate decisions
    let finalWfStatus = "";
    if (decision !== 'REJECT' && decision !== 'CONFIRM DUPLICATE') {{
      if (!selectedWorkflowStatus) {{
        selectedWorkflowStatus = 'IN_PROCESS';
      }}
      finalWfStatus = selectedWorkflowStatus;
    }}

    const fbSuccess = document.getElementById("confirmFeedbackSuccess");
    const fbError = document.getElementById("confirmFeedbackError");
    const btnCommit = document.getElementById("btnCommitConfirm");
    
    fbSuccess.style.display = "none";
    fbError.style.display = "none";
    btnCommit.disabled = true;
    btnCommit.innerText = "⏳ Saving to CSV Registry...";

    const record = {{
      image_id: imageId,
      original_filename: pendingDecisionTarget.original_filename,
      sha256: pendingDecisionTarget.sha256,
      reviewer_id: "PROJECT_OWNER",
      decision_timestamp_utc: new Date().toISOString(),
      owner_decision: decision,
      reviewer_notes: notes,
      p4_c2_decision: pendingDecisionTarget.p4_c2_decision,
      duplicate_cluster_id: pendingDecisionTarget.duplicate_cluster_id,
      review_status: `OWNER_${{decision.replace(/\\s+/g, '_')}}`,
      workflow_status: finalWfStatus
    }};

    try {{
      // Verify server connection before posting
      if (!isBackendConnected) {{
        await checkBackendServer();
      }}

      // POST to backend review server
      const resp = await fetch(API_BASE + '/api/save_decision', {{
        method: 'POST',
        headers: {{ 'Content-Type': 'application/json' }},
        body: JSON.stringify(record)
      }});

      if (!resp.ok) {{
        let errMsg = `HTTP Error ${{resp.status}}: ${{resp.statusText}}`;
        try {{
          const errData = await resp.json();
          if (errData.message) errMsg = errData.message;
        }} catch(e) {{}}
        throw new Error(errMsg);
      }}

      const result = await resp.json();
      if (result.status !== 'ok') {{
        throw new Error(result.message || "Unknown error response from review server");
      }}

      // SUCCESS: Update client state
      ownerDecisions[imageId] = record;
      saveToLocalStorage();
      updateProgressCounters();

      // Update table row badge
      const cell = document.getElementById(`status-cell-${{imageId}}`);
      if (cell) {{
        if (decision === 'REJECT' || decision === 'CONFIRM DUPLICATE' || !finalWfStatus) {{
          cell.innerHTML = getDecisionBadge(decision);
        }} else {{
          cell.innerHTML = `${{getDecisionBadge(decision)}}<br>${{getWorkflowBadge(finalWfStatus)}}`;
        }}
      }}

      // Update inspect modal badge container safely if open
      const modalBadgeContainer = document.getElementById("modalCurrentOwnerBadgeContainer");
      if (modalBadgeContainer && currentModalId === imageId) {{
        if (decision === 'REJECT' || decision === 'CONFIRM DUPLICATE' || !finalWfStatus) {{
          modalBadgeContainer.innerHTML = getDecisionBadge(decision);
        }} else {{
          modalBadgeContainer.innerHTML = `${{getDecisionBadge(decision)}} ${{getWorkflowBadge(finalWfStatus)}}`;
        }}
        document.getElementById("modalNotesInput").value = notes;
        
        // Also update modalMetadata
        const metaBox = document.getElementById("modalMetadata");
        const r = dataset.find(x => x.image_id === imageId);
        if (metaBox && r) {{
          updateModalMetadataHtml(r, record);
        }}
      }}

      // Display explicit success confirmation message
      const wfMsg = finalWfStatus ? ` [<code>${{finalWfStatus}}</code>]` : '';
      fbSuccess.innerHTML = `✓ <strong>Confirmed!</strong> Successfully persisted decision <code>${{decision}}</code>${{wfMsg}} for candidate <code>${{imageId}}</code> to <code>EXP11_P4_C3_OWNER_REVIEW_REGISTRY.csv</code>.`;
      fbSuccess.style.display = "block";
      showToast(`✓ Saved: ${{imageId}} -> ${{decision}}${{finalWfStatus ? ' [' + finalWfStatus + ']' : ''}}`);

      // Wait 700ms so the user sees the confirmation before modal closes
      setTimeout(() => {{
        closeConfirmModal();
      }}, 700);

    }} catch (err) {{
      console.error("Save decision failed:", err);
      btnCommit.disabled = false;
      btnCommit.innerText = "Confirm & Save Decision";
      
      fbError.innerHTML = `
        ❌ <strong>Save Failed:</strong> ${{err.message}}<br>
        <div style="font-size:11px; margin-top:6px; color:#fecdd3;">
          Target Endpoint: <code>${{API_BASE}}/api/save_decision</code><br>
          Please make sure the Python review server is running:<br>
          <code style="background:#0f172a; padding:2px 6px; border-radius:4px;">python tools/exp11_p4_dashboard_server.py</code>
        </div>
      `;
      fbError.style.display = "block";
      showToast(`❌ Save Failed: ${{err.message}}`, true);
    }}
  }}

  function updateModalMetadataHtml(r, ownerRec) {{
    const ownerDecision = ownerRec ? ownerRec.owner_decision : null;
    const isExcluded = (ownerDecision === 'REJECT' || ownerDecision === 'CONFIRM DUPLICATE' || ownerDecision === 'CONFIRM_DUPLICATE');
    const ownerWf = (ownerRec && !isExcluded) ? ownerRec.workflow_status : null;
    const metaBox = document.getElementById("modalMetadata");
    metaBox.innerHTML = `
      <h3 style="color: #38bdf8; margin-bottom: 8px;">Candidate: ${{r.image_id}}</h3>
      <div><strong>Filename:</strong> ${{r.original_filename}}</div>
      <div><strong>Class:</strong> ${{r.original_dataset_class}}</div>
      <div><strong>P4-C2 Baseline:</strong> <span class="badge" style="background:#0284c7;color:white;">${{r.p4_c2_human_decision}}</span></div>
      <div><strong>Owner Decision:</strong> ${{getDecisionBadge(ownerDecision)}}</div>
      ${{ownerDecision && !isExcluded && ownerWf ? `<div style="margin-top: 4px;"><strong>Workflow Status:</strong> ${{getWorkflowBadge(ownerWf)}}</div>` : ''}}
      <div style="margin-top: 6px;"><strong>Duplicate Cluster:</strong> ${{r.duplicate_cluster_id}}</div>
      <div><strong>Representative:</strong> ${{r.representative_image_id}}</div>
      <div><strong>P3 Screening:</strong> ${{r.p3_screening_verdict}}</div>
      <div style="word-break: break-all; margin: 4px 0;"><strong>SHA-256:</strong> <span style="font-family: monospace; font-size: 11px;">${{r.sha256}}</span></div>
      <div style="margin-top: 6px; font-size: 12px; color: #94a3b8;">
        <strong>Preliminary Evidence Notes:</strong><br>
        <span style="color: #cbd5e1;">${{r.review_evidence_notes}}</span>
      </div>
    `;
  }}

  // Inspect Modal Functions
  function openModal(id) {{
    currentModalId = id;
    const r = dataset.find(x => x.image_id === id);
    if (!r) return;
    
    const folder = r.original_dataset_class === "pothole" ? "Pothole" : "Plain";
    const relPath = `../acquisition/public_research/staged/Road_Anomaly_Detection/${{folder}}/${{r.original_filename}}`;
    
    const img = document.getElementById("modalImg");
    img.src = relPath;
    currentZoom = 1.0;
    img.style.transform = `scale(${{currentZoom}})`;
    
    const ownerRec = ownerDecisions[r.image_id];
    const ownerDecision = ownerRec ? ownerRec.owner_decision : null;
    const isExcluded = (ownerDecision === 'REJECT' || ownerDecision === 'CONFIRM DUPLICATE' || ownerDecision === 'CONFIRM_DUPLICATE');
    const ownerWf = (ownerRec && !isExcluded) ? ownerRec.workflow_status : null;
    const ownerBadgeHtml = (!ownerDecision || isExcluded || !ownerWf)
      ? getDecisionBadge(ownerDecision)
      : `${{getDecisionBadge(ownerDecision)}} ${{getWorkflowBadge(ownerWf)}}`;
      
    const existingNotes = ownerRec ? (ownerRec.reviewer_notes || "") : "";
    document.getElementById("modalNotesInput").value = existingNotes;

    // Update modal badge container safely
    const badgeContainer = document.getElementById("modalCurrentOwnerBadgeContainer");
    if (badgeContainer) {{
      badgeContainer.innerHTML = ownerBadgeHtml;
    }}

    updateModalMetadataHtml(r, ownerRec);
    document.getElementById("imageModal").style.display = "block";
  }}

  function closeModal() {{
    document.getElementById("imageModal").style.display = "none";
    currentModalId = null;
  }}

  function prevModalImage() {{
    if (!currentModalId) return;
    const idx = dataset.findIndex(x => x.image_id === currentModalId);
    if (idx > 0) openModal(dataset[idx - 1].image_id);
  }}

  function nextModalImage() {{
    if (!currentModalId) return;
    const idx = dataset.findIndex(x => x.image_id === currentModalId);
    if (idx < dataset.length - 1) openModal(dataset[idx + 1].image_id);
  }}

  function zoomIn() {{
    currentZoom += 0.25;
    document.getElementById("modalImg").style.transform = `scale(${{currentZoom}})`;
  }}

  function zoomOut() {{
    if (currentZoom > 0.5) {{
      currentZoom -= 0.25;
      document.getElementById("modalImg").style.transform = `scale(${{currentZoom}})`;
    }}
  }}

  function resetZoom() {{
    currentZoom = 1.0;
    document.getElementById("modalImg").style.transform = `scale(${{currentZoom}})`;
  }}

  // CSV Export & Import Utilities
  function exportRegistryCSV() {{
    const keys = Object.keys(ownerDecisions);
    if (keys.length === 0) {{
      alert("No owner review decisions recorded yet!");
      return;
    }}
    
    const headers = [
      "image_id", "original_filename", "sha256", "reviewer_id",
      "decision_timestamp_utc", "owner_decision", "reviewer_notes",
      "p4_c2_decision", "duplicate_cluster_id", "review_status",
      "workflow_status"
    ];
    
    let csvContent = headers.join(",") + "\\n";
    keys.forEach(k => {{
      const r = ownerDecisions[k];
      const row = headers.map(h => `"${{(r[h] || '').toString().replace(/"/g, '""')}}"`);
      csvContent += row.join(",") + "\\n";
    }});

    const blob = new Blob([csvContent], {{ type: 'text/csv;charset=utf-8;' }});
    const url = URL.createObjectURL(blob);
    const a = document.createElement("a");
    a.href = url;
    a.download = "EXP11_P4_C3_OWNER_REVIEW_REGISTRY.csv";
    document.body.appendChild(a);
    a.click();
    document.body.removeChild(a);
  }}

  function importRegistryCSV(e) {{
    const file = e.target.files[0];
    if (!file) return;
    const reader = new FileReader();
    reader.onload = function(evt) {{
      const text = evt.target.result;
      const lines = text.split(/\\r?\\n/).filter(l => l.trim().length > 0);
      if (lines.length <= 1) return;
      
      const headers = lines[0].split(',').map(h => h.replace(/^"|"$/g, '').trim());
      let count = 0;
      for (let i = 1; i < lines.length; i++) {{
        const vals = lines[i].split(',').map(v => v.replace(/^"|"$/g, '').trim());
        if (vals.length >= headers.length) {{
          const rec = {{}};
          headers.forEach((h, idx) => {{ rec[h] = vals[idx]; }});
          if (rec.owner_decision === 'REJECT' || rec.owner_decision === 'CONFIRM DUPLICATE') {{
            rec.workflow_status = '';
          }} else if (rec.workflow_status === 'LIMITED_ACTION') {{
            rec.workflow_status = 'IMMEDIATE_ACTION';
          }}
          if (rec.image_id && rec.owner_decision) {{
            ownerDecisions[rec.image_id] = rec;
            count++;
          }}
        }}
      }}
      saveToLocalStorage();
      updateProgressCounters();
      filterTable();
      showToast(`Imported ${{count}} owner review records.`);
    }};
    reader.readAsText(file);
  }}

  // Dismiss modals on outside click
  window.onclick = function(event) {{
    const imgModal = document.getElementById("imageModal");
    const confModal = document.getElementById("confirmModal");
    if (event.target === confModal) {{
      closeConfirmModal();
    }} else if (event.target === imgModal) {{
      closeModal();
    }}
  }};

  // Keyboard navigation
  window.onkeydown = function(e) {{
    if (document.getElementById("confirmModal").style.display === "block") return;
    if (document.getElementById("imageModal").style.display === "block") {{
      if (e.key === "Escape") closeModal();
      else if (e.key === "ArrowLeft") prevModalImage();
      else if (e.key === "ArrowRight") nextModalImage();
    }}
  }};

  // Run on start
  initDashboard();
</script>
</body>
</html>
"""

    with open(dashboard_path, "w", encoding="utf-8") as f:
        f.write(html)
    print(f"Generated upgraded review dashboard at {dashboard_path} ({len(rows)} records embedded).")

if __name__ == "__main__":
    build_dashboard()
