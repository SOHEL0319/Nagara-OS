/**
 * CIVICFIX AI — EXP11 PHASE 9.2.1-C6
 * INDEPENDENT QA FRONTEND API CLIENT
 */

const API = {
  baseUrl: '',

  async request(endpoint, options = {}) {
    const url = `${this.baseUrl}${endpoint}`;
    const defaultHeaders = {
      'Content-Type': 'application/json',
      'Accept': 'application/json',
    };

    const config = {
      ...options,
      headers: {
        ...defaultHeaders,
        ...(options.headers || {}),
      },
    };

    try {
      const response = await fetch(url, config);
      const isJson = (response.headers.get('content-type') || '').includes('application/json');
      const data = isJson ? await response.json() : await response.text();

      if (!response.ok) {
        const errorMsg = data.detail || (typeof data === 'string' ? data : 'API Request Failed');
        throw new Error(errorMsg);
      }

      return data;
    } catch (err) {
      console.error(`API Error on ${endpoint}:`, err);
      throw err;
    }
  },

  // Dashboard & Metrics
  async getDashboard() {
    return this.request('/api/dashboard');
  },

  // Tasks
  async getTasks(params = {}) {
    const query = new URLSearchParams();
    if (params.queue) query.set('queue', params.queue);
    if (params.status) query.set('status', params.status);
    if (params.search) query.set('search', params.search);
    const qs = query.toString() ? `?${query.toString()}` : '';
    return this.request(`/api/tasks${qs}`);
  },

  async getTaskDetail(taskId) {
    return this.request(`/api/tasks/${taskId}`);
  },

  async getTaskNavigation(taskId) {
    return this.request(`/api/tasks/${taskId}/nav`);
  },

  // Reviews
  async submitBoxReview(payload) {
    return this.request('/api/reviews/box', {
      method: 'POST',
      body: JSON.stringify(payload),
    });
  },

  async submitTaskReview(payload) {
    return this.request('/api/reviews/task', {
      method: 'POST',
      body: JSON.stringify(payload),
    });
  },

  async submitMissedFinding(payload) {
    return this.request('/api/reviews/missed', {
      method: 'POST',
      body: JSON.stringify(payload),
    });
  },

  async deleteMissedFinding(findingId) {
    return this.request(`/api/reviews/missed/${findingId}`, {
      method: 'DELETE',
    });
  },

  // Reviewers
  async getReviewers() {
    return this.request('/api/reviewers');
  },

  async getActiveReviewer() {
    return this.request('/api/reviewers/active');
  },

  async registerReviewer(payload) {
    return this.request('/api/reviewers', {
      method: 'POST',
      body: JSON.stringify(payload),
    });
  },

  async activateReviewer(reviewerId) {
    return this.request(`/api/reviewers/${reviewerId}/activate`, {
      method: 'POST',
    });
  },

  async deactivateAllReviewers() {
    return this.request('/api/reviewers/deactivate', {
      method: 'POST',
    });
  },

  // System & Governance
  async getHealth() {
    return this.request('/api/system/health');
  },

  async getGovernance() {
    return this.request('/api/system/governance');
  },
};

