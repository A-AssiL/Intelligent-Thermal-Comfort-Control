/*
 * API client for the Intelligent Thermal Comfort Control backend.
 * No dependencies; all requests go to the local FastAPI server.
 */
(function (global) {
  'use strict';

  const HEALTH_TIMEOUT_MS = 5000;
  const REQUEST_TIMEOUT_MS = 45000;

  /**
   * The dashboard is normally served by FastAPI itself (same origin, port 8000).
   * When index.html is opened from disk or from a static dev server, fall back
   * to the local backend address (which is allowed by the backend CORS policy).
   */
  function resolveApiBase() {
    const location = global.location;
    if (!location) return 'http://127.0.0.1:8000/api';
    if (location.protocol === 'file:') return 'http://127.0.0.1:8000/api';
    if (location.port === '8000') return '/api';
    if (location.hostname === '127.0.0.1' || location.hostname === 'localhost') {
      return 'http://127.0.0.1:8000/api';
    }
    return '/api';
  }

  const API_BASE = resolveApiBase();

  class ApiError extends Error {
    constructor(message, options) {
      super(message);
      this.name = 'ApiError';
      this.status = (options && options.status) || 0;
      this.errors = (options && options.errors) || [];
      this.offline = Boolean(options && options.offline);
      this.url = (options && options.url) || '';
    }
  }

  async function request(path, options) {
    const opts = options || {};
    const method = opts.method || 'GET';
    const timeout = opts.timeout || REQUEST_TIMEOUT_MS;
    const url = API_BASE + path;
    const controller = new AbortController();
    const timer = setTimeout(() => controller.abort(), timeout);

    let response;
    try {
      response = await fetch(url, {
        method,
        headers:
          opts.body === undefined
            ? { Accept: 'application/json' }
            : { Accept: 'application/json', 'Content-Type': 'application/json' },
        body: opts.body === undefined ? undefined : JSON.stringify(opts.body),
        signal: controller.signal,
      });
    } catch (error) {
      clearTimeout(timer);
      const aborted = error && error.name === 'AbortError';
      throw new ApiError(
        aborted
          ? 'The backend did not respond within ' + Math.round(timeout / 1000) + ' s.'
          : 'Cannot reach the backend at ' + API_BASE + '. Is the FastAPI server running?',
        { offline: true, url }
      );
    }
    clearTimeout(timer);

    const text = await response.text();
    let payload = null;
    if (text) {
      try {
        payload = JSON.parse(text);
      } catch (_) {
        payload = null;
      }
    }

    if (!response.ok) {
      let message = 'Request failed with HTTP ' + response.status + '.';
      let errors = [];
      if (payload && typeof payload.detail === 'string') {
        message = payload.detail;
        if (Array.isArray(payload.errors)) errors = payload.errors;
      } else if (payload && Array.isArray(payload.detail)) {
        // Default FastAPI validation error shape (not expected from this API).
        errors = payload.detail.map((item) => ({
          field: Array.isArray(item.loc)
            ? item.loc.filter((part) => part !== 'body' && part !== 'query' && part !== 'path').join('.')
            : 'request',
          message: String(item.msg || 'Invalid value'),
        }));
        message = errors.map((item) => item.field + ': ' + item.message).join('; ');
      }
      throw new ApiError(message, { status: response.status, errors, url });
    }

    return payload;
  }

  const api = {
    base: API_BASE,
    ApiError,
    health: () => request('/health', { timeout: HEALTH_TIMEOUT_MS }),
    getConfig: () => request('/config'),
    getScenarios: () => request('/scenarios'),
    simulate: (controller, config) =>
      request('/simulate', { method: 'POST', body: { controller, config } }),
    compare: (config) => request('/compare', { method: 'POST', body: { config } }),
    validate: (config) => request('/validate', { method: 'POST', body: { config } }),
    robustness: (config) => request('/robustness', { method: 'POST', body: { config } }),
    recovery: () => request('/recovery'),
  };

  global.ThermalApi = api;
})(window);
