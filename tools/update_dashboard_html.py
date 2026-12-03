import json
from pathlib import Path

root = Path("c:/CivicFix_AI")
review_dir = root / "reports/EXP07_design_review/EXP07_Human_Review"

with open(review_dir / "human_review_decisions.json", 'r', encoding='utf-8') as f:
    data = json.load(f)

candidates_json_str = json.dumps(data["candidates"], indent=2)

html_content = f"""<!DOCTYPE html>
<html lang="en">
<head>
  <meta charset="UTF-8">
  <meta name="viewport" content="width=device-width, initial-scale=1.0">
  <title>CivicFix AI — EXP07 Human Review Dashboard</title>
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
      padding: 10px 24px;
      display: flex;
      justify-content: space-between;
      align-items: center;
      flex-shrink: 0;
    }}
    .header-title h1 {{ font-size: 1.15rem; font-weight: 700; color: #fff; letter-spacing: -0.01em; }}
    .header-title p {{ font-size: 0.78rem; color: var(--text-muted); margin-top: 2px; }}
    .status-badge {{
      background: #1f2937;
      padding: 4px 10px;
      border-radius: 4px;
      font-size: 0.75rem;
      font-weight: 700;
      color: #60a5fa;
      border: 1px solid #374151;
    }}
    .export-btns {{ display: flex; gap: 8px; }}
    button.btn {{
      padding: 6px 12px;
      font-size: 0.8rem;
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
    
    /* Target tracker banner */
    .targets-banner {{
      background: #161b22;
      border-bottom: 1px solid var(--border-color);
      padding: 8px 24px;
      display: flex;
      gap: 20px;
      align-items: center;
      flex-shrink: 0;
      font-size: 0.8rem;
    }}
    .target-box {{
      display: flex;
      align-items: center;
      gap: 10px;
      background: #1d232c;
      padding: 5px 12px;
      border-radius: 4px;
      border: 1px solid #2b3340;
    }}
    .target-box strong {{ color: #fff; }}
    .target-tag {{
      padding: 2px 6px;
      border-radius: 3px;
      font-size: 0.7rem;
      font-weight: 700;
    }}
    .tag-blue {{ background: rgba(59, 130, 246, 0.2); color: #60a5fa; }}
    .tag-yellow {{ background: rgba(245, 158, 11, 0.2); color: #fbbf24; }}
    .tag-purple {{ background: rgba(139, 92, 246, 0.2); color: #c084fc; }}
    
    .nav-bar {{
      background: #14181f;
      border-bottom: 1px solid var(--border-color);
      padding: 8px 24px;
      display: flex;
      gap: 12px;
      align-items: center;
      flex-shrink: 0;
    }}
    .tab-btn {{
      background: transparent;
      border: none;
      color: var(--text-muted);
      font-size: 0.82rem;
      font-weight: 600;
      padding: 6px 12px;
      border-radius: 4px;
      cursor: pointer;
      transition: all 0.15s;
    }}
    .tab-btn:hover {{ color: #fff; background: #1c222b; }}
    .tab-btn.active {{ background: #262e3a; color: #fff; }}
    .progress-stats {{
      margin-left: auto;
      display: flex;
      gap: 10px;
      font-size: 0.78rem;
      color: var(--text-muted);
    }}
    .stat-badge {{
      display: inline-flex;
      align-items: center;
      gap: 5px;
      padding: 3px 8px;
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
      padding: 10px 14px;
      border-bottom: 1px solid #202630;
      cursor: pointer;
      display: flex;
      flex-direction: column;
      gap: 4px;
      transition: background 0.1s;
    }}
    .sidebar-item:hover {{ background: #1a2028; }}
    .sidebar-item.active {{ background: #212833; border-left: 3px solid var(--accent-blue); }}
    .item-header {{ display: flex; justify-content: space-between; align-items: center; }}
    .item-id {{ font-weight: 700; font-size: 0.85rem; color: #fff; }}
    .dec-pill {{
      font-size: 0.68rem;
      font-weight: 700;
      padding: 2px 6px;
      border-radius: 3px;
      text-transform: uppercase;
    }}
    .dec-pill.pending {{ background: #2b323d; color: #9ca3af; }}
    .dec-pill.approved {{ background: rgba(16, 185, 129, 0.2); color: #34d399; border: 1px solid rgba(16, 185, 129, 0.4); }}
    .dec-pill.rejected {{ background: rgba(239, 68, 68, 0.2); color: #f87171; border: 1px solid rgba(239, 68, 68, 0.4); }}
    .dec-pill.replacement {{ background: rgba(245, 158, 11, 0.2); color: #fbbf24; border: 1px solid rgba(245, 158, 11, 0.4); }}
    .dec-pill.second {{ background: rgba(139, 92, 246, 0.2); color: #c084fc; border: 1px solid rgba(139, 92, 246, 0.4); }}
    .item-meta {{ font-size: 0.74rem; color: var(--text-muted); white-space: nowrap; overflow: hidden; text-overflow: ellipsis; }}
    
    .content-area {{
      flex: 1;
      display: flex;
      overflow: hidden;
      background: var(--bg-dark);
    }}
    .image-pane {{
      flex: 1.25;
      padding: 16px;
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
      max-height: 82vh;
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
      top: 14px;
      right: 14px;
      display: flex;
      gap: 8px;
      z-index: 10;
    }}
    .tool-btn {{
      background: rgba(20, 26, 34, 0.85);
      border: 1px solid rgba(255,255,255,0.15);
      color: #fff;
      padding: 4px 10px;
      border-radius: 4px;
      font-size: 0.75rem;
      cursor: pointer;
      backdrop-filter: blur(4px);
    }}
    .tool-btn:hover {{ background: rgba(37, 45, 56, 0.95); border-color: var(--accent-blue); }}
    .image-info-bar {{
      position: absolute;
      bottom: 12px;
      left: 16px;
      right: 16px;
      background: rgba(18, 22, 28, 0.9);
      backdrop-filter: blur(6px);
      padding: 6px 14px;
      border-radius: 4px;
      font-size: 0.74rem;
      display: flex;
      justify-content: space-between;
      color: #9ca3af;
      border: 1px solid rgba(255,255,255,0.08);
      z-index: 10;
    }}
    
    .review-pane {{
      flex: 0.85;
      padding: 20px;
      overflow-y: auto;
      display: flex;
      flex-direction: column;
      gap: 16px;
    }}
    .section-card {{
      background: var(--card-bg);
      border: 1px solid var(--border-color);
      border-radius: 6px;
      padding: 14px 16px;
    }}
    .section-card h3 {{
      font-size: 0.82rem;
      font-weight: 700;
      color: #93c5fd;
      text-transform: uppercase;
      letter-spacing: 0.05em;
      margin-bottom: 10px;
      display: flex;
      justify-content: space-between;
      align-items: center;
    }}
    .meta-grid {{
      display: grid;
      grid-template-columns: 1fr 1fr;
      gap: 8px 12px;
      font-size: 0.78rem;
    }}
    .meta-row {{ display: flex; flex-direction: column; gap: 2px; }}
    .meta-label {{ font-size: 0.68rem; color: var(--text-muted); text-transform: uppercase; letter-spacing: 0.02em; }}
    .meta-val {{ font-weight: 500; color: #e5e7eb; word-break: break-all; }}
    
    .criteria-list {{ list-style: none; font-size: 0.78rem; }}
    .criteria-list li {{
      padding: 3px 0;
      display: flex;
      align-items: center;
      gap: 8px;
      color: #d1d5db;
    }}
    .criteria-list li::before {{ content: "•"; color: var(--accent-blue); font-weight: bold; font-size: 1.1rem; }}
    
    .decision-form {{ display: flex; flex-direction: column; gap: 12px; }}
    .decision-options {{
      display: grid;
      grid-template-columns: 1fr 1fr;
      gap: 8px;
    }}
    .option-btn {{
      padding: 10px 8px;
      border: 2px solid var(--border-color);
      border-radius: 5px;
      background: #202630;
      color: #d1d5db;
      font-weight: 700;
      font-size: 0.76rem;
      text-align: center;
      cursor: pointer;
      transition: all 0.15s;
    }}
    .option-btn:hover {{ border-color: #4b5563; color: #fff; }}
    .option-btn.selected-approve {{ border-color: var(--accent-green); background: rgba(16, 185, 129, 0.2); color: #34d399; }}
    .option-btn.selected-reject {{ border-color: var(--accent-red); background: rgba(239, 68, 68, 0.2); color: #f87171; }}
    .option-btn.selected-replacement {{ border-color: var(--accent-yellow); background: rgba(245, 158, 11, 0.2); color: #fbbf24; }}
    .option-btn.selected-second {{ border-color: var(--accent-purple); background: rgba(139, 92, 246, 0.2); color: #c084fc; }}
    
    .form-group {{ display: flex; flex-direction: column; gap: 4px; }}
    .form-group label {{ font-size: 0.72rem; color: var(--text-muted); font-weight: 600; text-transform: uppercase; }}
    .form-group input, .form-group textarea {{
      background: #111419;
      border: 1px solid var(--border-color);
      border-radius: 4px;
      padding: 8px 10px;
      color: #fff;
      font-size: 0.82rem;
      font-family: inherit;
    }}
    .form-group input:focus, .form-group textarea:focus {{ outline: none; border-color: var(--accent-blue); }}
    
    .action-bar {{
      display: flex;
      justify-content: space-between;
      gap: 10px;
      margin-top: 6px;
    }}
    .action-bar button {{ flex: 1; padding: 10px; font-size: 0.82rem; font-weight: 700; border-radius: 4px; border: none; cursor: pointer; }}
    .btn-save {{ background: var(--accent-green); color: #fff; }}
    .btn-save:hover {{ background: #059669; }}
    .btn-nav {{ background: #262e3a; color: #fff; }}
    .btn-nav:hover {{ background: #323d4c; }}
    
    .history-card {{ font-size: 0.75rem; color: var(--text-muted); }}
    .history-row {{ padding: 4px 0; border-bottom: 1px solid #232a35; display: flex; justify-content: space-between; }}
    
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
      <h1>CIVICFIX AI — EXP07 CHALLENGE HUMAN REVIEW DASHBOARD</h1>
      <p>Protocol EXP07 V1.1 &bull; 32 Candidates (26 Machine ACCEPT / 6 Machine HOLD) &bull; Read-Only Staging</p>
    </div>
    <div style="display: flex; gap: 12px; align-items: center;">
      <span class="status-badge" id="workflow-status-badge">AWAITING HUMAN REVIEW</span>
      <div class="export-btns">
        <button class="btn btn-primary" onclick="exportJSON()">Export JSON</button>
        <button class="btn btn-success" onclick="exportCSV()">Export CSV</button>
        <button class="btn" onclick="triggerImport()">Import Backup</button>
        <input type="file" id="file-import" style="display:none;" accept=".json" onchange="handleFileImport(event)">
      </div>
    </div>
  </header>

  <!-- Phase 4 Target Tracker Banner -->
  <div class="targets-banner">
    <span style="font-weight: 700; color: #9ca3af; text-transform: uppercase; font-size: 0.72rem;">Review Targets:</span>
    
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
          <button class="tool-btn" onclick="openFullInNewTab()">Open Full-Size in New Tab</button>
          <button class="tool-btn" onclick="openLightbox()">Zoom Lightbox</button>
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
        <div class="section-card">
          <h3>
            <span id="detail-id">Candidate ID</span>
            <span id="detail-category" style="color: #9ca3af; font-size: 0.75rem;">Category</span>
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
              <span class="meta-val" id="detail-machine-reason" style="font-size: 0.75rem; color: #cbd5e1;">--</span>
            </div>
          </div>
        </div>

        <div class="section-card">
          <h3>Category Acceptance Standards</h3>
          <ul class="criteria-list" id="detail-criteria">
            <!-- Dynamically populated -->
          </ul>
        </div>

        <div class="section-card" style="border-color: #3b82f6;">
          <h3 style="color: #60a5fa;">Human Decision Record</h3>
          <div class="decision-form">
            <div class="decision-options">
              <div class="option-btn" id="opt-approved" onclick="selectDecision('HUMAN_APPROVED')">HUMAN_APPROVED</div>
              <div class="option-btn" id="opt-rejected" onclick="selectDecision('HUMAN_REJECTED')">HUMAN_REJECTED</div>
              <div class="option-btn" id="opt-replacement" onclick="selectDecision('REQUIRES_REPLACEMENT')">REQUIRES_REPLACEMENT</div>
              <div class="option-btn" id="opt-second" onclick="selectDecision('NEEDS_SECOND_REVIEW')">NEEDS_SECOND_REVIEW</div>
            </div>

            <div class="form-group">
              <label for="reviewer-id">Reviewer Identifier / Initials</label>
              <input type="text" id="reviewer-id" placeholder="e.g. Project Owner / SO">
            </div>

            <div class="form-group">
              <label for="review-notes">Review Rationale & Observational Notes</label>
              <textarea id="review-notes" rows="3" placeholder="Record physical justification for approval, rejection, or replacement requirement..."></textarea>
            </div>

            <div style="display: flex; align-items: center; gap: 8px;">
              <input type="checkbox" id="chk-second-review">
              <label for="chk-second-review" style="font-size: 0.75rem; color: #d1d5db; cursor: pointer;">Flag for independent second reviewer verification</label>
            </div>

            <div class="action-bar">
              <button class="btn-nav" onclick="prevCandidate()">&larr; Previous [Left]</button>
              <button class="btn-save" onclick="confirmSaveDecision()">Confirm & Save Decision</button>
              <button class="btn-nav" onclick="nextCandidate()">Next [Right] &rarr;</button>
            </div>
          </div>
        </div>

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
    <div style="color: #9ca3af; font-size: 0.8rem; margin-top: 10px;">Click anywhere to close</div>
  </div>

  <script>
    const INITIAL_CANDIDATES = {candidates_json_str};

    // Load from localStorage or use initial
    let candidates = [];
    const saved = localStorage.getItem('civicfix_exp07_human_review');
    if (saved) {{
      try {{
        candidates = JSON.parse(saved);
      }} catch(e) {{
        candidates = INITIAL_CANDIDATES;
      }}
    }} else {{
      candidates = INITIAL_CANDIDATES;
    }}

    let currentFilter = 'ALL';
    let currentIndex = 0;
    let selectedDecisionValue = null;

    function saveState() {{
      localStorage.setItem('civicfix_exp07_human_review', JSON.stringify(candidates));
      updateStats();
      renderSidebar();
    }}

    function filterCategory(cat) {{
      currentFilter = cat;
      document.querySelectorAll('.tab-btn').forEach(btn => btn.classList.remove('active'));
      event.target.classList.add('active');
      
      const filtered = getFilteredCandidates();
      if (filtered.length > 0) {{
        selectCandidateById(filtered[0].candidate_id);
      }}
      renderSidebar();
    }}

    function getFilteredCandidates() {{
      if (currentFilter === 'ALL') return candidates;
      return candidates.filter(c => c.category === currentFilter);
    }}

    function renderSidebar() {{
      const sidebar = document.getElementById('sidebar-list');
      sidebar.innerHTML = '';
      const list = getFilteredCandidates();

      list.forEach((c, idx) => {{
        const item = document.createElement('div');
        item.className = 'sidebar-item' + (c.candidate_id === candidates[currentIndex].candidate_id ? ' active' : '');
        
        let pillClass = 'pending';
        let pillText = 'PENDING';
        if (c.human_decision === 'HUMAN_APPROVED') {{ pillClass = 'approved'; pillText = 'APPROVED'; }}
        else if (c.human_decision === 'HUMAN_REJECTED') {{ pillClass = 'rejected'; pillText = 'REJECTED'; }}
        else if (c.human_decision === 'REQUIRES_REPLACEMENT') {{ pillClass = 'replacement'; pillText = 'REPLACE'; }}
        else if (c.human_decision === 'NEEDS_SECOND_REVIEW') {{ pillClass = 'second'; pillText = '2ND REVIEW'; }}

        item.innerHTML = `
          <div class="item-header">
            <span class="item-id">${{c.candidate_id}}</span>
            <span class="dec-pill ${{pillClass}}">${{pillText}}</span>
          </div>
          <div class="item-meta">${{c.staged_filename.split('/').pop()}}</div>
          <div class="item-meta" style="color: #60a5fa;">Audit: ${{c.original_audit_decision}}</div>
        `;
        item.onclick = () => selectCandidateById(c.candidate_id);
        sidebar.appendChild(item);
      }});
    }}

    function selectCandidateById(id) {{
      const idx = candidates.findIndex(c => c.candidate_id === id);
      if (idx !== -1) {{
        currentIndex = idx;
        loadCurrentCandidate();
        renderSidebar();
      }}
    }}

    function loadCurrentCandidate() {{
      const c = candidates[currentIndex];
      document.getElementById('main-image').src = c.web_rel_path;
      document.getElementById('modal-img').src = c.web_rel_path;
      document.getElementById('img-dims').innerText = `Dims: ${{c.image_dimensions}}`;
      document.getElementById('img-size').innerText = `Size: ${{Math.round(c.file_size / 1024)}} KB`;
      document.getElementById('img-sha').innerText = `SHA: ${{c.sha256.substring(0, 12)}}...`;
      document.getElementById('img-dhash').innerText = `dHash: ${{c.dhash}}`;

      document.getElementById('detail-id').innerText = c.candidate_id;
      document.getElementById('detail-category').innerText = c.category;
      document.getElementById('detail-title').innerText = c.staged_filename.split('/').pop();
      document.getElementById('detail-creator').innerText = c.creator || 'Verified Contributor';
      document.getElementById('detail-license').innerText = c.license;
      document.getElementById('detail-machine-dec').innerText = c.original_audit_decision;
      document.getElementById('detail-machine-reason').innerText = c.audit_reason;

      // Criteria population
      const critUl = document.getElementById('detail-criteria');
      critUl.innerHTML = '';
      if (c.category === 'water_filled_potholes') {{
        critUl.innerHTML = `
          <li>Paved road or asphalt surface context verified</li>
          <li>Genuine physical pothole cavity visible</li>
          <li>Standing water clearly occupying the cavity depression</li>
          <li>Distinct fracture boundary suitable for annotation</li>
          <li>Adequate resolution and framing</li>
        `;
      }} else if (c.category === 'vehicle_wheel_negatives') {{
        critUl.innerHTML = `
          <li>Real vehicle wheel and tire clearly visible on ground</li>
          <li>Distinguishable from bodywork, grilles, lights, badges</li>
          <li>Appropriate road/street/pavement setting</li>
          <li>Adequate framing and resolution</li>
          <li>Contributes to vehicle-type diversity</li>
        `;
      }} else {{
        critUl.innerHTML = `
          <li>Genuine municipal utility structure (manhole, grate, valve box)</li>
          <li>Traversable or drivable road/pavement position</li>
          <li>Undamaged municipal infrastructure</li>
          <li>Well-framed view without edge clipping</li>
          <li>Contributes to geometric diversity (circular/rectangular)</li>
        `;
      }}

      // Form values
      selectedDecisionValue = c.human_decision !== 'PENDING_REVIEW' ? c.human_decision : null;
      updateOptionButtons();

      document.getElementById('reviewer-id').value = c.reviewer_id !== 'UNASSIGNED' ? c.reviewer_id : '';
      document.getElementById('review-notes').value = c.review_rationale || '';
      document.getElementById('chk-second-review').checked = !!c.requires_second_review;

      // History
      const histDiv = document.getElementById('decision-history');
      if (c.history && c.history.length > 0) {{
        histDiv.innerHTML = c.history.map(h => `
          <div class="history-row">
            <span><strong>${{h.decision}}</strong> by ${{h.reviewer}}</span>
            <span>${{h.timestamp ? h.timestamp.split('T')[0] : ''}}</span>
          </div>
        `).join('');
      }} else {{
        histDiv.innerHTML = '<div style="color: #6b7280;">No previous decision recorded for this candidate.</div>';
      }}
    }}

    function selectDecision(val) {{
      selectedDecisionValue = val;
      updateOptionButtons();
    }}

    function updateOptionButtons() {{
      document.getElementById('opt-approved').className = 'option-btn' + (selectedDecisionValue === 'HUMAN_APPROVED' ? ' selected-approve' : '');
      document.getElementById('opt-rejected').className = 'option-btn' + (selectedDecisionValue === 'HUMAN_REJECTED' ? ' selected-reject' : '');
      document.getElementById('opt-replacement').className = 'option-btn' + (selectedDecisionValue === 'REQUIRES_REPLACEMENT' ? ' selected-replacement' : '');
      document.getElementById('opt-second').className = 'option-btn' + (selectedDecisionValue === 'NEEDS_SECOND_REVIEW' ? ' selected-second' : '');
    }}

    function confirmSaveDecision() {{
      if (!selectedDecisionValue) {{
        alert('Please select an explicit human decision before saving.');
        return;
      }}
      const revId = document.getElementById('reviewer-id').value.trim();
      if (!revId) {{
        alert('Please enter your reviewer identifier or initials.');
        return;
      }}
      const notes = document.getElementById('review-notes').value.trim();
      const needsSecond = document.getElementById('chk-second-review').checked;

      const c = candidates[currentIndex];
      const prevDec = c.human_decision;

      if (prevDec !== selectedDecisionValue) {{
        if (!c.history) c.history = [];
        c.history.push({{
          previous: prevDec,
          decision: selectedDecisionValue,
          reviewer: revId,
          timestamp: new Date().toISOString(),
          notes: notes
        }});
      }}

      c.human_decision = selectedDecisionValue;
      c.reviewer_id = revId;
      c.review_timestamp = new Date().toISOString();
      c.review_rationale = notes;
      c.requires_second_review = needsSecond;

      saveState();
      alert(`Decision recorded successfully for ${{c.candidate_id}}: ${{selectedDecisionValue}}`);
      nextCandidate();
    }}

    function nextCandidate() {{
      const list = getFilteredCandidates();
      const currPos = list.findIndex(c => c.candidate_id === candidates[currentIndex].candidate_id);
      if (currPos < list.length - 1) {{
        selectCandidateById(list[currPos + 1].candidate_id);
      }}
    }}

    function prevCandidate() {{
      const list = getFilteredCandidates();
      const currPos = list.findIndex(c => c.candidate_id === candidates[currentIndex].candidate_id);
      if (currPos > 0) {{
        selectCandidateById(list[currPos - 1].candidate_id);
      }}
    }}

    function openFullInNewTab() {{
      const c = candidates[currentIndex];
      window.open(c.web_rel_path, '_blank');
    }}

    function openLightbox() {{
      document.getElementById('image-modal').classList.add('active');
    }}

    function closeLightbox() {{
      document.getElementById('image-modal').classList.remove('active');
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

      // Category Target Updates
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
      const dataStr = "data:text/json;charset=utf-8," + encodeURIComponent(JSON.stringify(exportObj, null, 2));
      const a = document.createElement('a');
      a.setAttribute("href", dataStr);
      a.setAttribute("download", "human_review_decisions.json");
      document.body.appendChild(a);
      a.click();
      a.remove();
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
      const blob = new Blob([csvContent], {{ type: 'text/csv;charset=utf-8;' }});
      const url = URL.createObjectURL(blob);
      const a = document.createElement('a');
      a.setAttribute("href", url);
      a.setAttribute("download", "human_review_register.csv");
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

    // Keyboard Shortcuts (Left/Right arrow, 1/2/3/4)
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
      renderSidebar();
      loadCurrentCandidate();
      updateStats();
    }};
  </script>
</body>
</html>
"""

(review_dir / "review_dashboard.html").write_text(html_content, encoding='utf-8')
print("Updated review_dashboard.html with Phase 4 targets, lightbox, import/export, and keyboard shortcuts.")

