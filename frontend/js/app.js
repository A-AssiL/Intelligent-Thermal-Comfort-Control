/*
 * Application controller for the Intelligent Thermal Comfort Control dashboard.
 *
 * Responsibilities:
 *   - hold the single client-side state object (all values come from the backend),
 *   - orchestrate API requests (initial load, full experiment, single simulation),
 *   - handle form events, scenario presets, controller switching and the timeline,
 *   - trigger client-side exports from the real data currently in state.
 */
(function (global) {
  'use strict';

  const Api = global.ThermalApi;
  const Dash = global.Dash;

  const POLL_INTERVAL_MS = 30000;
  const PLAY_TICK_MS = 90;
  const PLAY_TICKS = 220;

  let playTimer = null;
  let navFrame = null;

  const state = {
    initializing: false,
    online: false,
    health: null,
    defaultConfig: null,
    config: null, // configuration of the last applied full experiment
    scenarios: [],
    activeScenarioId: null,
    scenarioLabel: null,
    appliedAt: null,
    formDirty: false, // form differs from the last applied full experiment
    singleStale: false, // form differs from the config of the single run in the live view
    activeController: 'occupancy_aware',
    live: null,
    liveSource: null, // 'comparison' | 'single' | null
    comparison: null,
    validation: null,
    robustness: null,
    recovery: null,
    status: { comparison: 'idle', validation: 'idle', robustness: 'idle', simulation: 'idle' },
    errors: {},
    busy: { full: false, single: false },
    timeline: { index: 0, playing: false, speed: 1 },
  };

  // ============================================================ small helpers
  function $(id) {
    return document.getElementById(id);
  }

  function pad2(value) {
    return String(value).padStart(2, '0');
  }

  function clone(value) {
    return JSON.parse(JSON.stringify(value));
  }

  function esc(value) {
    return String(value === null || value === undefined ? '' : value)
      .replace(/&/g, '&amp;')
      .replace(/</g, '&lt;')
      .replace(/>/g, '&gt;')
      .replace(/"/g, '&quot;')
      .replace(/'/g, '&#39;');
  }

  function deepEqual(a, b) {
    if (a === b) return true;
    if (typeof a === 'number' && typeof b === 'number') {
      return Number.isNaN(a) && Number.isNaN(b);
    }
    if (a === null || b === null || typeof a !== 'object' || typeof b !== 'object') return false;
    const aIsArray = Array.isArray(a);
    const bIsArray = Array.isArray(b);
    if (aIsArray !== bIsArray) return false;
    if (aIsArray) {
      if (a.length !== b.length) return false;
      for (let i = 0; i < a.length; i += 1) {
        if (!deepEqual(a[i], b[i])) return false;
      }
      return true;
    }
    const aKeys = Object.keys(a).filter(function (key) { return a[key] !== undefined; });
    const bKeys = Object.keys(b).filter(function (key) { return b[key] !== undefined; });
    if (aKeys.length !== bKeys.length) return false;
    for (let i = 0; i < aKeys.length; i += 1) {
      const key = aKeys[i];
      if (!Object.prototype.hasOwnProperty.call(b, key) || !deepEqual(a[key], b[key])) return false;
    }
    return true;
  }

  function formatClock(totalMinutes) {
    const minutes = ((Math.round(totalMinutes) % 1440) + 1440) % 1440;
    return pad2(Math.floor(minutes / 60)) + ':' + pad2(minutes % 60);
  }

  function formatLocalTimestamp(date) {
    return (
      date.getFullYear() + '-' + pad2(date.getMonth() + 1) + '-' + pad2(date.getDate()) + ' ' +
      pad2(date.getHours()) + ':' + pad2(date.getMinutes()) + ':' + pad2(date.getSeconds())
    );
  }

  function describeError(error) {
    if (!error) return 'Unknown error.';
    let message = error.message || String(error);
    if (error.errors && error.errors.length) {
      const details = error.errors
        .slice(0, 4)
        .map(function (item) { return (item.field ? item.field + ': ' : '') + item.message; })
        .join('; ');
      if (details && message.indexOf(details) === -1 && message.indexOf(error.errors[0].message) === -1) {
        message += ' (' + details + ')';
      }
    }
    return message;
  }

  function safeReadForm() {
    try {
      const cfg = Dash.readConfigForm();
      if (!cfg || !cfg.physical || !cfg.simulation) return null;
      if (!cfg.simulation.outdoor_temperature || !cfg.simulation.sensor) return null;
      if (!cfg.comfort || !cfg.controllers) return null;
      return cfg;
    } catch (error) {
      return null;
    }
  }

  function refreshDirty() {
    const current = safeReadForm();
    if (state.config && current) {
      state.formDirty = !deepEqual(current, state.config);
    } else {
      state.formDirty = false;
    }
    if (state.liveSource === 'single' && state.live && current) {
      state.singleStale = !deepEqual(current, state.live.config);
    } else {
      state.singleStale = false;
    }
  }

  // ============================================================ backend status
  function setPill(kind, title, sub) {
    const dot = $('backend-dot');
    const titleEl = $('backend-title');
    const subEl = $('backend-sub');
    if (dot) {
      const cls = kind === 'online' ? ' is-online' : kind === 'offline' ? ' is-offline' : kind === 'busy' ? ' is-busy' : '';
      dot.className = 'status-dot' + cls;
    }
    if (titleEl) titleEl.textContent = title;
    if (subEl) subEl.textContent = sub;
  }

  function setOnlinePill() {
    const h = state.health;
    setPill(
      'online',
      'Backend online',
      h ? 'v' + h.version + ' · ' + h.scenario_count + ' scenarios · local FastAPI' : 'Local FastAPI backend'
    );
  }

  function setOfflinePill() {
    setPill('offline', 'Backend offline', 'Start the server, then retry');
  }

  function showGlobalAlert(html, withRetry) {
    const el = $('global-alert');
    if (!el) return;
    el.innerHTML =
      '<span>' + html + '</span>' +
      (withRetry ? '<button type="button" class="btn btn-secondary btn-sm" data-action="retry-connection">Retry connection</button>' : '');
    el.hidden = false;
  }

  function hideGlobalAlert() {
    const el = $('global-alert');
    if (el) {
      el.hidden = true;
      el.innerHTML = '';
    }
  }

  // ================================================================== rendering
  function renderAll() {
    Dash.renderScenarios(state);
    Dash.renderOverview(state);
    Dash.renderControls(state);
    Dash.renderLive(state);
    Dash.renderComparison(state);
    Dash.renderValidation(state);
    Dash.renderRobustness(state);
    Dash.renderResults(state);
  }

  function updateBusyUI() {
    const busyFull = state.busy.full;
    const busySingle = state.busy.single;
    const anyBusy = busyFull || busySingle;

    const runBtn = $('btn-run-full');
    if (runBtn) {
      runBtn.disabled = anyBusy || !state.online || !state.defaultConfig;
      runBtn.innerHTML = busyFull
        ? '<span class="spinner spinner-sm" aria-hidden="true"></span><span>Running experiment…</span>'
        : '<svg viewBox="0 0 20 20" width="15" height="15" aria-hidden="true"><path d="M6 4l10 6-10 6z" fill="currentColor"/></svg><span>Run full experiment</span>';
    }

    const applyBtn = $('btn-apply-run');
    if (applyBtn) {
      applyBtn.disabled = anyBusy || !state.online || !state.defaultConfig;
      if (busyFull) {
        applyBtn.innerHTML = '<span class="spinner spinner-sm" aria-hidden="true"></span><span>Running full experiment…</span>';
      } else if (busySingle) {
        applyBtn.innerHTML = '<span class="spinner spinner-sm" aria-hidden="true"></span><span>Single simulation running…</span>';
      } else {
        applyBtn.innerHTML =
          '<svg viewBox="0 0 20 20" width="16" height="16" aria-hidden="true"><path d="M4 10.5l4 4 8-9" fill="none" stroke="currentColor" stroke-width="2.2" stroke-linecap="round" stroke-linejoin="round"/></svg>' +
          '<span>Apply &amp; run full experiment</span>';
      }
    }

    const count = $('scenario-count');
    if (count && state.scenarios.length) {
      count.textContent = state.scenarios.length + (state.scenarios.length === 1 ? ' preset' : ' presets');
    }

    Dash.renderScenarios(state);
    if (state.defaultConfig) Dash.renderControls(state);
  }

  // ====================================================================== boot
  function pickInitialScenario(health, scenarios) {
    const preferred = health && health.default_scenario_id;
    let found = scenarios.find(function (scenario) { return scenario.id === preferred; });
    if (!found) found = scenarios.find(function (scenario) { return scenario.id === 'default_24h'; });
    return found || scenarios[0] || null;
  }

  function showOfflineState() {
    state.online = false;
    setOfflinePill();
    const card = Dash.offlineCard();
    ['overview', 'controls', 'live', 'comparison', 'validation', 'robustness', 'results'].forEach(function (key) {
      const el = $(key + '-content');
      if (el) el.innerHTML = card;
    });
    const list = $('scenario-list');
    if (list) list.innerHTML = '<p class="muted">Scenarios are loaded from the backend. The backend is currently not reachable.</p>';
    const count = $('scenario-count');
    if (count) count.textContent = 'offline';
    const groups = $('config-groups');
    if (groups) {
      groups.innerHTML = '<div class="card config-card config-card--wide"><p class="muted">Configuration fields appear here once the backend is reachable (<code>GET /api/config</code>).</p></div>';
    }
  }

  function showInitialisationError(error) {
    const message = describeError(error);
    setOfflinePill();
    showGlobalAlert('Could not load the dashboard data from the backend: ' + esc(message), true);
    const card =
      Dash.errorCard('The dashboard could not be initialised', message) +
      '<p style="margin-top:10px"><button type="button" class="btn btn-primary" data-action="retry-connection">Retry</button></p>';
    ['overview', 'controls', 'live', 'comparison', 'validation', 'robustness', 'results'].forEach(function (key) {
      const el = $(key + '-content');
      if (el) el.innerHTML = card;
    });
    const list = $('scenario-list');
    if (list) list.innerHTML = '<p class="muted">Scenarios could not be loaded from the backend.</p>';
  }

  async function init() {
    if (state.initializing) return;
    state.initializing = true;
    stopPlayback();
    hideGlobalAlert();
    setPill('busy', 'Connecting…', 'Contacting local FastAPI backend');
    updateBusyUI();
    try {
      const results = await Promise.all([Api.health(), Api.getConfig(), Api.getScenarios()]);
      const health = results[0];
      const config = results[1];
      const scenarioResponse = results[2];
      state.health = health;
      state.defaultConfig = config;
      state.scenarios = (scenarioResponse && scenarioResponse.scenarios) || [];
      state.online = true;
      state.errors = {};

      Dash.buildConfigForm();
      const initial = pickInitialScenario(health, state.scenarios);
      const initialConfig = initial ? clone(initial.config) : clone(config);
      Dash.populateConfigForm(initialConfig);
      state.config = null;
      state.formDirty = false;
      state.initializing = false; // runFullExperiment takes over from here
      updateBusyUI();
      await runFullExperiment(initialConfig, {
        scenarioId: initial ? initial.id : null,
        scenarioLabel: initial ? initial.name : null,
      });
      try {
        state.recovery = await Api.recovery();
      } catch (_) {
        state.recovery = null;
      }
      renderAll();
    } catch (error) {
      if (error && error.offline) {
        showOfflineState();
      } else {
        showInitialisationError(error);
      }
      updateBusyUI();
    } finally {
      state.initializing = false;
    }
  }

  // ============================================================ full experiment
  async function runFullExperiment(cfg, meta) {
    if (state.busy.full || state.busy.single) return;
    stopPlayback();

    state.busy.full = true;
    state.config = clone(cfg);
    state.activeScenarioId = meta && meta.scenarioId ? meta.scenarioId : null;
    state.scenarioLabel = meta && meta.scenarioLabel ? meta.scenarioLabel : null;
    state.appliedAt = null;
    state.comparison = null;
    state.validation = null;
    state.robustness = null;
    state.live = null;
    state.liveSource = null;
    state.status = { comparison: 'loading', validation: 'loading', robustness: 'loading', simulation: 'idle' };
    state.errors = {};
    state.timeline.index = 0;
    refreshDirty();
    setPill('busy', 'Running experiment…', 'compare · validate · robustness');
    updateBusyUI();
    renderAll();

    const settled = await Promise.allSettled([Api.compare(cfg), Api.validate(cfg), Api.robustness(cfg)]);
    const cmpResult = settled[0];
    const valResult = settled[1];
    const robResult = settled[2];

    if (cmpResult.status === 'fulfilled') {
      state.comparison = cmpResult.value;
      state.status.comparison = 'success';
    } else {
      state.status.comparison = 'error';
      state.errors.comparison = describeError(cmpResult.reason);
      if (cmpResult.reason && cmpResult.reason.status === 422 && cmpResult.reason.errors && cmpResult.reason.errors.length) {
        handleServerValidationErrors(cmpResult.reason);
      }
    }
    if (valResult.status === 'fulfilled') {
      state.validation = valResult.value;
      state.status.validation = 'success';
    } else {
      state.status.validation = 'error';
      state.errors.validation = describeError(valResult.reason);
    }
    if (robResult.status === 'fulfilled') {
      state.robustness = robResult.value;
      state.status.robustness = 'success';
    } else {
      state.status.robustness = 'error';
      state.errors.robustness = describeError(robResult.reason);
    }

    if (state.comparison) {
      state.live = state.activeController === 'thermostat' ? state.comparison.baseline : state.comparison.alternative;
      state.liveSource = 'comparison';
      state.status.simulation = 'success';
      state.timeline.index = 0;
    }

    state.appliedAt = formatLocalTimestamp(new Date());
    refreshDirty();

    const rejected = settled.filter(function (item) { return item.status === 'rejected'; });
    const allOffline =
      rejected.length === settled.length &&
      rejected.every(function (item) { return item.reason && item.reason.offline; });

    if (allOffline) {
      state.online = false;
      setOfflinePill();
      showGlobalAlert(
        'Cannot reach the local backend at <code>' + esc(Api.base) + '</code>. Start the server with <code>run_project.bat</code> and try again.',
        true
      );
    } else {
      state.online = true;
      setOnlinePill();
      if (rejected.length === 0) {
        hideGlobalAlert();
      } else {
        const messages = [];
        if (cmpResult.status === 'rejected') messages.push('comparison — ' + describeError(cmpResult.reason));
        if (valResult.status === 'rejected') messages.push('validation — ' + describeError(valResult.reason));
        if (robResult.status === 'rejected') messages.push('robustness — ' + describeError(robResult.reason));
        showGlobalAlert('The experiment finished with errors: <strong>' + esc(messages.join(' · ')) + '</strong>', false);
      }
    }

    state.busy.full = false;
    updateBusyUI();
    renderAll();
  }

  // ============================================================ single simulation
  async function runSingle() {
    if (state.busy.full || state.busy.single || !state.online) return;
    const cfg = collectValidatedConfig();
    if (!cfg) return;
    const controller = state.activeController;
    const wasOffline = !state.online;

    state.busy.single = true;
    state.status.simulation = 'loading';
    state.errors.simulation = null;
    updateBusyUI();

    try {
      const simulation = await Api.simulate(controller, cfg);
      stopPlayback();
      state.live = simulation;
      state.liveSource = 'single';
      state.status.simulation = 'success';
      state.errors.simulation = null;
      state.timeline.index = 0;
      if (wasOffline) {
        state.online = true;
        setOnlinePill();
        hideGlobalAlert();
      }
    } catch (error) {
      state.status.simulation = 'error';
      state.errors.simulation = describeError(error);
      if (error && error.status === 422 && error.errors && error.errors.length) {
        handleServerValidationErrors(error);
      }
      if (error && error.offline) {
        state.online = false;
        setOfflinePill();
        showGlobalAlert(
          'Cannot reach the local backend at <code>' + esc(Api.base) + '</code>. Start the server with <code>run_project.bat</code> and try again.',
          true
        );
      }
    } finally {
      state.busy.single = false;
      refreshDirty();
      updateBusyUI();
      Dash.renderLive(state);
      Dash.renderResults(state);
    }
  }

  // ============================================================ user intentions
  function handleServerValidationErrors(error) {
    const mapped = Dash.mapServerErrors(error);
    const paths = Object.keys(mapped);
    if (!paths.length) return;
    Dash.showFormErrors(mapped);
    const general = $('form-general-error');
    if (general) {
      general.textContent =
        'The backend rejected the configuration (' + paths.length +
        (paths.length === 1 ? ' field' : ' fields') + '). Review the highlighted values and try again.';
      general.hidden = false;
    }
    navigateTo('configuration');
  }

  function collectValidatedConfig() {
    const form = $('config-form');
    const groups = $('config-groups');
    if (!form || !groups || !groups.children.length) return null;
    const cfg = Dash.readConfigForm();
    const errors = Dash.validateConfig(cfg);
    const paths = Object.keys(errors);
    if (!paths.length) return cfg;

    Dash.showFormErrors(errors);
    const hiddenMessages = [];
    paths.forEach(function (path) {
      const errorEl = form.querySelector('[data-error-for="' + path + '"]');
      if (!errorEl) return;
      const field = errorEl.closest('.field');
      if (field && field.classList.contains('is-hidden')) {
        const label = field.querySelector('label');
        hiddenMessages.push((label ? label.textContent : path) + ': ' + errors[path]);
      }
    });
    const general = $('form-general-error');
    if (general) {
      let text =
        paths.length === 1
          ? 'Fix the highlighted field before running the experiment.'
          : 'Fix the ' + paths.length + ' highlighted fields before running the experiment.';
      if (hiddenMessages.length) {
        text += ' Inactive field(s): ' + hiddenMessages.join(' · ') + ' Switch the outdoor profile to edit them, or load the backend defaults.';
      }
      general.textContent = text;
      general.hidden = false;
    }
    navigateTo('configuration');
    let first = form.querySelector('.field.has-error input, .field.has-error select');
    if (first) {
      const field = first.closest('.field');
      if (field && field.classList.contains('is-hidden')) first = null;
    }
    if (!first && errors['simulation.occupancy_schedule']) {
      first = document.querySelector('#schedule-list input');
    }
    if (first) first.focus({ preventScroll: true });
    return null;
  }

  function applyAndRun() {
    if (state.busy.full || state.busy.single || !state.online || !state.defaultConfig) return;
    const cfg = collectValidatedConfig();
    if (!cfg) return;
    const match =
      state.scenarios.find(function (scenario) { return deepEqual(scenario.config, cfg); }) || null;
    runFullExperiment(cfg, {
      scenarioId: match ? match.id : null,
      scenarioLabel: match ? match.name : null,
    });
  }

  function selectScenario(id) {
    if (state.busy.full || state.busy.single) return;
    const scenario = state.scenarios.find(function (item) { return item.id === id; });
    if (!scenario) return;
    if (!state.online) {
      showGlobalAlert('The backend is offline. Start the FastAPI server, then use “Retry connection”.', true);
      return;
    }
    Dash.populateConfigForm(clone(scenario.config));
    refreshDirty();
    Dash.renderScenarios(state);
    runFullExperiment(clone(scenario.config), { scenarioId: scenario.id, scenarioLabel: scenario.name });
  }

  function selectController(controllerId) {
    if (!Dash.CONTROLLERS[controllerId] || state.busy.full || state.busy.single) return;
    state.activeController = controllerId;
    if (state.comparison) {
      state.live = controllerId === 'thermostat' ? state.comparison.baseline : state.comparison.alternative;
      state.liveSource = 'comparison';
      state.status.simulation = 'success';
      state.errors.simulation = null;
      state.timeline.index = 0;
    } else if (state.live && state.liveSource === 'single' && state.live.controller !== controllerId) {
      stopPlayback();
      state.live = null;
      state.liveSource = null;
      state.status.simulation = 'idle';
      state.timeline.index = 0;
    }
    refreshDirty();
    Dash.renderControls(state);
    Dash.renderLive(state);
    Dash.renderResults(state);
  }

  // ------------------------------------------------------------------ form edits
  function onFormEdited(event) {
    const target = event.target;
    if (target && target.matches && target.matches('[data-path="simulation.outdoor_temperature.profile"]')) {
      Dash.syncOutdoorFields();
    }
    if (target && target.matches && target.matches('.field [data-path]')) {
      const field = target.closest('.field');
      if (field && field.classList.contains('has-error')) {
        field.classList.remove('has-error');
        const errorEl = field.querySelector('.field-error');
        if (errorEl) errorEl.textContent = '';
      }
      const general = $('form-general-error');
      if (general && !general.hidden) {
        general.hidden = true;
        general.textContent = '';
      }
    }
    if (target && target.matches && target.matches('[data-schedule]')) {
      const scheduleError = $('schedule-error');
      if (scheduleError) {
        scheduleError.hidden = true;
        scheduleError.textContent = '';
      }
      const general = $('form-general-error');
      if (general && !general.hidden) {
        general.hidden = true;
        general.textContent = '';
      }
    }
    refreshDirty();
    const cfg = safeReadForm();
    if (cfg) Dash.renderHints(cfg);
    Dash.renderScenarios(state);
  }

  function addSchedulePeriod() {
    const rows = Dash.readSchedule();
    let startMinutes = 7 * 60;
    if (rows.length) {
      const lastEnd = Dash.parseClock(rows[rows.length - 1].end);
      if (lastEnd !== null) startMinutes = lastEnd;
    }
    const endMinutes = startMinutes + 120;
    rows.push({ start: formatClock(startMinutes), end: formatClock(endMinutes) });
    Dash.renderScheduleRows(rows);
    refreshDirty();
    const cfg = safeReadForm();
    if (cfg) Dash.renderHints(cfg);
    Dash.renderScenarios(state);
    const starts = document.querySelectorAll('#schedule-list [data-schedule="start"]');
    const last = starts[starts.length - 1];
    if (last) last.focus();
  }

  function removeScheduleRow(button) {
    const row = button.closest('[data-schedule-row]');
    if (!row) return;
    row.remove();
    Dash.renumberSchedule();
    refreshDirty();
    const cfg = safeReadForm();
    if (cfg) Dash.renderHints(cfg);
    Dash.renderScenarios(state);
    const scheduleError = $('schedule-error');
    const remaining = document.querySelectorAll('#schedule-list [data-schedule-row]').length;
    if (remaining === 0 && scheduleError) {
      scheduleError.textContent = 'At least one occupied period is required.';
      scheduleError.hidden = false;
    }
  }

  function loadDefaultsIntoForm() {
    if (!state.defaultConfig) return;
    Dash.populateConfigForm(clone(state.defaultConfig));
    refreshDirty();
    Dash.renderScenarios(state);
    Dash.renderControls(state);
    Dash.renderLive(state);
  }

  function revertForm() {
    const base = state.config || state.defaultConfig;
    if (!base) return;
    Dash.populateConfigForm(clone(base));
    refreshDirty();
    Dash.renderScenarios(state);
    Dash.renderControls(state);
    Dash.renderLive(state);
    Dash.renderResults(state);
  }

  // -------------------------------------------------------------------- exports
  function downloadText(filename, content, mime) {
    const blob = new Blob([content], { type: mime });
    const url = URL.createObjectURL(blob);
    const link = document.createElement('a');
    link.href = url;
    link.download = filename;
    link.style.display = 'none';
    document.body.appendChild(link);
    link.click();
    global.setTimeout(function () {
      URL.revokeObjectURL(url);
      if (link.parentNode) link.parentNode.removeChild(link);
    }, 1200);
  }

  function handleExport(kind) {
    try {
      let filename = '';
      let content = '';
      let mime = 'text/plain;charset=utf-8';
      if (kind === 'sim-thermostat' && state.comparison) {
        filename = 'simulation_thermostat.csv';
        content = Dash.buildSimulationCsv(state.comparison.baseline);
        mime = 'text/csv;charset=utf-8';
      } else if (kind === 'sim-occupancy' && state.comparison) {
        filename = 'simulation_occupancy_aware.csv';
        content = Dash.buildSimulationCsv(state.comparison.alternative);
        mime = 'text/csv;charset=utf-8';
      } else if (kind === 'sim-live' && state.live) {
        filename = 'simulation_' + state.live.controller + '_live.csv';
        content = Dash.buildSimulationCsv(state.live);
        mime = 'text/csv;charset=utf-8';
      } else if (kind === 'comparison' && state.comparison) {
        filename = 'comparison_metrics.csv';
        content = Dash.buildComparisonCsv(state.comparison);
        mime = 'text/csv;charset=utf-8';
      } else if (kind === 'validation' && state.validation) {
        filename = 'validation_results.csv';
        content = Dash.buildValidationCsv(state.validation);
        mime = 'text/csv;charset=utf-8';
      } else if (kind === 'robustness' && state.robustness) {
        filename = 'robustness_results.csv';
        content = Dash.buildRobustnessCsv(state.robustness);
        mime = 'text/csv;charset=utf-8';
      } else if (kind === 'summary' && state.comparison) {
        filename = 'experiment_summary.md';
        content = Dash.buildSummaryMarkdown(state);
        mime = 'text/markdown;charset=utf-8';
      }
      if (!filename) return;
      if (mime.indexOf('csv') !== -1) content = '\ufeff' + content;
      downloadText(filename, content, mime);
    } catch (error) {
      showGlobalAlert('The export could not be generated: ' + esc(describeError(error)), false);
    }
  }

  // -------------------------------------------------------------------- timeline
  function stopPlayback() {
    if (playTimer !== null) {
      global.clearInterval(playTimer);
      playTimer = null;
    }
    if (state.timeline.playing) {
      state.timeline.playing = false;
      if (state.live) Dash.updateLiveCursor(state);
    }
  }

  function togglePlayback() {
    if (!state.live || state.busy.full) return;
    if (state.timeline.playing) {
      stopPlayback();
      return;
    }
    const steps = state.live.series.time_seconds.length;
    if (steps <= 1) return;
    if (state.timeline.index >= steps - 1) state.timeline.index = 0;
    const advance = Math.max(1, Math.ceil(steps / PLAY_TICKS));
    state.timeline.playing = true;
    Dash.updateLiveCursor(state);
    playTimer = global.setInterval(function () {
      if (!state.live) {
        stopPlayback();
        return;
      }
      const total = state.live.series.time_seconds.length;
      const next = state.timeline.index + advance * state.timeline.speed;
      if (next >= total - 1) {
        state.timeline.index = total - 1;
        Dash.updateLiveCursor(state);
        stopPlayback();
      } else {
        state.timeline.index = next;
        Dash.updateLiveCursor(state);
      }
    }, PLAY_TICK_MS);
  }

  function onTimelineInput(value) {
    if (!state.live) return;
    if (state.timeline.playing) stopPlayback();
    const steps = state.live.series.time_seconds.length;
    const index = Math.min(Math.max(0, Number(value) || 0), steps - 1);
    state.timeline.index = index;
    Dash.updateLiveCursor(state);
  }

  // ---------------------------------------------------------------- navigation
  function setActiveNav(sectionId) {
    document.querySelectorAll('.nav-link[data-nav]').forEach(function (link) {
      link.classList.toggle('is-active', link.getAttribute('data-nav') === sectionId);
    });
  }

  function navigateTo(sectionId) {
    const el = document.getElementById(sectionId);
    if (!el) return;
    document.querySelectorAll('main .section').forEach(function (section) {
      section.classList.toggle('is-active', section === el);
    });
    const navMap = {
      overview: 'home',
      'how-it-works': 'how-it-works',
      configuration: 'configuration',
      live: 'live',
      comparison: 'comparison',
      validation: 'validation',
      robustness: 'robustness',
      results: 'results',
    };
    setActiveNav(navMap[sectionId] || sectionId);
    global.scrollTo({ top: 0, behavior: 'smooth' });
  }

  function syncNavFromHash() {
    const id = String(global.location.hash || '').replace(/^#/, '');
    if (id && document.getElementById(id)) {
      navigateTo(id);
    } else {
      navigateTo('overview');
    }
  }

  function onScroll() {
    return;
  }

  function onScrollThrottled() {
    if (navFrame !== null) return;
    navFrame = global.requestAnimationFrame(function () {
      navFrame = null;
      onScroll();
    });
  }

  // ---------------------------------------------------------------- connection
  async function handleRetry() {
    if (state.initializing || state.busy.full || state.busy.single) return;
    if (!state.defaultConfig) {
      init();
      return;
    }
    try {
      const health = await Api.health();
      state.health = health;
      state.online = true;
      hideGlobalAlert();
      setOnlinePill();
      if (!state.comparison && state.config) {
        const controller = state.activeController;
        runFullExperiment(clone(state.config), {
          scenarioId: state.activeScenarioId,
          scenarioLabel: state.scenarioLabel,
        });
        state.activeController = controller;
      } else {
        updateBusyUI();
        Dash.renderLive(state);
        Dash.renderResults(state);
      }
    } catch (error) {
      state.online = false;
      setOfflinePill();
      showGlobalAlert(
        'Still cannot reach the backend at <code>' + esc(Api.base) + '</code>. Start the FastAPI server (<code>run_project.bat</code>) and try again.',
        true
      );
      updateBusyUI();
    }
  }

  async function pollHealth() {
    if (state.initializing || state.busy.full || state.busy.single) return;
    if (!state.defaultConfig) {
      if (state.online) return;
      try {
        await Api.health();
      } catch (error) {
        return;
      }
      init();
      return;
    }
    try {
      const health = await Api.health();
      const wasOffline = !state.online;
      state.health = health;
      state.online = true;
      if (wasOffline) {
        hideGlobalAlert();
        setOnlinePill();
        updateBusyUI();
        Dash.renderLive(state);
        Dash.renderResults(state);
      } else {
        setOnlinePill();
      }
    } catch (error) {
      if (!state.online) return;
      state.online = false;
      setOfflinePill();
      showGlobalAlert(
        'Connection to the local backend was lost. Start the server (<code>run_project.bat</code>) — the dashboard reconnects automatically once <code>/api/health</code> responds again.',
        false
      );
      updateBusyUI();
      Dash.renderLive(state);
      Dash.renderResults(state);
    }
  }

  // ==================================================================== events
  function onClick(event) {
    const target = event.target;
    if (!target || !target.closest) return;

    const exportEl = target.closest('[data-export]');
    if (exportEl) {
      event.preventDefault();
      handleExport(exportEl.getAttribute('data-export'));
      return;
    }

    const controllerEl = target.closest('[data-controller]');
    if (controllerEl) {
      event.preventDefault();
      selectController(controllerEl.getAttribute('data-controller'));
      return;
    }

    const scenarioEl = target.closest('[data-scenario]');
    if (scenarioEl) {
      event.preventDefault();
      selectScenario(scenarioEl.getAttribute('data-scenario'));
      return;
    }

    const removeEl = target.closest('[data-remove-row]');
    if (removeEl) {
      event.preventDefault();
      removeScheduleRow(removeEl);
      return;
    }

    const actionEl = target.closest('[data-action]');
    if (actionEl) {
      const action = actionEl.getAttribute('data-action');
      if (action === 'run-full') {
        event.preventDefault();
        applyAndRun();
      } else if (action === 'run-single') {
        event.preventDefault();
        runSingle();
      } else if (action === 'add-period') {
        event.preventDefault();
        addSchedulePeriod();
      } else if (action === 'load-defaults') {
        event.preventDefault();
        loadDefaultsIntoForm();
      } else if (action === 'revert-form') {
        event.preventDefault();
        revertForm();
      } else if (action === 'retry-connection') {
        event.preventDefault();
        handleRetry();
      }
      // "apply-run" is intentionally left to the form submit handler.
      return;
    }

    if (target.closest('#btn-play')) {
      event.preventDefault();
      togglePlayback();
      return;
    }

    const speedButton = target.closest('[data-live-speed]');
    if (speedButton) {
      event.preventDefault();
      state.timeline.speed = Number(speedButton.getAttribute('data-live-speed')) || 1;
      document.querySelectorAll('[data-live-speed]').forEach(function (button) {
        button.classList.toggle('is-active', button === speedButton);
      });
      if (state.timeline.playing) {
        stopPlayback();
        togglePlayback();
      }
      return;
    }

    const navEl = target.closest('[data-nav]');
    if (navEl) setActiveNav(navEl.getAttribute('data-nav'));
  }

  function onKeydown(event) {
    const target = event.target;
    if (!target) return;
    // Space/Enter on a focused chart is not interactive; nothing to do.
    if (event.key === 'Escape') {
      const alertEl = $('global-alert');
      if (alertEl && !alertEl.hidden && target.closest && target.closest('#global-alert')) {
        hideGlobalAlert();
      }
    }
  }

  function bindEvents() {
    document.addEventListener('click', onClick);
    document.addEventListener('keydown', onKeydown);

    const form = $('config-form');
    if (form) {
      form.addEventListener('submit', function (event) {
        event.preventDefault();
        applyAndRun();
      });
      form.addEventListener('input', onFormEdited);
      form.addEventListener('change', onFormEdited);
    }

    const main = $('main');
    if (main) {
      main.addEventListener('input', function (event) {
        const target = event.target;
        if (target && target.id === 'timeline-slider') onTimelineInput(target.value);
      });
    }

    global.addEventListener('hashchange', syncNavFromHash);
    global.addEventListener('scroll', onScrollThrottled, { passive: true });
    global.addEventListener('resize', onScrollThrottled, { passive: true });
  }

  function boot() {
    bindEvents();
    syncNavFromHash();
    init();
    global.setInterval(pollHealth, POLL_INTERVAL_MS);
  }

  if (document.readyState === 'loading') {
    document.addEventListener('DOMContentLoaded', boot);
  } else {
    boot();
  }
})(window);
