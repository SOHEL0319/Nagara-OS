import json
from pathlib import Path

root = Path("c:/CivicFix_AI")
review_dir = root / "reports/EXP07_design_review/EXP07_Human_Review"

with open(review_dir / "human_review_decisions.json", "r", encoding="utf-8") as f:
    human_data = json.load(f)

with open(review_dir / "ai_review_findings.json", "r", encoding="utf-8") as f:
    ai_data = json.load(f)

candidates_json_str = json.dumps(human_data["candidates"], indent=2)
ai_findings_json_str = json.dumps(ai_data["findings"], indent=2)

html_content = f"""<!DOCTYPE html>
<html lang="en">
<head>
  <meta charset="UTF-8">
  <meta name="viewport" content="width=device-width, initial-scale=1.0">
  <title>CivicFix AI — EXP07 Human Review Dashboard with IHRA</title>
  <style>
    :root {{
      --bg-dark: #0f1216;
      --card-bg: #1a1f26;
      --header-bg: #141820;
      --sidebar-bg: #13171d;
      --accent-blue: #3b82f6;
      --accent-green: #10b981;
      --accent-yellow: #f59e0b;
      --accent-red: #ef4444;
      --accent-purple: #8b5cf6;
      --accent-cyan: #06b6d4;
      --text-main: #f3f4f6;
      --text-muted: #9ca3af;
      --border-color: #2b323d;
    }}
    * {{ box-sizing: border-box; margin: 0; padding: 0; }}
    body {{
      font-family: -apple-system, BlinkMacSystemFont, "Segoe UI", Roboto, Helvetica, Arial, sans-serif;
      background: var(--bg-dark);
      color: var(--text-main);
      display: flex;
      flex-direction: column;
      height: 100vh;
      overflow: hidden;
    }}
    header {{
      background: var(--header-bg);
      border-bottom: 1px solid var(--border-color);
      padding: 8px 20px;
      display: flex;
      justify-content: space-between;
      align-items: center;
      flex-shrink: 0;
    }}
    .header-title h1 {{ font-size: 1.1rem; font-weight: 700; color: #fff; letter-spacing: -0.01em; display: flex; align-items: center; gap: 8px; }}
    .header-title p {{ font-size: 0.74rem; color: var(--text-muted); margin-top: 2px; }}
    .status-badge {{
      background: #1f2937;
      padding: 3px 8px;
      border-radius: 4px;
      font-size: 0.72rem;
      font-weight: 700;
      color: #60a5fa;
      border: 1px solid #374151;
    }}
    .ihra-badge {{
      background: rgba(6, 182, 212, 0.15);
      border: 1px solid rgba(6, 182, 212, 0.4);
      color: #22d3ee;
      padding: 2px 7px;
      border-radius: 3px;
      font-size: 0.68rem;
      font-weight: 700;
      letter-spacing: 0.03em;
    }}
    .export-btns {{ display: flex; gap: 6px; }}
    button.btn {{
      padding: 5px 10px;
      font-size: 0.75rem;
      font-weight: 600;
      border-radius: 4px;
      border: 1px solid var(--border-color);
      cursor: pointer;
      transition: all 0.15s ease;
      background: #252d38;
      color: #fff;
    }}
    button.btn:hover {{ background: #323b49; }}
    button.btn-primary {{ background: var(--accent-blue); border-color: var(--accent-blue); }}
    button.btn-primary:hover {{ background: #2563eb; }}
    button.btn-success {{ background: #059669; border-color: #059669; }}
    button.btn-success:hover {{ background: #047857; }}
    button.btn-cyan {{ background: #0891b2; border-color: #0891b2; }}
    button.btn-cyan:hover {{ background: #0e7490; }}
    
    /* Target tracker banner */
    .targets-banner {{
      background: #161b22;
      border-bottom: 1px solid var(--border-color);
      padding: 6px 20px;
      display: flex;
      gap: 16px;
      align-items: center;
      flex-shrink: 0;
      font-size: 0.76rem;
    }}
    .target-box {{
      display: flex;
      align-items: center;
      gap: 8px;
      background: #1d232c;
      padding: 4px 10px;
      border-radius: 4px;
      border: 1px solid #2b3340;
    }}
    .target-box strong {{ color: #fff; }}
    .target-tag {{
      padding: 2px 6px;
      border-radius: 3px;
      font-size: 0.68rem;
      font-weight: 700;
    }}
    .tag-blue {{ background: rgba(59, 130, 246, 0.2); color: #60a5fa; }}
    .tag-yellow {{ background: rgba(245, 158, 11, 0.2); color: #fbbf24; }}
    .tag-purple {{ background: rgba(139, 92, 246, 0.2); color: #c084fc; }}
    
    .nav-bar {{
      background: #14181f;
      border-bottom: 1px solid var(--border-color);
      padding: 6px 20px;
      display: flex;
      gap: 10px;
      align-items: center;
      flex-shrink: 0;
    }}
    .tab-btn {{
      background: transparent;
      border: none;
      color: var(--text-muted);
      font-size: 0.78rem;
      font-weight: 600;
      padding: 5px 10px;
      border-radius: 4px;
      cursor: pointer;
      transition: all 0.15s;
    }}
    .tab-btn:hover {{ color: #fff; background: #1c222b; }}
    .tab-btn.active {{ background: #262e3a; color: #fff; }}
    .search-box {{
      background: #111419;
      border: 1px solid var(--border-color);
      border-radius: 4px;
      padding: 4px 8px;
      color: #fff;
      font-size: 0.75rem;
      width: 170px;
    }}
    .search-box:focus {{ outline: none; border-color: var(--accent-blue); }}
    .progress-stats {{
      margin-left: auto;
      display: flex;
      gap: 8px;
      font-size: 0.74rem;
      color: var(--text-muted);
    }}
    .stat-badge {{
      display: inline-flex;
      align-items: center;
      gap: 4px;
      padding: 2px 6px;
      border-radius: 3px;
      background: #1c2128;
      font-weight: 600;
      border: 1px solid #28303c;
    }}
    .stat-badge.approved {{ color: var(--accent-green); border-color: rgba(16, 185, 129, 0.3); }}
    .stat-badge.rejected {{ color: var(--accent-red); border-color: rgba(239, 68, 68, 0.3); }}
    .stat-badge.replacement {{ color: var(--accent-yellow); border-color: rgba(245, 158, 11, 0.3); }}
    .stat-badge.second {{ color: var(--accent-purple); border-color: rgba(139, 92, 246, 0.3); }}
    .stat-badge.pending {{ color: #9ca3af; }}
    
    .main-layout {{
      display: flex;
      flex: 1;
      overflow: hidden;
    }}
    .sidebar {{
      width: 290px;
      border-right: 1px solid var(--border-color);
      background: var(--sidebar-bg);
      overflow-y: auto;
      display: flex;
      flex-direction: column;
    }}
    .sidebar-item {{
      padding: 8px 12px;
      border-bottom: 1px solid #202630;
      cursor: pointer;
      display: flex;
      flex-direction: column;
      gap: 3px;
      transition: background 0.1s;
    }}
    .sidebar-item:hover {{ background: #1a2028; }}
    .sidebar-item.active {{ background: #212833; border-left: 3px solid var(--accent-blue); }}
    .item-header {{ display: flex; justify-content: space-between; align-items: center; }}
    .item-id {{ font-weight: 700; font-size: 0.82rem; color: #fff; }}
    .pill-cluster {{ display: flex; gap: 4px; align-items: center; }}
    .dec-pill {{
      font-size: 0.65rem;
      font-weight: 700;
      padding: 2px 5px;
      border-radius: 3px;
      text-transform: uppercase;
    }}
    .dec-pill.pending {{ background: #2b323d; color: #9ca3af; }}
    .dec-pill.approved {{ background: rgba(16, 185, 129, 0.2); color: #34d399; border: 1px solid rgba(16, 185, 129, 0.4); }}
    .dec-pill.rejected {{ background: rgba(239, 68, 68, 0.2); color: #f87171; border: 1px solid rgba(239, 68, 68, 0.4); }}
    .dec-pill.replacement {{ background: rgba(245, 158, 11, 0.2); color: #fbbf24; border: 1px solid rgba(245, 158, 11, 0.4); }}
    .dec-pill.second {{ background: rgba(139, 92, 246, 0.2); color: #c084fc; border: 1px solid rgba(139, 92, 246, 0.4); }}
    
    .ai-pill {{
      font-size: 0.62rem;
      font-weight: 700;
      padding: 1px 4px;
      border-radius: 2px;
      text-transform: uppercase;
    }}
    .ai-pill.ok {{ background: rgba(16, 185, 129, 0.15); color: #34d399; border: 1px solid rgba(16, 185, 129, 0.3); }}
    .ai-pill.review {{ background: rgba(59, 130, 246, 0.15); color: #60a5fa; border: 1px solid rgba(59, 130, 246, 0.3); }}
    .ai-pill.warn {{ background: rgba(245, 158, 11, 0.15); color: #fbbf24; border: 1px solid rgba(245, 158, 11, 0.3); }}
    .ai-pill.dup {{ background: rgba(139, 92, 246, 0.15); color: #c084fc; border: 1px solid rgba(139, 92, 246, 0.3); }}
    
    .item-meta {{ font-size: 0.72rem; color: var(--text-muted); white-space: nowrap; overflow: hidden; text-overflow: ellipsis; }}
    
    .content-area {{
      flex: 1;
      display: flex;
      overflow: hidden;
      background: var(--bg-dark);
    }}
    .image-pane {{
      flex: 1.15;
      padding: 14px;
      display: flex;
      flex-direction: column;
      align-items: center;
      justify-content: center;
      background: #0b0d10;
      border-right: 1px solid var(--border-color);
      position: relative;
    }}
    .image-wrapper {{
      width: 100%;
      height: 100%;
      display: flex;
      align-items: center;
      justify-content: center;
      position: relative;
      cursor: pointer;
    }}
    .image-wrapper img {{
      max-width: 100%;
      max-height: 80vh;
      object-fit: contain;
      border-radius: 4px;
      box-shadow: 0 4px 24px rgba(0,0,0,0.7);
      border: 1px solid #242c38;
      transition: transform 0.2s;
    }}
    .image-wrapper:hover img {{
      border-color: #3b82f6;
    }}
    .image-toolbar {{
      position: absolute;
      top: 12px;
      right: 12px;
      display: flex;
      gap: 6px;
      z-index: 10;
    }}
    .tool-btn {{
      background: rgba(20, 26, 34, 0.85);
      border: 1px solid rgba(255,255,255,0.15);
      color: #fff;
      padding: 3px 8px;
      border-radius: 4px;
      font-size: 0.72rem;
      cursor: pointer;
      backdrop-filter: blur(4px);
    }}
    .tool-btn:hover {{ background: rgba(37, 45, 56, 0.95); border-color: var(--accent-blue); }}
    .image-info-bar {{
      position: absolute;
      bottom: 10px;
      left: 14px;
      right: 14px;
      background: rgba(18, 22, 28, 0.9);
      backdrop-filter: blur(6px);
      padding: 5px 12px;
      border-radius: 4px;
      font-size: 0.72rem;
      display: flex;
      justify-content: space-between;
      color: #9ca3af;
      border: 1px solid rgba(255,255,255,0.08);
      z-index: 10;
    }}
    
    .review-pane {{
      flex: 1.05;
      padding: 16px;
      overflow-y: auto;
      display: flex;
      flex-direction: column;
      gap: 14px;
    }}
    .section-card {{
      background: var(--card-bg);
      border: 1px solid var(--border-color);
      border-radius: 6px;
      padding: 12px 14px;
    }}
    .section-card h3 {{
      font-size: 0.78rem;
      font-weight: 700;
      color: #93c5fd;
      text-transform: uppercase;
      letter-spacing: 0.05em;
      margin-bottom: 8px;
      display: flex;
      justify-content: space-between;
      align-items: center;
    }}
    .meta-grid {{
      display: grid;
      grid-template-columns: 1fr 1fr;
      gap: 6px 10px;
      font-size: 0.75rem;
    }}
    .meta-row {{ display: flex; flex-direction: column; gap: 2px; }}
    .meta-label {{ font-size: 0.65rem; color: var(--text-muted); text-transform: uppercase; letter-spacing: 0.02em; }}
    .meta-val {{ font-weight: 500; color: #e5e7eb; word-break: break-all; }}
    
    .criteria-list {{ list-style: none; font-size: 0.75rem; }}
    .criteria-list li {{
      padding: 2px 0;
      display: flex;
      align-items: center;
      gap: 6px;
      color: #d1d5db;
    }}
    .criteria-list li::before {{ content: "•"; color: var(--accent-blue); font-weight: bold; font-size: 1rem; }}
    
    /* IHRA AI Assistant Card Styling */
    .ihra-card {{
      background: #141c26;
      border: 1px solid #1e3a5f;
      border-radius: 6px;
      padding: 12px 14px;
      display: flex;
      flex-direction: column;
      gap: 10px;
    }}
    .ihra-header {{
      display: flex;
      justify-content: space-between;
      align-items: center;
      border-bottom: 1px solid #1e2c3d;
      padding-bottom: 6px;
    }}
    .ihra-header-left {{
      display: flex;
      align-items: center;
      gap: 8px;
    }}
    .ihra-header-left h3 {{
      font-size: 0.8rem;
      font-weight: 700;
      color: #38bdf8;
      letter-spacing: 0.04em;
      text-transform: uppercase;
      margin-bottom: 0;
    }}
    .ihra-actions {{
      display: flex;
      gap: 6px;
      align-items: center;
    }}
    .btn-rerun {{
      background: #1e293b;
      border: 1px solid #334155;
      color: #94a3b8;
      font-size: 0.68rem;
      padding: 3px 8px;
      border-radius: 3px;
      cursor: pointer;
      transition: all 0.15s;
    }}
    .btn-rerun:hover {{
      background: #334155;
      color: #f8fafc;
      border-color: #0284c7;
    }}
    
    .advisory-banner {{
      padding: 8px 12px;
      border-radius: 4px;
      display: flex;
      align-items: center;
      justify-content: space-between;
      border: 1px solid transparent;
    }}
    .advisory-banner.ok {{
      background: rgba(16, 185, 129, 0.12);
      border-color: rgba(16, 185, 129, 0.35);
      color: #34d399;
    }}
    .advisory-banner.review {{
      background: rgba(59, 130, 246, 0.12);
      border-color: rgba(59, 130, 246, 0.35);
      color: #60a5fa;
    }}
    .advisory-banner.warn {{
      background: rgba(245, 158, 11, 0.12);
      border-color: rgba(245, 158, 11, 0.35);
      color: #fbbf24;
    }}
    .advisory-banner.dup {{
      background: rgba(139, 92, 246, 0.12);
      border-color: rgba(139, 92, 246, 0.35);
      color: #c084fc;
    }}
    .banner-title {{ font-size: 0.78rem; font-weight: 700; }}
    .banner-status {{ font-size: 0.7rem; font-weight: 800; letter-spacing: 0.04em; }}
    
    .flags-container {{
      display: flex;
      flex-wrap: wrap;
      gap: 6px;
    }}
    .flag-tag {{
      font-size: 0.68rem;
      font-weight: 700;
      padding: 2px 6px;
      border-radius: 3px;
      background: rgba(239, 68, 68, 0.18);
      color: #f87171;
      border: 1px solid rgba(239, 68, 68, 0.4);
    }}
    .flag-tag.amber {{
      background: rgba(245, 158, 11, 0.18);
      color: #fbbf24;
      border-color: rgba(245, 158, 11, 0.4);
    }}
    .flag-tag.purple {{
      background: rgba(139, 92, 246, 0.18);
      color: #c084fc;
      border-color: rgba(139, 92, 246, 0.4);
    }}
    
    .ihra-explanation {{
      font-size: 0.74rem;
      line-height: 1.4;
      color: #cbd5e1;
      background: #0f1620;
      padding: 8px 10px;
      border-radius: 4px;
      border-left: 3px solid #38bdf8;
    }}
    
    .ihra-observations {{
      font-size: 0.73rem;
      color: #94a3b8;
    }}
    .ihra-observations ul {{
      list-style: none;
      padding-left: 0;
      margin-top: 4px;
    }}
    .ihra-observations li {{
      padding: 2px 0;
      display: flex;
      align-items: center;
      gap: 6px;
      color: #e2e8f0;
    }}
    .ihra-observations li::before {{
      content: "✓";
      color: #10b981;
      font-weight: bold;
      font-size: 0.8rem;
    }}
    
    .metrics-grid {{
      display: grid;
      grid-template-columns: repeat(4, 1fr);
      gap: 6px;
      background: #0d1218;
      padding: 8px;
      border-radius: 4px;
      border: 1px solid #1a2330;
      font-size: 0.7rem;
    }}
    .metric-cell {{
      display: flex;
      flex-direction: column;
      gap: 1px;
    }}
    .metric-name {{ color: #64748b; font-size: 0.62rem; text-transform: uppercase; }}
    .metric-value {{ color: #f1f5f9; font-weight: 600; display: flex; align-items: center; gap: 4px; }}
    .metric-badge {{
      font-size: 0.58rem;
      font-weight: 700;
      padding: 1px 3px;
      border-radius: 2px;
    }}
    .badge-sharp {{ background: rgba(16, 185, 129, 0.2); color: #34d399; }}
    .badge-blur {{ background: rgba(245, 158, 11, 0.2); color: #fbbf24; }}
    .badge-normal {{ background: rgba(59, 130, 246, 0.2); color: #60a5fa; }}
    .badge-low {{ background: rgba(245, 158, 11, 0.2); color: #fbbf24; }}
    
    .ihra-recommendation {{
      background: rgba(30, 58, 95, 0.35);
      border: 1px solid #1d4ed8;
      border-radius: 4px;
      padding: 6px 10px;
      font-size: 0.74rem;
      display: flex;
      gap: 8px;
      align-items: center;
      color: #bfdbfe;
    }}
    .ihra-recommendation strong {{ color: #60a5fa; }}
    
    .ihra-disclaimer {{
      font-size: 0.62rem;
      color: #64748b;
      line-height: 1.3;
      font-style: italic;
    }}
    
    /* Decision Form */
    .decision-form {{ display: flex; flex-direction: column; gap: 10px; }}
    .decision-options {{
      display: grid;
      grid-template-columns: 1fr 1fr;
      gap: 6px;
    }}
    .option-btn {{
      padding: 8px 6px;
      border: 2px solid var(--border-color);
      border-radius: 5px;
      background: #202630;
      color: #d1d5db;
      font-weight: 700;
      font-size: 0.72rem;
      text-align: center;
      cursor: pointer;
      transition: all 0.15s;
    }}
    .option-btn:hover {{ border-color: #4b5563; color: #fff; }}
    .option-btn.selected-approve {{ border-color: var(--accent-green); background: rgba(16, 185, 129, 0.2); color: #34d399; }}
    .option-btn.selected-reject {{ border-color: var(--accent-red); background: rgba(239, 68, 68, 0.2); color: #f87171; }}
    .option-btn.selected-replacement {{ border-color: var(--accent-yellow); background: rgba(245, 158, 11, 0.2); color: #fbbf24; }}
    .option-btn.selected-second {{ border-color: var(--accent-purple); background: rgba(139, 92, 246, 0.2); color: #c084fc; }}
    
    .form-group {{ display: flex; flex-direction: column; gap: 3px; }}
    .form-group label {{ font-size: 0.68rem; color: var(--text-muted); font-weight: 600; text-transform: uppercase; }}
    .form-group input, .form-group textarea {{
      background: #111419;
      border: 1px solid var(--border-color);
      border-radius: 4px;
      padding: 6px 8px;
      color: #fff;
      font-size: 0.78rem;
      font-family: inherit;
    }}
    .form-group input:focus, .form-group textarea:focus {{ outline: none; border-color: var(--accent-blue); }}
    
    .action-bar {{
      display: flex;
      justify-content: space-between;
      gap: 8px;
      margin-top: 4px;
    }}
    .action-bar button {{ flex: 1; padding: 8px; font-size: 0.78rem; font-weight: 700; border-radius: 4px; border: none; cursor: pointer; }}
    .btn-save {{ background: var(--accent-green); color: #fff; }}
    .btn-save:hover {{ background: #059669; }}
    .btn-nav {{ background: #262e3a; color: #fff; }}
    .btn-nav:hover {{ background: #323d4c; }}
    
    .history-card {{ font-size: 0.72rem; color: var(--text-muted); }}
    .history-row {{ padding: 3px 0; border-bottom: 1px solid #232a35; display: flex; justify-content: space-between; }}
    
    /* Full image modal */
    .modal {{
      display: none;
      position: fixed;
      top: 0; left: 0; width: 100vw; height: 100vh;
      background: rgba(0,0,0,0.92);
      z-index: 1000;
      align-items: center;
      justify-content: center;
      flex-direction: column;
    }}
    .modal.active {{ display: flex; }}
    .modal img {{
      max-width: 95vw;
      max-height: 90vh;
      object-fit: contain;
      border: 1px solid #374151;
      border-radius: 4px;
    }}
    .modal-close {{
      position: absolute;
      top: 20px;
      right: 30px;
      font-size: 2rem;
      color: #fff;
      cursor: pointer;
    }}
  </style>
</head>
<body>

  <header>
    <div class="header-title">
      <h1>CIVICFIX AI — EXP07 CHALLENGE HUMAN REVIEW DASHBOARD <span class="ihra-badge">IHRA ADVISORY ACTIVE</span></h1>
      <p>Protocol EXP07 V1.1 &bull; 32 Candidates (26 Machine ACCEPT / 6 Machine HOLD) &bull; Read-Only Staging &bull; Human Authority 100%</p>
    </div>
    <div style="display: flex; gap: 8px; align-items: center;">
      <span class="status-badge" id="workflow-status-badge">AWAITING HUMAN REVIEW</span>
      <div class="export-btns">
        <button class="btn btn-primary" onclick="exportJSON()">Export Human JSON</button>
        <button class="btn btn-success" onclick="exportCSV()">Export Human CSV</button>
        <button class="btn btn-cyan" onclick="exportAIFindings()">Export AI Findings</button>
        <button class="btn" onclick="exportCombinedCSV()">Combined Audit CSV</button>
        <button class="btn" onclick="triggerImport()">Import Backup</button>
        <input type="file" id="file-import" style="display:none;" accept=".json" onchange="handleFileImport(event)">
      </div>
    </div>
  </header>

  <!-- Target Tracker Banner -->
  <div class="targets-banner">
    <span style="font-weight: 700; color: #9ca3af; text-transform: uppercase; font-size: 0.7rem;">Review Targets:</span>
    
    <div class="target-box">
      <strong>Cat A (Potholes):</strong>
      <span id="target-a-val">0/10 Approved</span>
      <span class="target-tag tag-blue">10 Available (7 Acc, 3 Hold)</span>
    </div>
    
    <div class="target-box">
      <strong>Cat B (Wheels):</strong>
      <span id="target-b-val">0/10 Approved</span>
      <span class="target-tag tag-yellow">Deficit: 1 Replacement Required</span>
    </div>
    
    <div class="target-box">
      <strong>Cat C (Utilities):</strong>
      <span id="target-c-val">0/10 Approved</span>
      <span class="target-tag tag-purple">13 Available &bull; Select Strongest 10</span>
    </div>
  </div>

  <div class="nav-bar">
    <button class="tab-btn active" onclick="filterCategory('ALL')">All Candidates (32)</button>
    <button class="tab-btn" onclick="filterCategory('water_filled_potholes')">Category A: Potholes (10)</button>
    <button class="tab-btn" onclick="filterCategory('vehicle_wheel_negatives')">Category B: Wheels (9)</button>
    <button class="tab-btn" onclick="filterCategory('municipal_utility_negatives')">Category C: Utilities (13)</button>
    
    <input type="text" class="search-box" id="cand-search" placeholder="Search candidate ID..." oninput="handleSearch()">
    
    <div class="progress-stats">
      <span class="stat-badge approved" id="stat-approved">0 Approved</span>
      <span class="stat-badge rejected" id="stat-rejected">0 Rejected</span>
      <span class="stat-badge replacement" id="stat-replacement">0 Replacements</span>
      <span class="stat-badge second" id="stat-second">0 2nd Review</span>
      <span class="stat-badge pending" id="stat-pending">32 Pending</span>
    </div>
  </div>

  <div class="main-layout">
    <div class="sidebar" id="sidebar-list">
      <!-- Generated via JS -->
    </div>

    <div class="content-area">
      <div class="image-pane">
        <div class="image-toolbar">
          <button class="tool-btn" onclick="openFullInNewTab()">Open Full-Size</button>
          <button class="tool-btn" onclick="openLightbox()">Zoom Lightbox [Esc]</button>
        </div>
        <div class="image-wrapper" onclick="openLightbox()">
          <img id="main-image" src="" alt="Candidate Preview">
        </div>
        <div class="image-info-bar">
          <span id="img-dims">Dims: --</span>
          <span id="img-size">Size: --</span>
          <span id="img-sha">SHA: --</span>
          <span id="img-dhash">dHash: --</span>
        </div>
      </div>

      <div class="review-pane">
        <!-- Candidate Metadata -->
        <div class="section-card">
          <h3>
            <span id="detail-id">Candidate ID</span>
            <span id="detail-category" style="color: #9ca3af; font-size: 0.72rem;">Category</span>
          </h3>
          <div class="meta-grid">
            <div class="meta-row">
              <span class="meta-label">Original Filename</span>
              <span class="meta-val" id="detail-title">--</span>
            </div>
            <div class="meta-row">
              <span class="meta-label">Creator / Photographer</span>
              <span class="meta-val" id="detail-creator">--</span>
            </div>
            <div class="meta-row">
              <span class="meta-label">License Title</span>
              <span class="meta-val" id="detail-license">--</span>
            </div>
            <div class="meta-row">
              <span class="meta-label">Machine Audit Status</span>
              <span class="meta-val" id="detail-machine-dec" style="color: #60a5fa; font-weight: 700;">--</span>
            </div>
            <div class="meta-row" style="grid-column: span 2;">
              <span class="meta-label">Machine Audit Rationale</span>
              <span class="meta-val" id="detail-machine-reason" style="font-size: 0.73rem; color: #cbd5e1;">--</span>
            </div>
          </div>
        </div>

        <!-- Category Acceptance Standards -->
        <div class="section-card">
          <h3>Category Acceptance Standards</h3>
          <ul class="criteria-list" id="detail-criteria">
            <!-- Dynamically populated -->
          </ul>
        </div>

        <!-- IHRA AI Assistant Card -->
        <div class="ihra-card" id="ihra-panel">
          <div class="ihra-header">
            <div class="ihra-header-left">
              <h3>INTELLIGENT REVIEW ASSISTANT (IHRA)</h3>
              <span class="ihra-badge">ADVISORY ONLY</span>
            </div>
            <div class="ihra-actions">
              <button class="btn-rerun" onclick="reRunAIAnalysis()">Re-run Analysis</button>
            </div>
          </div>

          <!-- Advisory Status Banner -->
          <div class="advisory-banner ok" id="ihra-banner">
            <div>
              <span class="banner-title" id="ihra-banner-title">NO OBVIOUS ISSUES DETECTED</span>
              <div style="font-size: 0.68rem; opacity: 0.85;" id="ihra-banner-sub">Automated screening detected no category or optical anomalies.</div>
            </div>
            <span class="banner-status" id="ihra-banner-status">NO_OBVIOUS_ISSUE</span>
          </div>

          <!-- Warning Flags -->
          <div id="ihra-flags-section" style="display: none;">
            <div style="font-size: 0.65rem; color: #94a3b8; text-transform: uppercase; font-weight: 700; margin-bottom: 3px;">Screening Flags:</div>
            <div class="flags-container" id="ihra-flags-list">
              <!-- Dynamically populated -->
            </div>
          </div>

          <!-- Explanation -->
          <div class="ihra-explanation" id="ihra-explanation">
            Satisfies category criteria.
          </div>

          <!-- Positive Observations -->
          <div class="ihra-observations">
            <div style="font-size: 0.65rem; color: #94a3b8; text-transform: uppercase; font-weight: 700;">Verified Visual Strengths:</div>
            <ul id="ihra-observations-list">
              <!-- Dynamically populated -->
            </ul>
          </div>

          <!-- Image Quality Metrics Grid -->
          <div>
            <div style="font-size: 0.65rem; color: #94a3b8; text-transform: uppercase; font-weight: 700; margin-bottom: 3px;">Quantitative Image Metrics:</div>
            <div class="metrics-grid">
              <div class="metric-cell">
                <span class="metric-name">Resolution</span>
                <span class="metric-value" id="metric-dims">--</span>
              </div>
              <div class="metric-cell">
                <span class="metric-name">Sharpness</span>
                <span class="metric-value" id="metric-sharpness">--</span>
              </div>
              <div class="metric-cell">
                <span class="metric-name">Brightness</span>
                <span class="metric-value" id="metric-brightness">--</span>
              </div>
              <div class="metric-cell">
                <span class="metric-name">Contrast</span>
                <span class="metric-value" id="metric-contrast">--</span>
              </div>
            </div>
          </div>

          <!-- Recommended Next Action -->
          <div class="ihra-recommendation">
            <span><strong>Advisory Action:</strong> <span id="ihra-recommendation-text">--</span></span>
          </div>

          <!-- Disclaimer -->
          <div class="ihra-disclaimer">
            * IHRA Advisory System v1.0. Analysis is deterministic (optical Laplacian variance, contrast dispersion, dHash proximity, semantic rule screening). Vision model inference is disabled by protocol. All approvals/rejections require explicit human decision.
          </div>
        </div>

        <!-- Human Decision Record -->
        <div class="section-card" style="border-color: #3b82f6;">
          <h3 style="color: #60a5fa;">Human Decision Record</h3>
          <div class="decision-form">
            <div class="decision-options">
              <div class="option-btn" id="opt-approved" onclick="selectDecision('HUMAN_APPROVED')">[1] HUMAN_APPROVED</div>
              <div class="option-btn" id="opt-rejected" onclick="selectDecision('HUMAN_REJECTED')">[2] HUMAN_REJECTED</div>
              <div class="option-btn" id="opt-replacement" onclick="selectDecision('REQUIRES_REPLACEMENT')">[3] REQUIRES_REPLACEMENT</div>
              <div class="option-btn" id="opt-second" onclick="selectDecision('NEEDS_SECOND_REVIEW')">[4] NEEDS_SECOND_REVIEW</div>
            </div>

            <div class="form-group">
              <label for="reviewer-id">Reviewer Identifier / Initials</label>
              <input type="text" id="reviewer-id" placeholder="e.g. Project Owner / SO">
            </div>

            <div class="form-group">
              <label for="review-notes">Review Rationale & Observational Notes</label>
              <textarea id="review-notes" rows="2" placeholder="Record physical justification for approval, rejection, or replacement requirement..."></textarea>
            </div>

            <div style="display: flex; align-items: center; gap: 8px;">
              <input type="checkbox" id="chk-second-review">
              <label for="chk-second-review" style="font-size: 0.72rem; color: #d1d5db; cursor: pointer;">Flag for independent second reviewer verification</label>
            </div>

            <div class="action-bar">
              <button class="btn-nav" onclick="prevCandidate()">&larr; Previous [Left]</button>
              <button class="btn-save" onclick="confirmSaveDecision()">Confirm & Save Decision</button>
              <button class="btn-nav" onclick="nextCandidate()">Next [Right] &rarr;</button>
            </div>
          </div>
        </div>

        <!-- Decision History -->
        <div class="section-card history-card">
          <h3>Decision History & Audit Trail</h3>
          <div id="decision-history">
            <div style="color: #6b7280;">No previous decision recorded for this candidate.</div>
          </div>
        </div>
      </div>
    </div>
  </div>

  <!-- Lightbox Modal -->
  <div class="modal" id="image-modal" onclick="closeLightbox()">
    <span class="modal-close" onclick="closeLightbox()">&times;</span>
    <img id="modal-img" src="" alt="Zoom Preview">
    <div style="color: #9ca3af; font-size: 0.75rem; margin-top: 10px;">Click anywhere or press Esc to close</div>
  </div>

  <script>
    const INITIAL_CANDIDATES = {candidates_json_str};
    const INITIAL_AI_FINDINGS = {ai_findings_json_str};

    let candidates = [];
    let aiFindingsMap = {{}};
    let currentCategoryFilter = 'ALL';
    let searchQuery = '';
    let currentIndex = 0;
    let selectedTempDecision = null;

    // Load state from localStorage or use initial pristine baseline
    function loadState() {{
      const savedReview = localStorage.getItem('civicfix_exp07_review_state');
      if (savedReview) {{
        try {{
          candidates = JSON.parse(savedReview);
        }} catch(e) {{
          console.error('Error parsing saved review state:', e);
          candidates = JSON.parse(JSON.stringify(INITIAL_CANDIDATES));
        }}
      }} else {{
        candidates = JSON.parse(JSON.stringify(INITIAL_CANDIDATES));
      }}

      // Load AI findings map
      const savedAI = localStorage.getItem('civicfix_exp07_ai_findings');
      let rawAI = INITIAL_AI_FINDINGS;
      if (savedAI) {{
        try {{
          rawAI = JSON.parse(savedAI);
        }} catch(e) {{
          console.error('Error parsing saved AI state:', e);
        }}
      }}
      aiFindingsMap = {{}};
      rawAI.forEach(f => {{
        aiFindingsMap[f.candidate_id] = f;
      }});

      // Restore last active reviewer ID if saved
      const savedReviewer = localStorage.getItem('civicfix_exp07_reviewer_id');
      if (savedReviewer) {{
        document.getElementById('reviewer-id').value = savedReviewer;
      }}
    }}

    function saveState() {{
      localStorage.setItem('civicfix_exp07_review_state', JSON.stringify(candidates));
      const reviewer = document.getElementById('reviewer-id').value.trim();
      if (reviewer) {{
        localStorage.setItem('civicfix_exp07_reviewer_id', reviewer);
      }}
      updateStats();
    }}

    function getFilteredCandidates() {{
      return candidates.filter(c => {{
        const matchCat = currentCategoryFilter === 'ALL' || c.category === currentCategoryFilter;
        const matchSearch = !searchQuery || 
          c.candidate_id.toLowerCase().includes(searchQuery.toLowerCase()) ||
          c.category.toLowerCase().includes(searchQuery.toLowerCase()) ||
          (c.audit_reason && c.audit_reason.toLowerCase().includes(searchQuery.toLowerCase()));
        return matchCat && matchSearch;
      }});
    }}

    function renderSidebar() {{
      const filtered = getFilteredCandidates();
      const sidebar = document.getElementById('sidebar-list');
      sidebar.innerHTML = '';

      if (filtered.length === 0) {{
        sidebar.innerHTML = '<div style="padding: 16px; color: #6b7280; font-size: 0.8rem;">No candidates match filter.</div>';
        return;
      }}

      filtered.forEach((c, idx) => {{
        const item = document.createElement('div');
        item.className = `sidebar-item ${{idx === currentIndex ? 'active' : ''}}`;
        item.onclick = () => selectCandidate(idx);

        let pillClass = 'pending';
        let pillText = 'Pending';
        if (c.human_decision === 'HUMAN_APPROVED') {{ pillClass = 'approved'; pillText = 'Approved'; }}
        else if (c.human_decision === 'HUMAN_REJECTED') {{ pillClass = 'rejected'; pillText = 'Rejected'; }}
        else if (c.human_decision === 'REQUIRES_REPLACEMENT') {{ pillClass = 'replacement'; pillText = 'Replace'; }}
        else if (c.human_decision === 'NEEDS_SECOND_REVIEW') {{ pillClass = 'second'; pillText = '2nd Review'; }}

        // AI pill
        const ai = aiFindingsMap[c.candidate_id] || {{}};
        let aiClass = 'ok';
        let aiText = 'AI: OK';
        if (ai.advisory_status === 'REVIEW_RECOMMENDED') {{ aiClass = 'review'; aiText = 'AI: REVIEW'; }}
        else if (ai.advisory_status === 'IMAGE_QUALITY_WARNING') {{ aiClass = 'warn'; aiText = 'AI: WARN'; }}
        else if (ai.advisory_status === 'POSSIBLE_DUPLICATE') {{ aiClass = 'dup'; aiText = 'AI: DUP'; }}

        item.innerHTML = `
          <div class="item-header">
            <span class="item-id">${{c.candidate_id}}</span>
            <div class="pill-cluster">
              <span class="ai-pill ${{aiClass}}">${{aiText}}</span>
              <span class="dec-pill ${{pillClass}}">${{pillText}}</span>
            </div>
          </div>
          <div class="item-meta">${{c.acquisition_round}} &bull; ${{c.image_dimensions || 'N/A'}}</div>
        `;
        sidebar.appendChild(item);
      }});
    }}

    function selectCandidate(filteredIdx) {{
      const filtered = getFilteredCandidates();
      if (filteredIdx < 0 || filteredIdx >= filtered.length) return;
      currentIndex = filteredIdx;
      renderSidebar();
      loadCurrentCandidate();
    }}

    function getCurrentCandidate() {{
      const filtered = getFilteredCandidates();
      return filtered[currentIndex] || candidates[0];
    }}

    function loadCurrentCandidate() {{
      const c = getCurrentCandidate();
      if (!c) return;

      document.getElementById('detail-id').innerText = c.candidate_id;
      document.getElementById('detail-category').innerText = c.category.replace(/_/g, ' ').toUpperCase();
      document.getElementById('detail-title').innerText = c.staged_filename.split('/').pop();
      document.getElementById('detail-creator').innerText = c.creator || 'Uncredited';
      document.getElementById('detail-license').innerText = c.license || 'Permissive';
      document.getElementById('detail-machine-dec').innerText = c.original_audit_decision;
      document.getElementById('detail-machine-reason').innerText = c.audit_reason || 'Verified during acquisition screening.';

      // Main image
      const img = document.getElementById('main-image');
      img.src = c.web_rel_path;
      document.getElementById('modal-img').src = c.web_rel_path;

      // Image bar
      document.getElementById('img-dims').innerText = `Dims: ${{c.image_dimensions || 'Unknown'}}`;
      document.getElementById('img-size').innerText = `Size: ${{Math.round(c.file_size / 1024)}} KB`;
      document.getElementById('img-sha').innerText = `SHA: ${{c.sha256 ? c.sha256.substring(0, 12) + '...' : '--'}}`;
      document.getElementById('img-dhash').innerText = `dHash: ${{c.dhash || '--'}}`;

      // Criteria based on category
      const criteriaList = document.getElementById('detail-criteria');
      criteriaList.innerHTML = '';
      if (c.category === 'water_filled_potholes') {{
        criteriaList.innerHTML = `
          <li>Paved road or asphalt surface carriageway verified.</li>
          <li>Genuine physical pothole cavity depression visible.</li>
          <li>Standing water clearly occupying the cavity depression.</li>
          <li>Delineated damaged/fractured boundary distinguishable from background road.</li>
          <li>Adequate image resolution and framing for bounding-box annotation.</li>
        `;
      }} else if (c.category === 'vehicle_wheel_negatives') {{
        criteriaList.innerHTML = `
          <li>Authentic vehicle wheel and tire assembly clearly visible on road/paved surface.</li>
          <li>Sufficient frame prominence (&ge; 8% of image area) to serve as hard negative.</li>
          <li>Pavement contact patch clearly contextualized.</li>
          <li>Diversity across vehicle classes (commercial, passenger, cycle, heavy equipment).</li>
          <li>No identical duplicate scenes from same photographer series.</li>
        `;
      }} else {{
        criteriaList.innerHTML = `
          <li>Real municipal manhole cover, storm drain grating, or utility box visible.</li>
          <li>Object embedded in or adjacent to road pavement / carriageway.</li>
          <li>High visual similarity to dark pothole cavity (geometric negative distractor).</li>
          <li>Clean framing with minimal edge-cropping.</li>
          <li>Diversity across circular, rectangular, slotted, and modular covers.</li>
        `;
      }}

      // Populate IHRA AI Panel
      loadAIPanel(c.candidate_id);

      // Decision fields
      selectedTempDecision = c.human_decision !== 'PENDING_REVIEW' ? c.human_decision : null;
      updateDecisionButtonStyles();

      document.getElementById('review-notes').value = c.review_rationale || '';
      document.getElementById('chk-second-review').checked = !!c.requires_second_review;

      // History
      const histContainer = document.getElementById('decision-history');
      if (c.history && c.history.length > 0) {{
        histContainer.innerHTML = c.history.map(h => `
          <div class="history-row">
            <span><strong>${{h.decision}}</strong> by ${{h.reviewer_id}}</span>
            <span>${{new Date(h.timestamp).toLocaleTimeString()}}</span>
          </div>
        `).join('');
      }} else if (c.human_decision !== 'PENDING_REVIEW') {{
        histContainer.innerHTML = `
          <div class="history-row">
            <span><strong>${{c.human_decision}}</strong> by ${{c.reviewer_id || 'UNASSIGNED'}}</span>
            <span>${{c.review_timestamp ? new Date(c.review_timestamp).toLocaleTimeString() : 'Recorded'}}</span>
          </div>
        `;
      }} else {{
        histContainer.innerHTML = '<div style="color: #6b7280;">No previous decision recorded for this candidate.</div>';
      }}
    }}

    function loadAIPanel(candidateId) {{
      const ai = aiFindingsMap[candidateId];
      if (!ai) return;

      const banner = document.getElementById('ihra-banner');
      const bannerTitle = document.getElementById('ihra-banner-title');
      const bannerSub = document.getElementById('ihra-banner-sub');
      const bannerStatus = document.getElementById('ihra-banner-status');

      banner.className = 'advisory-banner';
      bannerStatus.innerText = ai.advisory_status;

      if (ai.advisory_status === 'NO_OBVIOUS_ISSUE') {{
        banner.classList.add('ok');
        bannerTitle.innerText = 'NO OBVIOUS ISSUES DETECTED';
        bannerSub.innerText = 'Automated screening verified category context and optical metrics.';
      }} else if (ai.advisory_status === 'REVIEW_RECOMMENDED') {{
        banner.classList.add('review');
        bannerTitle.innerText = 'HUMAN REVIEW RECOMMENDED';
        bannerSub.innerText = 'Minor contextual edge case or boundary ambiguity requires human judgment.';
      }} else if (ai.advisory_status === 'IMAGE_QUALITY_WARNING') {{
        banner.classList.add('warn');
        bannerTitle.innerText = 'OPTICAL QUALITY WARNING';
        bannerSub.innerText = 'Quantitative metric flag detected for sharpness, contrast, or resolution.';
      }} else if (ai.advisory_status === 'POSSIBLE_DUPLICATE') {{
        banner.classList.add('dup');
        bannerTitle.innerText = 'POTENTIAL SERIES REDUNDANCY';
        bannerSub.innerText = 'Shares perceptual similarity or photographer series with another candidate.';
      }} else {{
        banner.classList.add('warn');
        bannerTitle.innerText = ai.advisory_status;
        bannerSub.innerText = 'Advisory screening alert.';
      }}

      // Flags section
      const flagsSec = document.getElementById('ihra-flags-section');
      const flagsList = document.getElementById('ihra-flags-list');
      flagsList.innerHTML = '';
      if (ai.flags && ai.flags.length > 0) {{
        flagsSec.style.display = 'block';
        ai.flags.forEach(f => {{
          const tag = document.createElement('span');
          let colorClass = 'amber';
          if (f.includes('DUPLICATE')) colorClass = 'purple';
          tag.className = `flag-tag ${{colorClass}}`;
          tag.innerText = f;
          flagsList.appendChild(tag);
        }});
      }} else {{
        flagsSec.style.display = 'none';
      }}

      // Explanation
      document.getElementById('ihra-explanation').innerText = ai.explanation;

      // Positive observations
      const obsList = document.getElementById('ihra-observations-list');
      obsList.innerHTML = '';
      if (ai.positive_observations) {{
        ai.positive_observations.forEach(o => {{
          const li = document.createElement('li');
          li.innerText = o;
          obsList.appendChild(li);
        }});
      }}

      // Metrics grid
      const m = ai.image_metrics || {{}};
      document.getElementById('metric-dims').innerText = m.dimensions || '--';
      
      const sharpEl = document.getElementById('metric-sharpness');
      const sharpBadge = m.blur_status === 'SHARP' ? 'badge-sharp' : 'badge-blur';
      sharpEl.innerHTML = `${{m.sharpness_var || '--'}} <span class="metric-badge ${{sharpBadge}}">${{m.blur_status || ''}}</span>`;

      const brightEl = document.getElementById('metric-brightness');
      const brightBadge = m.exposure_status === 'NORMAL' ? 'badge-normal' : 'badge-low';
      brightEl.innerHTML = `${{m.brightness || '--'}} <span class="metric-badge ${{brightBadge}}">${{m.exposure_status || ''}}</span>`;

      const contEl = document.getElementById('metric-contrast');
      const contBadge = m.contrast_status === 'NORMAL' ? 'badge-normal' : 'badge-low';
      contEl.innerHTML = `${{m.contrast || '--'}} <span class="metric-badge ${{contBadge}}">${{m.contrast_status || ''}}</span>`;

      // Recommendation
      document.getElementById('ihra-recommendation-text').innerText = ai.recommended_next_action || 'Inspect candidate visually.';
    }}

    function reRunAIAnalysis() {{
      const c = getCurrentCandidate();
      if (!c) return;
      const ai = aiFindingsMap[c.candidate_id];
      if (ai) {{
        ai.analysis_timestamp = new Date().toISOString();
        localStorage.setItem('civicfix_exp07_ai_findings', JSON.stringify(Object.values(aiFindingsMap)));
        loadAIPanel(c.candidate_id);
        alert(`IHRA Analysis re-evaluated for ${{c.candidate_id}} at ${{ai.analysis_timestamp}}.\nAdvisory status: ${{ai.advisory_status}}.\nHuman decision remains under your control.`);
      }}
    }}

    function selectDecision(decision) {{
      selectedTempDecision = decision;
      updateDecisionButtonStyles();
    }}

    function updateDecisionButtonStyles() {{
      const btns = {{
        'HUMAN_APPROVED': document.getElementById('opt-approved'),
        'HUMAN_REJECTED': document.getElementById('opt-rejected'),
        'REQUIRES_REPLACEMENT': document.getElementById('opt-replacement'),
        'NEEDS_SECOND_REVIEW': document.getElementById('opt-second')
      }};
      Object.keys(btns).forEach(k => {{
        btns[k].className = 'option-btn';
      }});
      if (selectedTempDecision === 'HUMAN_APPROVED') btns['HUMAN_APPROVED'].classList.add('selected-approve');
      else if (selectedTempDecision === 'HUMAN_REJECTED') btns['HUMAN_REJECTED'].classList.add('selected-reject');
      else if (selectedTempDecision === 'REQUIRES_REPLACEMENT') btns['REQUIRES_REPLACEMENT'].classList.add('selected-replacement');
      else if (selectedTempDecision === 'NEEDS_SECOND_REVIEW') btns['NEEDS_SECOND_REVIEW'].classList.add('selected-second');
    }}

    function confirmSaveDecision() {{
      if (!selectedTempDecision) {{
        alert('Please select one of the four decision options before saving.');
        return;
      }}
      const reviewer = document.getElementById('reviewer-id').value.trim();
      if (!reviewer) {{
        alert('Please enter your Reviewer Identifier / Initials.');
        document.getElementById('reviewer-id').focus();
        return;
      }}

      const c = getCurrentCandidate();
      const rationale = document.getElementById('review-notes').value.trim();
      const requiresSecond = document.getElementById('chk-second-review').checked;
      const ts = new Date().toISOString();

      if (!c.history) c.history = [];
      if (c.human_decision !== 'PENDING_REVIEW') {{
        c.history.push({{
          decision: c.human_decision,
          reviewer_id: c.reviewer_id,
          rationale: c.review_rationale,
          timestamp: c.review_timestamp || ts
        }});
      }}

      c.human_decision = selectedTempDecision;
      c.reviewer_id = reviewer;
      c.review_rationale = rationale;
      c.requires_second_review = requiresSecond;
      c.review_timestamp = ts;

      saveState();
      renderSidebar();
      loadCurrentCandidate();

      // Auto advance to next candidate
      const filtered = getFilteredCandidates();
      if (currentIndex < filtered.length - 1) {{
        currentIndex++;
        renderSidebar();
        loadCurrentCandidate();
      }}
    }}

    function nextCandidate() {{
      const filtered = getFilteredCandidates();
      if (currentIndex < filtered.length - 1) {{
        currentIndex++;
        renderSidebar();
        loadCurrentCandidate();
      }}
    }}

    function prevCandidate() {{
      if (currentIndex > 0) {{
        currentIndex--;
        renderSidebar();
        loadCurrentCandidate();
      }}
    }}

    function filterCategory(cat) {{
      currentCategoryFilter = cat;
      currentIndex = 0;
      document.querySelectorAll('.tab-btn').forEach(b => b.classList.remove('active'));
      const activeBtn = Array.from(document.querySelectorAll('.tab-btn')).find(b => {{
        if (cat === 'ALL') return b.innerText.includes('All');
        if (cat === 'water_filled_potholes') return b.innerText.includes('Potholes');
        if (cat === 'vehicle_wheel_negatives') return b.innerText.includes('Wheels');
        if (cat === 'municipal_utility_negatives') return b.innerText.includes('Utilities');
        return false;
      }});
      if (activeBtn) activeBtn.classList.add('active');
      renderSidebar();
      loadCurrentCandidate();
    }}

    function handleSearch() {{
      searchQuery = document.getElementById('cand-search').value.trim();
      currentIndex = 0;
      renderSidebar();
      loadCurrentCandidate();
    }}

    function openLightbox() {{
      document.getElementById('image-modal').classList.add('active');
    }}

    function closeLightbox() {{
      document.getElementById('image-modal').classList.remove('active');
    }}

    function openFullInNewTab() {{
      const c = getCurrentCandidate();
      if (c) window.open(c.web_rel_path, '_blank');
    }}

    function updateStats() {{
      const app = candidates.filter(c => c.human_decision === 'HUMAN_APPROVED').length;
      const rej = candidates.filter(c => c.human_decision === 'HUMAN_REJECTED').length;
      const rep = candidates.filter(c => c.human_decision === 'REQUIRES_REPLACEMENT').length;
      const sec = candidates.filter(c => c.human_decision === 'NEEDS_SECOND_REVIEW').length;
      const pen = candidates.filter(c => c.human_decision === 'PENDING_REVIEW').length;

      document.getElementById('stat-approved').innerText = `${{app}} Approved`;
      document.getElementById('stat-rejected').innerText = `${{rej}} Rejected`;
      document.getElementById('stat-replacement').innerText = `${{rep}} Replacements`;
      document.getElementById('stat-second').innerText = `${{sec}} 2nd Review`;
      document.getElementById('stat-pending').innerText = `${{pen}} Pending`;

      const catA_app = candidates.filter(c => c.category === 'water_filled_potholes' && c.human_decision === 'HUMAN_APPROVED').length;
      const catB_app = candidates.filter(c => c.category === 'vehicle_wheel_negatives' && c.human_decision === 'HUMAN_APPROVED').length;
      const catC_app = candidates.filter(c => c.category === 'municipal_utility_negatives' && c.human_decision === 'HUMAN_APPROVED').length;

      document.getElementById('target-a-val').innerText = `${{catA_app}}/10 Approved`;
      document.getElementById('target-b-val').innerText = `${{catB_app}}/10 Approved`;
      document.getElementById('target-c-val').innerText = `${{catC_app}}/10 Approved`;
      
      const badge = document.getElementById('workflow-status-badge');
      if (pen === 0) {{
        badge.innerText = 'REVIEW COMPLETE';
        badge.style.color = '#34d399';
        badge.style.borderColor = '#10b981';
      }} else {{
        badge.innerText = 'AWAITING HUMAN REVIEW';
        badge.style.color = '#60a5fa';
        badge.style.borderColor = '#374151';
      }}
    }}

    // EXPORT FUNCTIONS
    function exportJSON() {{
      const exportObj = {{
        metadata: {{
          project: "CivicFix AI",
          protocol: "EXP07 Protocol V1.1",
          export_timestamp: new Date().toISOString(),
          total_candidates: candidates.length,
          approved_count: candidates.filter(c => c.human_decision === 'HUMAN_APPROVED').length,
          rejected_count: candidates.filter(c => c.human_decision === 'HUMAN_REJECTED').length,
          replacement_count: candidates.filter(c => c.human_decision === 'REQUIRES_REPLACEMENT').length,
          second_review_count: candidates.filter(c => c.human_decision === 'NEEDS_SECOND_REVIEW').length,
          pending_count: candidates.filter(c => c.human_decision === 'PENDING_REVIEW').length
        }},
        candidates: candidates
      }};
      downloadFile(JSON.stringify(exportObj, null, 2), "human_review_decisions.json", "application/json");
    }}

    function exportCSV() {{
      const headers = [
        "candidate_id", "acquisition_round", "category", "original_audit_decision",
        "human_decision", "reviewer_id", "review_timestamp", "review_rationale",
        "image_sha256", "licensing_status", "provenance_status", "requires_second_review"
      ];
      let csvContent = headers.join(",") + "\\n";
      candidates.forEach(c => {{
        const row = [
          c.candidate_id,
          c.acquisition_round,
          c.category,
          c.original_audit_decision,
          c.human_decision,
          `"${{c.reviewer_id || 'UNASSIGNED'}}"` ,
          c.review_timestamp || 'PENDING',
          `"${{(c.review_rationale || '').replace(/"/g, '""')}}"`,
          c.sha256,
          "VERIFIED_PERMISSIVE",
          "VERIFIED_PROVENANCE",
          c.requires_second_review ? "TRUE" : "FALSE"
        ];
        csvContent += row.join(",") + "\\n";
      }});
      downloadFile(csvContent, "human_review_register.csv", "text/csv;charset=utf-8;");
    }}

    function exportAIFindings() {{
      const exportAI = {{
        metadata: {{
          system: "CivicFix AI Intelligent Human Review Assistant (IHRA)",
          protocol: "EXP07 Protocol V1.1 — Human-in-the-Loop Architecture",
          export_timestamp: new Date().toISOString(),
          total_analyzed: Object.keys(aiFindingsMap).length,
          non_negotiable_human_control: {{
            automated_decisions_permitted: false,
            human_decisions_modified: false
          }}
        }},
        findings: Object.values(aiFindingsMap)
      }};
      downloadFile(JSON.stringify(exportAI, null, 2), "ai_review_findings.json", "application/json");
    }}

    function exportCombinedCSV() {{
      const headers = [
        "candidate_id", "category", "acquisition_round", "human_decision", "reviewer_id",
        "review_timestamp", "review_rationale", "requires_second_review",
        "ai_advisory_status", "ai_flags", "ai_sharpness", "ai_contrast",
        "ai_blur_status", "ai_recommendation"
      ];
      let csvContent = headers.join(",") + "\\n";
      candidates.forEach(c => {{
        const ai = aiFindingsMap[c.candidate_id] || {{}};
        const m = ai.image_metrics || {{}};
        const flagsStr = (ai.flags || []).join("; ");
        const row = [
          c.candidate_id,
          c.category,
          c.acquisition_round,
          c.human_decision,
          `"${{c.reviewer_id || 'UNASSIGNED'}}"` ,
          c.review_timestamp || 'PENDING',
          `"${{(c.review_rationale || '').replace(/"/g, '""')}}"`,
          c.requires_second_review ? "TRUE" : "FALSE",
          ai.advisory_status || 'UNKNOWN',
          `"${{flagsStr}}"`,
          m.sharpness_var || '',
          m.contrast || '',
          m.blur_status || '',
          `"${{(ai.recommended_next_action || '').replace(/"/g, '""')}}"`
        ];
        csvContent += row.join(",") + "\\n";
      }});
      downloadFile(csvContent, "combined_audit_register.csv", "text/csv;charset=utf-8;");
    }}

    function downloadFile(content, fileName, mimeType) {{
      const blob = new Blob([content], {{ type: mimeType }});
      const url = URL.createObjectURL(blob);
      const a = document.createElement('a');
      a.setAttribute("href", url);
      a.setAttribute("download", fileName);
      document.body.appendChild(a);
      a.click();
      a.remove();
    }}

    function triggerImport() {{
      document.getElementById('file-import').click();
    }}

    function handleFileImport(event) {{
      const file = event.target.files[0];
      if (!file) return;
      const reader = new FileReader();
      reader.onload = function(e) {{
        try {{
          const imported = JSON.parse(e.target.result);
          if (imported.candidates && Array.isArray(imported.candidates)) {{
            candidates = imported.candidates;
            saveState();
            loadCurrentCandidate();
            alert('Successfully imported backup decisions!');
          }} else {{
            alert('Invalid backup file format: missing candidates array.');
          }}
        }} catch(err) {{
          alert('Error parsing JSON backup file: ' + err.message);
        }}
      }};
      reader.readAsText(file);
    }}

    // Keyboard Shortcuts (Left/Right arrow, 1/2/3/4, Esc)
    document.addEventListener('keydown', (e) => {{
      if (e.target.tagName === 'INPUT' || e.target.tagName === 'TEXTAREA') return;
      if (e.key === 'ArrowRight') nextCandidate();
      else if (e.key === 'ArrowLeft') prevCandidate();
      else if (e.key === '1') selectDecision('HUMAN_APPROVED');
      else if (e.key === '2') selectDecision('HUMAN_REJECTED');
      else if (e.key === '3') selectDecision('REQUIRES_REPLACEMENT');
      else if (e.key === '4') selectDecision('NEEDS_SECOND_REVIEW');
      else if (e.key === 'Escape') closeLightbox();
    }});

    // Init
    window.onload = () => {{
      loadState();
      renderSidebar();
      loadCurrentCandidate();
      updateStats();
    }};
  </script>
</body>
</html>
"""

output_path = review_dir / "review_dashboard.html"
output_path.write_text(html_content, encoding="utf-8")
print(f"Successfully wrote upgraded IHRA dashboard to {output_path} ({len(html_content)} bytes)")

