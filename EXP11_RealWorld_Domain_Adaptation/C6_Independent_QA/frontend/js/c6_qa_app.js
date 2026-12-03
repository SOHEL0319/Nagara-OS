/**
 * CIVICFIX AI — EXP11 PHASE 9.2.1-C6
 * MAIN INDEPENDENT QA APPLICATION CONTROLLER
 */

class CivicFixQAApp {
  constructor() {
    this.tasks = [];
    this.currentTaskId = 1;
    this.currentTask = null;
    this.selectedBoxId = null;
    this.activeReviewer = null;

    // Filters
    this.filterQueue = 'ALL';
    this.filterStatus = 'ALL';
    this.searchQuery = '';

    // Initialize Canvas & Shortcuts
    const canvasEl = document.getElementById('annotationCanvas');
    this.canvas = new QAAnnotationCanvas(canvasEl, {
      onBoxSelected: (box) => this.handleBoxSelected(box),
      onBoxDrawn: (coords) => this.handleBoxDrawn(coords),
      onCoordsUpdate: (coords) => this.updateStatusBarCoords(coords),
      onZoomChange: (scale) => this.updateStatusBarZoom(scale),
    });

    this.shortcuts = new QAShortcutsManager(this);

    this.bindDomEvents();
    this.initApp();
  }

  async initApp() {
    try {
      await this.refreshDashboard();
      await this.loadTaskList();
      if (this.tasks.length > 0) {
        await this.loadTask(this.tasks[0].task_id);
      }
    } catch (err) {
      this.showToast(err.message, 'error');
    }
  }

  // --- API & State Updates ---

  async refreshDashboard() {
    const dash = await API.getDashboard();
    this.activeReviewer = dash.active_reviewer;

    // Update Header Reviewer Badge
    const badgeEl = document.getElementById('reviewerBadge');
    const badgeText = document.getElementById('reviewerBadgeText');
    if (dash.is_reviewer_assigned && this.activeReviewer) {
      badgeEl.classList.add('assigned');
      badgeText.textContent = `Reviewer: ${this.activeReviewer.full_name}`;
    } else {
      badgeEl.classList.remove('assigned');
      badgeText.textContent = 'REVIEWER NOT ASSIGNED';
    }

    // Update Progress
    const progressFill = document.getElementById('progressBarFill');
    const progressText = document.getElementById('progressText');
    const taskRatioText = document.getElementById('taskRatioText');

    progressFill.style.width = `${dash.task_progress_pct}%`;
    progressText.textContent = `${dash.task_progress_pct}%`;
    taskRatioText.textContent = `${dash.reviewed_tasks}/${dash.baseline_tasks} Tasks (${dash.reviewed_boxes}/${dash.baseline_boxes} Boxes)`;
  }

  async loadTaskList() {
    const params = {};
    if (this.filterQueue !== 'ALL') params.queue = this.filterQueue;
    if (this.filterStatus !== 'ALL') params.status = this.filterStatus;
    if (this.searchQuery.trim()) params.search = this.searchQuery.trim();

    this.tasks = await API.getTasks(params);
    this.renderTaskList();
  }

  async loadTask(taskId) {
    try {
      this.currentTaskId = taskId;
      const detail = await API.getTaskDetail(taskId);
      this.currentTask = detail;

      // Update Canvas
      this.canvas.loadImage(detail.image_url, detail.image_width, detail.image_height);
      this.canvas.setBoxes(detail.boxes, detail.missed_findings);

      // Select first box by default if available
      if (detail.boxes.length > 0) {
        this.selectedBoxId = detail.boxes[0].box_id;
        this.canvas.setSelectedBox(this.selectedBoxId);
      } else {
        this.selectedBoxId = null;
      }

      this.renderInspector();
      this.renderTaskList(); // Update active card highlight
      this.updateNavigationControls();
    } catch (err) {
      this.showToast(`Error loading task ${taskId}: ${err.message}`, 'error');
    }
  }

  // --- Rendering UI ---

  renderTaskList() {
    const listContainer = document.getElementById('taskList');
    listContainer.innerHTML = '';

    if (this.tasks.length === 0) {
      listContainer.innerHTML = '<div style="padding: 16px; color: var(--text-muted); text-align: center;">No tasks match filters</div>';
      return;
    }

    this.tasks.forEach((t) => {
      const card = document.createElement('div');
      card.className = `task-card ${t.task_id === this.currentTaskId ? 'active' : ''}`;
      card.onclick = () => this.loadTask(t.task_id);

      const statusClass = t.status.toLowerCase();

      card.innerHTML = `
        <div class="task-card-header">
          <span class="task-card-id">#${t.task_id}</span>
          <span class="task-card-queue">${t.queue}</span>
        </div>
        <div class="task-card-candidate" title="${t.candidate_id}">${t.candidate_id}</div>
        <div class="task-card-footer">
          <span class="badge-boxes">${t.reviewed_box_count}/${t.box_count} Boxes</span>
          <span class="status-badge ${statusClass}">${t.status}</span>
        </div>
      `;
      listContainer.appendChild(card);
    });
  }

  renderInspector() {
    if (!this.currentTask) return;
    const t = this.currentTask;

    // Header info
    document.getElementById('inspTaskId').textContent = `#${t.task_id}`;
    document.getElementById('inspCandidateId').textContent = t.candidate_id;
    document.getElementById('inspQueue').textContent = t.queue;
    document.getElementById('inspLeadTime').textContent = `${(t.lead_time || 0).toFixed(1)}s`;

    // External Label Studio button
    const lsBtn = document.getElementById('btnOpenLabelStudio');
    lsBtn.onclick = () => {
      window.open(`http://127.0.0.1:8090/projects/1/data?task=${t.task_id}`, '_blank');
    };

    // Render Box Cards
    const boxContainer = document.getElementById('boxReviewCards');
    boxContainer.innerHTML = '';

    t.boxes.forEach((box) => {
      const isSelected = box.box_id === this.selectedBoxId;
      const card = document.createElement('div');
      card.className = `box-card decision-${box.qa_decision} ${isSelected ? 'selected' : ''}`;
      card.id = `boxCard_${box.box_id}`;
      card.onclick = (e) => {
        // Prevent click if clicking inputs
        if (e.target.tagName !== 'INPUT' && e.target.tagName !== 'SELECT' && e.target.tagName !== 'TEXTAREA') {
          this.handleBoxSelected(box);
        }
      };

      const reasons = [
        "FALSE_POSITIVE_NON_DEFECT",
        "IMPRECISE_GEOMETRY",
        "DUPLICATE_DETECTION",
        "OMITTED_DEFECT_DETECTED",
        "AMBIGUOUS_VISUAL_EVIDENCE",
        "INCORRECT_LABEL",
        "OTHER"
      ];

      const reasonOptions = reasons
        .map((r) => `<option value="${r}" ${box.non_pass_reason === r ? 'selected' : ''}>${r}</option>`)
        .join('');

      card.innerHTML = `
        <div class="box-card-top">
          <div class="box-identifier">
            <span class="box-badge">#${box.box_index}</span>
            <span class="box-class">${box.label}</span>
          </div>
          <div class="box-coords">X:${box.x_percent}% Y:${box.y_percent}%</div>
        </div>

        <div class="decision-btn-group">
          <button class="btn btn-sm btn-outline-pass ${box.qa_decision === 'PASS' ? 'active' : ''}" 
                  onclick="app.submitDecision('${box.box_id}', ${box.box_index}, 'PASS')">PASS</button>
          <button class="btn btn-sm btn-outline-needs-review ${box.qa_decision === 'NEEDS_REVIEW' ? 'active' : ''}" 
                  onclick="app.submitDecision('${box.box_id}', ${box.box_index}, 'NEEDS_REVIEW')">NEEDS REVIEW</button>
          <button class="btn btn-sm btn-outline-fail ${box.qa_decision === 'FAIL' ? 'active' : ''}" 
                  onclick="app.submitDecision('${box.box_id}', ${box.box_index}, 'FAIL')">FAIL</button>
        </div>

        ${box.qa_decision !== 'PASS' && box.qa_decision !== 'PENDING' ? `
          <div class="reason-dropdown-wrap">
            <label class="reason-label">Non-Pass Reason:</label>
            <select class="reason-select" id="reason_${box.box_id}" onchange="app.updateReason('${box.box_id}', ${box.box_index})">
              <option value="">-- Select Reason --</option>
              ${reasonOptions}
            </select>
          </div>
          <div class="reason-dropdown-wrap">
            <label class="reason-label">Required Correction:</label>
            <textarea class="correction-input" id="corr_${box.box_id}" 
                      placeholder="Specify required coordinate adjustments or remediation..."
                      onblur="app.updateCorrection('${box.box_id}', ${box.box_index})">${box.required_correction || ''}</textarea>
          </div>
        ` : ''}
      `;
      boxContainer.appendChild(card);
    });

    // Render Missed Findings
    const missedContainer = document.getElementById('missedFindingsList');
    missedContainer.innerHTML = '';
    if (t.missed_findings.length === 0) {
      missedContainer.innerHTML = '<div style="font-size: 11px; color: var(--text-muted);">No missed potholes flagged.</div>';
    } else {
      t.missed_findings.forEach((mf) => {
        const item = document.createElement('div');
        item.className = 'missed-finding-item';
        item.innerHTML = `
          <div style="display:flex; justify-content:space-between; align-items:center;">
            <span style="font-weight:600; color:var(--warning); font-size:11px;">Missed Pothole</span>
            <button class="btn btn-sm btn-danger" onclick="app.removeMissedFinding(${mf.id})">Delete</button>
          </div>
          <div style="font-size:11px; color:var(--text-secondary);">${mf.reason}</div>
          <div style="font-family:var(--font-mono); font-size:10px; color:var(--text-muted);">
            X:${mf.x_percent}% Y:${mf.y_percent}% W:${mf.width_percent}% H:${mf.height_percent}%
          </div>
        `;
        missedContainer.appendChild(item);
      });
    }

    // Task Level Review Fields
    const taskReview = t.task_review || {};
    document.getElementById('taskNotesInput').value = taskReview.review_notes || '';
    this.updateTaskDecisionButtons(taskReview.overall_decision || 'PENDING');
  }

  updateTaskDecisionButtons(decision) {
    document.querySelectorAll('.btn-task-dec').forEach((btn) => {
      btn.classList.remove('active');
      if (btn.dataset.decision === decision) {
        btn.classList.add('active');
      }
    });
  }

  async updateNavigationControls() {
    const nav = await API.getTaskNavigation(this.currentTaskId);
    document.getElementById('btnPrevTask').disabled = !nav.prev_task_id;
    document.getElementById('btnNextTask').disabled = !nav.next_task_id;
    document.getElementById('taskCounterLabel').textContent = `${nav.current_index} of ${nav.total_tasks}`;
  }

  // --- Actions & Decision Handlers ---

  handleBoxSelected(box) {
    this.selectedBoxId = box.box_id;
    this.canvas.setSelectedBox(box.box_id);

    // Highlight Card
    document.querySelectorAll('.box-card').forEach((c) => c.classList.remove('selected'));
    const targetCard = document.getElementById(`boxCard_${box.box_id}`);
    if (targetCard) {
      targetCard.classList.add('selected');
      targetCard.scrollIntoView({ behavior: 'smooth', block: 'nearest' });
    }
  }

  quickDecideSelectedBox(decision) {
    if (!this.currentTask || !this.selectedBoxId) return;
    const box = this.currentTask.boxes.find((b) => b.box_id === this.selectedBoxId);
    if (!box) return;
    this.submitDecision(box.box_id, box.box_index, decision);
  }

  async submitDecision(boxId, boxIndex, decision) {
    if (!this.activeReviewer) {
      this.showToast('REVIEWER NOT ASSIGNED: Appoint an independent reviewer first.', 'warning');
      this.openReviewerModal();
      return;
    }

    try {
      const reasonEl = document.getElementById(`reason_${boxId}`);
      const corrEl = document.getElementById(`corr_${boxId}`);
      const nonPassReason = reasonEl ? reasonEl.value : (decision !== 'PASS' ? 'IMPRECISE_GEOMETRY' : null);
      const correction = corrEl ? corrEl.value : null;

      await API.submitBoxReview({
        task_id: this.currentTaskId,
        candidate_id: this.currentTask.candidate_id,
        box_id: boxId,
        box_index: boxIndex,
        qa_decision: decision,
        non_pass_reason: nonPassReason,
        required_correction: correction,
        reviewer_signoff: this.activeReviewer.username,
      });

      this.showToast(`Box #${boxIndex} marked ${decision}`, 'success');
      await this.refreshDashboard();
      await this.loadTask(this.currentTaskId);

      // Auto-advance to next box
      this.selectNextBox();
    } catch (err) {
      this.showToast(err.message, 'error');
    }
  }

  async updateReason(boxId, boxIndex) {
    const reasonEl = document.getElementById(`reason_${boxId}`);
    if (!reasonEl) return;
    const box = this.currentTask.boxes.find((b) => b.box_id === boxId);
    if (!box) return;
    await this.submitDecision(boxId, boxIndex, box.qa_decision);
  }

  async updateCorrection(boxId, boxIndex) {
    const box = this.currentTask.boxes.find((b) => b.box_id === boxId);
    if (!box) return;
    await this.submitDecision(boxId, boxIndex, box.qa_decision);
  }

  async submitTaskReview(decision) {
    if (!this.activeReviewer) {
      this.showToast('REVIEWER NOT ASSIGNED: Appoint an independent reviewer first.', 'warning');
      this.openReviewerModal();
      return;
    }

    const notes = document.getElementById('taskNotesInput').value;
    try {
      await API.submitTaskReview({
        task_id: this.currentTaskId,
        candidate_id: this.currentTask.candidate_id,
        overall_decision: decision,
        review_notes: notes,
        reviewer_signoff: this.activeReviewer.username,
      });

      this.showToast(`Task #${this.currentTaskId} marked ${decision}`, 'success');
      await this.refreshDashboard();
      await this.loadTask(this.currentTaskId);
    } catch (err) {
      this.showToast(err.message, 'error');
    }
  }

  async handleBoxDrawn(coords) {
    if (!this.activeReviewer) {
      this.showToast('REVIEWER NOT ASSIGNED: Missed findings cannot be logged without an appointed reviewer.', 'warning');
      return;
    }

    const reason = prompt('Specify rationale for unannotated/missed pothole:');
    if (!reason) return;

    try {
      await API.submitMissedFinding({
        task_id: this.currentTaskId,
        candidate_id: this.currentTask.candidate_id,
        x_percent: coords.x_percent,
        y_percent: coords.y_percent,
        width_percent: coords.width_percent,
        height_percent: coords.height_percent,
        reason: reason,
        label: 'pothole',
      });

      this.showToast('Missed pothole finding recorded', 'success');
      this.canvas.setMode('PAN');
      document.getElementById('btnModeDraw').classList.remove('active');
      document.getElementById('btnModePan').classList.add('active');

      await this.loadTask(this.currentTaskId);
    } catch (err) {
      this.showToast(err.message, 'error');
    }
  }

  async removeMissedFinding(findingId) {
    if (!confirm('Delete this missed defect finding?')) return;
    try {
      await API.deleteMissedFinding(findingId);
      this.showToast('Finding deleted', 'info');
      await this.loadTask(this.currentTaskId);
    } catch (err) {
      this.showToast(err.message, 'error');
    }
  }

  // --- Navigation & Viewport Shortcuts ---

  selectNextBox() {
    if (!this.currentTask || this.currentTask.boxes.length === 0) return;
    const boxes = this.currentTask.boxes;
    const curIdx = boxes.findIndex((b) => b.box_id === this.selectedBoxId);
    const nextIdx = (curIdx + 1) % boxes.length;
    this.handleBoxSelected(boxes[nextIdx]);
  }

  selectPrevBox() {
    if (!this.currentTask || this.currentTask.boxes.length === 0) return;
    const boxes = this.currentTask.boxes;
    const curIdx = boxes.findIndex((b) => b.box_id === this.selectedBoxId);
    const prevIdx = (curIdx - 1 + boxes.length) % boxes.length;
    this.handleBoxSelected(boxes[prevIdx]);
  }

  zoomToSelectedBox() {
    if (!this.currentTask || !this.selectedBoxId) return;
    const box = this.currentTask.boxes.find((b) => b.box_id === this.selectedBoxId);
    if (box) this.canvas.zoomToBox(box);
  }

  toggleBoxOverlay() {
    const visible = this.canvas.toggleBoxVisibility();
    const btn = document.getElementById('btnToggleBoxes');
    if (visible) {
      btn.classList.add('btn-primary');
    } else {
      btn.classList.remove('btn-primary');
    }
  }

  toggleDrawMode() {
    if (this.canvas.mode === 'DRAW') {
      this.canvas.setMode('PAN');
      document.getElementById('btnModeDraw').classList.remove('active');
      document.getElementById('btnModePan').classList.add('active');
    } else {
      this.canvas.setMode('DRAW');
      document.getElementById('btnModePan').classList.remove('active');
      document.getElementById('btnModeDraw').classList.add('active');
    }
  }

  async navigatePrevTask() {
    const nav = await API.getTaskNavigation(this.currentTaskId);
    if (nav.prev_task_id) this.loadTask(nav.prev_task_id);
  }

  async navigateNextTask() {
    const nav = await API.getTaskNavigation(this.currentTaskId);
    if (nav.next_task_id) this.loadTask(nav.next_task_id);
  }

  updateStatusBarCoords(coords) {
    document.getElementById('statusCoords').textContent = `X:${coords.xPct.toFixed(2)}% Y:${coords.yPct.toFixed(2)}% (${coords.xPx}px, ${coords.yPx}px)`;
  }

  updateStatusBarZoom(scale) {
    document.getElementById('statusZoom').textContent = `${Math.round(scale * 100)}%`;
  }

  // --- Modals & Diagnostics ---

  openReviewerModal() {
    document.getElementById('reviewerModal').classList.add('open');
    this.loadReviewersList();
  }

  async loadReviewersList() {
    const listEl = document.getElementById('reviewersList');
    listEl.innerHTML = 'Loading reviewers...';
    try {
      const reviewers = await API.getReviewers();
      if (reviewers.length === 0) {
        listEl.innerHTML = '<div style="color:var(--text-muted); font-size:12px;">No reviewers registered yet. Register a qualified independent reviewer below.</div>';
        return;
      }
      listEl.innerHTML = reviewers.map((r) => `
        <div style="background:var(--bg-card); border:1px solid var(--border); padding:8px 12px; border-radius:6px; display:flex; justify-content:space-between; align-items:center;">
          <div>
            <div style="font-weight:600; color:#fff;">${r.full_name} (${r.username})</div>
            <div style="font-size:11px; color:var(--text-secondary);">${r.email}</div>
          </div>
          <div>
            ${r.is_active ? 
              '<span class="status-badge pass">ACTIVE</span>' : 
              `<button class="btn btn-sm btn-primary" onclick="app.activateReviewer(${r.id})">Activate</button>`
            }
          </div>
        </div>
      `).join('');
    } catch (err) {
      listEl.innerHTML = `<div style="color:var(--danger);">${err.message}</div>`;
    }
  }

  async registerReviewerFromForm() {
    const username = document.getElementById('regUsername').value;
    const email = document.getElementById('regEmail').value;
    const fullName = document.getElementById('regFullName').value;
    const notes = document.getElementById('regNotes').value;
    const activate = document.getElementById('regActivate').checked;

    try {
      await API.registerReviewer({
        username,
        email,
        full_name: fullName,
        qualification_notes: notes,
        activate,
      });

      this.showToast('Independent Reviewer registered successfully', 'success');
      await this.refreshDashboard();
      this.closeAllModals();
    } catch (err) {
      this.showToast(err.message, 'error');
    }
  }

  async activateReviewer(id) {
    try {
      await API.activateReviewer(id);
      this.showToast('Reviewer activated', 'success');
      await this.refreshDashboard();
      this.closeAllModals();
    } catch (err) {
      this.showToast(err.message, 'error');
    }
  }

  async deactivateAll() {
    try {
      await API.deactivateAllReviewers();
      this.showToast('All reviewers deactivated (Reverted to REVIEWER NOT ASSIGNED)', 'info');
      await this.refreshDashboard();
      this.closeAllModals();
    } catch (err) {
      this.showToast(err.message, 'error');
    }
  }

  async openGovernanceModal() {
    const modal = document.getElementById('governanceModal');
    modal.classList.add('open');
    const content = document.getElementById('governanceAuditContent');
    content.innerHTML = 'Verifying campaign governance...';

    try {
      const gov = await API.getGovernance();
      content.innerHTML = `
        <div class="alert-box ${gov.overall_compliant ? 'alert-success' : 'alert-danger'}">
          <strong>Governance Status: ${gov.governance_status}</strong>
        </div>
        <div style="display:flex; flex-direction:column; gap:8px; font-size:12px;">
          <div>
            <strong>1. Canonical YOLO Labels Quarantine:</strong>
            ${gov.export_quarantine.compliant ? 
              '<span style="color:var(--success);">PASS (All 85 files strictly 0 bytes)</span>' : 
              `<span style="color:var(--danger);">FAIL (${gov.export_quarantine.violating_non_zero_files.length} non-zero files found)</span>`
            }
          </div>
          <div>
            <strong>2. C5 Database Baseline Hash:</strong>
            ${gov.c5_database_integrity.compliant ? 
              '<span style="color:var(--success);">PASS (SHA256 intact: EA47...BA3E)</span>' : 
              '<span style="color:var(--danger);">FAIL (Hash mismatch!)</span>'
            }
          </div>
          <div>
            <strong>3. Model Checkpoint Freeze:</strong>
            ${gov.model_checkpoint.compliant ? 
              '<span style="color:var(--success);">PASS (EXP04 production weights frozen)</span>' : 
              '<span style="color:var(--danger);">FAIL (Missing checkpoint)</span>'
            }
          </div>
        </div>
      `;
    } catch (err) {
      content.innerHTML = `<div style="color:var(--danger);">${err.message}</div>`;
    }
  }

  openShortcutsModal() {
    document.getElementById('shortcutsModal').classList.add('open');
  }

  closeAllModals() {
    document.querySelectorAll('.modal-overlay').forEach((m) => m.classList.remove('open'));
  }

  showToast(message, type = 'info') {
    const container = document.getElementById('toastContainer');
    const toast = document.createElement('div');
    toast.className = `toast ${type}`;
    toast.textContent = message;
    container.appendChild(toast);
    setTimeout(() => {
      toast.remove();
    }, 3500);
  }

  // --- DOM Event Bindings ---

  bindDomEvents() {
    // Search
    const searchInput = document.getElementById('searchTaskInput');
    searchInput.addEventListener('input', (e) => {
      this.searchQuery = e.target.value;
      this.loadTaskList();
    });

    // Queue Filter Pills
    document.querySelectorAll('[data-filter-queue]').forEach((el) => {
      el.addEventListener('click', (e) => {
        document.querySelectorAll('[data-filter-queue]').forEach((p) => p.classList.remove('active'));
        e.target.classList.add('active');
        this.filterQueue = e.target.dataset.filterQueue;
        this.loadTaskList();
      });
    });

    // Status Filter Pills
    document.querySelectorAll('[data-filter-status]').forEach((el) => {
      el.addEventListener('click', (e) => {
        document.querySelectorAll('[data-filter-status]').forEach((p) => p.classList.remove('active'));
        e.target.classList.add('active');
        this.filterStatus = e.target.dataset.filterStatus;
        this.loadTaskList();
      });
    });

    // Navigation buttons
    document.getElementById('btnPrevTask').onclick = () => this.navigatePrevTask();
    document.getElementById('btnNextTask').onclick = () => this.navigateNextTask();

    // Canvas toolbar buttons
    document.getElementById('btnZoomIn').onclick = () => this.canvas.zoomBy(1.2);
    document.getElementById('btnZoomOut').onclick = () => this.canvas.zoomBy(0.8);
    document.getElementById('btnZoomFit').onclick = () => this.canvas.fitToScreen();
    document.getElementById('btnZoom100').onclick = () => this.canvas.zoom100();
    document.getElementById('btnModePan').onclick = () => {
      this.canvas.setMode('PAN');
      document.getElementById('btnModeDraw').classList.remove('active');
      document.getElementById('btnModePan').classList.add('active');
    };
    document.getElementById('btnModeDraw').onclick = () => {
      this.canvas.setMode('DRAW');
      document.getElementById('btnModePan').classList.remove('active');
      document.getElementById('btnModeDraw').classList.add('active');
    };
    document.getElementById('btnToggleBoxes').onclick = () => this.toggleBoxOverlay();

    // Task Level Decisions
    document.querySelectorAll('.btn-task-dec').forEach((btn) => {
      btn.onclick = () => this.submitTaskReview(btn.dataset.decision);
    });

    // Modal Close Buttons
    document.querySelectorAll('.modal-close-btn').forEach((btn) => {
      btn.onclick = () => this.closeAllModals();
    });

    // Header Actions
    document.getElementById('reviewerBadge').onclick = () => this.openReviewerModal();
    document.getElementById('btnGovModal').onclick = () => this.openGovernanceModal();
    document.getElementById('btnShortcutsModal').onclick = () => this.openShortcutsModal();

    document.getElementById('btnDownloadLedger').onclick = () => {
      window.location.href = '/api/reports/ledger/csv';
    };

    document.getElementById('btnRegisterReviewer').onclick = () => this.registerReviewerFromForm();
    document.getElementById('btnDeactivateReviewers').onclick = () => this.deactivateAll();
  }
}

// Global App Instance
let app;
window.addEventListener('DOMContentLoaded', () => {
  app = new CivicFixQAApp();
});

