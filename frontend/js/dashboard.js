/*
 * Dashboard renderers, configuration form logic and export builders.
 *
 * This module contains pure presentation and form logic. Application state and
 * network orchestration live in app.js. All displayed numbers come from the
 * backend responses stored in the state object; nothing is mocked.
 */
(function (global) {
  'use strict';

  const Charts = global.Charts;
  const esc = Charts.escapeHtml;

  // =========================================================== static metadata
  const CONTROLLERS = {
    thermostat: {
      id: 'thermostat',
      short: 'Conventional thermostat',
      label: 'Thermostat',
      role: 'Baseline',
      color: Charts.PALETTE.baseline,
    },
    occupancy_aware: {
      id: 'occupancy_aware',
      short: 'Occupancy-aware controller',
      label: 'Smart controller',
      role: 'Alternative',
      color: Charts.PALETTE.alternative,
    },
  };

  const MODES = {
    heating: {
      label: 'Heating',
      color: '#dc2626',
      short: 'Below lower threshold — heater ON',
      description: 'Measured temperature is below the lower hysteresis threshold; the heater is commanded ON.',
    },
    maintaining: {
      label: 'Maintaining',
      color: '#0f766e',
      short: 'Inside band — previous ON state kept',
      description: 'Measured temperature is inside the hysteresis band; the heater stays ON because it was ON before.',
    },
    setback: {
      label: 'Setback',
      color: '#64748b',
      short: 'Unoccupied — reduced setback band',
      description: 'Unoccupied and outside the preheat window. The reduced setback band is used (heater ON only below the band).',
    },
    preheating: {
      label: 'Preheating',
      color: '#7c3aed',
      short: 'Preheat latched — occupied band',
      description: 'Unoccupied but inside the lead-time window and heating is required. The occupied band applies until occupancy starts.',
    },
    idle: {
      label: 'Idle',
      color: '#94a3b8',
      short: 'Heater OFF',
      description: 'Heater commanded OFF: measured temperature is above the upper threshold, or it is inside the band and was OFF before.',
    },
  };

  const VERDICTS = {
    energy_saved_comfort_improved: { title: 'Energy saved & comfort improved', tone: 'green' },
    energy_saved_comfort_unchanged: { title: 'Energy saved, comfort unchanged', tone: 'green' },
    energy_saved_comfort_degraded: { title: 'Energy saved, comfort degraded — trade-off', tone: 'amber' },
    energy_not_saved_comfort_improved: { title: 'No energy saved, comfort improved', tone: 'amber' },
    energy_not_saved_comfort_unchanged: { title: 'No energy saved, comfort unchanged', tone: 'slate' },
    energy_not_saved_comfort_degraded: { title: 'No energy saved, comfort degraded', tone: 'red' },
    not_comparable: { title: 'Not comparable', tone: 'slate' },
  };

  const FIELD_GROUPS = [
    {
      id: 'physical',
      title: 'Thermal plant',
      subtitle: 'Single-zone lumped-capacitance model',
      fields: [
        { path: 'physical.initial_indoor_temperature_c', label: 'Initial indoor temperature', unit: '°C', step: '0.1', hint: 'Room temperature at t = 0.' },
        { path: 'physical.thermal_resistance_k_per_w', label: 'Thermal resistance R', unit: 'K/W', step: '0.001', hint: 'Envelope resistance between room and outdoor air.' },
        { path: 'physical.thermal_capacitance_j_per_k', label: 'Thermal capacitance C', unit: 'J/K', step: '100000', hint: 'Lumped thermal mass of the room and furnishings.' },
        { path: 'physical.heater_power_w', label: 'Heater rated power P', unit: 'W', step: '50', hint: 'Maximum electrical power drawn by the heater.' },
        { path: 'physical.heater_efficiency', label: 'Heater efficiency η', unit: '', step: '0.01', hint: 'Share of electrical power delivered as heat, in (0, 1].' },
        { path: 'physical.internal_heat_gains_w', label: 'Internal heat gains Q', unit: 'W', step: '10', hint: 'Constant gains from occupants, appliances and solar.' },
      ],
    },
    {
      id: 'simulation',
      title: 'Simulation horizon',
      subtitle: 'Duration and explicit Euler time step',
      fields: [
        { path: 'simulation.duration_hours', label: 'Duration', unit: 'h', step: '1', hint: '1–168 h. Multi-day runs repeat the daily occupancy and weather patterns.' },
        { path: 'simulation.time_step_seconds', label: 'Time step Δt', unit: 's', step: '5', hint: 'Forward Euler is stable for Δt < 2·R·C.' },
      ],
    },
    {
      id: 'outdoor',
      title: 'Outdoor temperature',
      subtitle: 'Constant value or deterministic daily profile',
      fields: [
        {
          path: 'simulation.outdoor_temperature.profile',
          label: 'Profile',
          type: 'select',
          options: [
            { value: 'daily_sine', label: 'Daily cycle (cosine)' },
            { value: 'constant', label: 'Constant' },
          ],
          hint: 'Daily cycle: T_o(t) = mean + amplitude·cos(2π(hour − peak)/24).',
        },
        { path: 'simulation.outdoor_temperature.constant_temperature_c', label: 'Constant outdoor temperature', unit: '°C', step: '0.5', hint: 'Used when the profile is “Constant”.', showWhen: { path: 'simulation.outdoor_temperature.profile', equals: 'constant' } },
        { path: 'simulation.outdoor_temperature.mean_temperature_c', label: 'Daily mean temperature', unit: '°C', step: '0.5', hint: 'Mean of the daily cosine.', showWhen: { path: 'simulation.outdoor_temperature.profile', equals: 'daily_sine' } },
        { path: 'simulation.outdoor_temperature.amplitude_c', label: 'Daily amplitude', unit: 'K', step: '0.5', hint: 'Half of the peak-to-peak daily swing.', showWhen: { path: 'simulation.outdoor_temperature.profile', equals: 'daily_sine' } },
        { path: 'simulation.outdoor_temperature.peak_hour', label: 'Peak hour', unit: 'h', step: '0.5', hint: 'Clock hour of the daily maximum (24 h clock).', showWhen: { path: 'simulation.outdoor_temperature.profile', equals: 'daily_sine' } },
      ],
    },
    {
      id: 'sensor',
      title: 'Sensor model',
      subtitle: 'T_meas = T_actual + b + ε, reproducible with a seed',
      fields: [
        { path: 'simulation.sensor.noise_std_c', label: 'Noise standard deviation σ', unit: '°C', step: '0.05', hint: 'Gaussian white noise; 0 disables noise.' },
        { path: 'simulation.sensor.bias_c', label: 'Constant bias b', unit: '°C', step: '0.1', hint: 'Systematic offset added to every measurement.' },
        { path: 'simulation.sensor.seed', label: 'Random seed', unit: '', step: '1', hint: 'Same seed ⇒ identical noise sequence for every controller.' },
      ],
    },
    {
      id: 'comfort',
      title: 'Comfort band',
      subtitle: 'Evaluation only — controllers never read the comfort limits',
      fields: [
        { path: 'comfort.lower_c', label: 'Lower comfort limit', unit: '°C', step: '0.5', hint: 'Occupied comfort requires T_actual ≥ lower limit.' },
        { path: 'comfort.upper_c', label: 'Upper comfort limit', unit: '°C', step: '0.5', hint: 'Occupied comfort requires T_actual ≤ upper limit.' },
      ],
    },
    {
      id: 'thermostat',
      title: 'Strategy 1 · Conventional thermostat',
      subtitle: 'Fixed setpoint with hysteresis, blind to occupancy',
      badge: 'Baseline',
      fields: [
        { path: 'controllers.minimum_switch_interval_s', label: 'Minimum switching interval', unit: 's', step: '10', hint: 'Shared minimum time between heater switching changes for both controllers.' },
        { path: 'controllers.thermostat.setpoint_c', label: 'Setpoint', unit: '°C', step: '0.5', hint: 'Reference setpoint (displayed target); switching uses the thresholds.' },
        { path: 'controllers.thermostat.lower_threshold_c', label: 'Lower threshold (switch ON)', unit: '°C', step: '0.5', hint: 'Heater turns ON when T_meas < lower threshold.' },
        { path: 'controllers.thermostat.upper_threshold_c', label: 'Upper threshold (switch OFF)', unit: '°C', step: '0.5', hint: 'Heater turns OFF when T_meas > upper threshold.' },
      ],
    },
    {
      id: 'occupancy_aware',
      title: 'Strategy 2 · Occupancy-aware controller',
      subtitle: 'Occupancy-driven setback, scheduled preheating and hysteresis',
      badge: 'Alternative',
      fields: [
        { path: 'controllers.occupancy_aware.occupied_setpoint_c', label: 'Occupied setpoint', unit: '°C', step: '0.5', hint: 'Target while occupied and during preheating.' },
        { path: 'controllers.occupancy_aware.setback_setpoint_c', label: 'Setback setpoint', unit: '°C', step: '0.5', hint: 'Reduced target while unoccupied and outside the preheat window.' },
        { path: 'controllers.occupancy_aware.occupied_hysteresis_band_c', label: 'Occupied hysteresis half-band', unit: 'K', step: '0.1', hint: 'Switching thresholds = occupied setpoint ± half-band.' },
        { path: 'controllers.occupancy_aware.unoccupied_hysteresis_band_c', label: 'Setback hysteresis half-band', unit: 'K', step: '0.1', hint: 'Switching thresholds = setback setpoint ± half-band.' },
        { path: 'controllers.occupancy_aware.preheat_lead_time_minutes', label: 'Preheat lead time', unit: 'min', step: '10', hint: 'Earliest start before occupancy. Preheat begins when the analytical heat-up estimate needs it.' },
      ],
    },
  ];

  const RULES = {
    'physical.initial_indoor_temperature_c': { min: -20, max: 50 },
    'physical.thermal_resistance_k_per_w': { gt: 0, max: 10 },
    'physical.thermal_capacitance_j_per_k': { min: 10000, max: 1000000000 },
    'physical.heater_power_w': { min: 0, max: 20000 },
    'physical.heater_efficiency': { gt: 0, max: 1 },
    'physical.internal_heat_gains_w': { min: 0, max: 5000 },
    'simulation.duration_hours': { min: 1, max: 168 },
    'simulation.time_step_seconds': { min: 1, max: 3600 },
    'simulation.outdoor_temperature.constant_temperature_c': { min: -50, max: 50 },
    'simulation.outdoor_temperature.mean_temperature_c': { min: -50, max: 50 },
    'simulation.outdoor_temperature.amplitude_c': { min: 0, max: 30 },
    'simulation.outdoor_temperature.peak_hour': { min: 0, max: 24 },
    'simulation.sensor.noise_std_c': { min: 0, max: 5 },
    'simulation.sensor.bias_c': { min: -5, max: 5 },
    'simulation.sensor.seed': { min: 0, max: 2147483647, integer: true },
    'comfort.lower_c': { min: 5, max: 35 },
    'comfort.upper_c': { min: 5, max: 35 },
    'controllers.thermostat.setpoint_c': { min: 5, max: 35 },
    'controllers.minimum_switch_interval_s': { min: 0, max: 3600, integer: false },
    'controllers.thermostat.lower_threshold_c': { min: 5, max: 35 },
    'controllers.thermostat.upper_threshold_c': { min: 5, max: 35 },
    'controllers.occupancy_aware.occupied_setpoint_c': { min: 5, max: 35 },
    'controllers.occupancy_aware.setback_setpoint_c': { min: 5, max: 35 },
    'controllers.occupancy_aware.occupied_hysteresis_band_c': { min: 0.05, max: 5 },
    'controllers.occupancy_aware.unoccupied_hysteresis_band_c': { min: 0.05, max: 5 },
    'controllers.occupancy_aware.preheat_lead_time_minutes': { min: 0, max: 720 },
  };

  // ================================================================ small helpers
  function $(id) {
    return document.getElementById(id);
  }

  function fmt(value, digits) {
    const d = digits === undefined ? 1 : digits;
    return typeof value === 'number' && Number.isFinite(value) ? value.toFixed(d) : '—';
  }

  function signed(value, digits) {
    const d = digits === undefined ? 1 : digits;
    if (typeof value !== 'number' || !Number.isFinite(value)) return '—';
    const text = (value === 0 ? 0 : value).toFixed(d);
    return (value > 0 ? '+' : '') + text;
  }

  function isNum(value) {
    return typeof value === 'number' && Number.isFinite(value);
  }

  function clone(value) {
    return JSON.parse(JSON.stringify(value));
  }

  function getPath(object, path) {
    const parts = String(path).split('.');
    let current = object;
    for (let i = 0; i < parts.length; i += 1) {
      if (current === null || current === undefined) return undefined;
      current = current[parts[i]];
    }
    return current;
  }

  function setPath(object, path, value) {
    const parts = String(path).split('.');
    let current = object;
    for (let i = 0; i < parts.length - 1; i += 1) {
      if (typeof current[parts[i]] !== 'object' || current[parts[i]] === null) current[parts[i]] = {};
      current = current[parts[i]];
    }
    current[parts[parts.length - 1]] = value;
  }

  function humanizeKey(key) {
    const text = String(key).replace(/_/g, ' ');
    return text.charAt(0).toUpperCase() + text.slice(1);
  }

  function icon(name) {
    const icons = {
      check: '<svg viewBox="0 0 20 20" width="13" height="13" aria-hidden="true"><path d="M4 10.5l4 4 8-9" fill="none" stroke="currentColor" stroke-width="2.4" stroke-linecap="round" stroke-linejoin="round"/></svg>',
      x: '<svg viewBox="0 0 20 20" width="13" height="13" aria-hidden="true"><path d="M5 5l10 10M15 5L5 15" fill="none" stroke="currentColor" stroke-width="2.4" stroke-linecap="round"/></svg>',
      alert: '<svg viewBox="0 0 20 20" width="18" height="18" aria-hidden="true"><path d="M10 3l8 14H2z" fill="none" stroke="currentColor" stroke-width="1.8" stroke-linejoin="round"/><path d="M10 8v4M10 14.5v.5" stroke="currentColor" stroke-width="1.8" stroke-linecap="round"/></svg>',
      play: '<svg viewBox="0 0 20 20" width="15" height="15" aria-hidden="true"><path d="M6 4l10 6-10 6z" fill="currentColor"/></svg>',
      pause: '<svg viewBox="0 0 20 20" width="15" height="15" aria-hidden="true"><path d="M5 4h4v12H5zM11 4h4v12h-4z" fill="currentColor"/></svg>',
      download: '<svg viewBox="0 0 20 20" width="15" height="15" aria-hidden="true"><path d="M10 3v9m0 0l-3.5-3.5M10 12l3.5-3.5M4 16h12" fill="none" stroke="currentColor" stroke-width="1.8" stroke-linecap="round" stroke-linejoin="round"/></svg>',
    };
    return icons[name] || '';
  }

  function badge(text, tone) {
    return '<span class="badge badge-' + (tone || 'slate') + '">' + esc(text) + '</span>';
  }

  function passBadge(passed, passText, failText) {
    return passed
      ? '<span class="badge badge-green">' + icon('check') + (esc(passText || 'Pass')) + '</span>'
      : '<span class="badge badge-bad">' + icon('x') + (esc(failText || 'Fail')) + '</span>';
  }

  function kpi(label, value, unit, sub, tone) {
    return (
      '<article class="kpi' + (tone ? ' kpi--' + tone : '') + '">' +
      '<p class="kpi-label">' + esc(label) + '</p>' +
      '<p class="kpi-value">' + esc(value) + (unit ? ' <span class="kpi-unit">' + esc(unit) + '</span>' : '') + '</p>' +
      (sub ? '<p class="kpi-sub">' + esc(sub) + '</p>' : '') +
      '</article>'
    );
  }

  // ================================================================ state cards
  function loadingCard(title, message) {
    return (
      '<div class="state-card state-loading" role="status" aria-live="polite">' +
      '<span class="spinner" aria-hidden="true"></span>' +
      '<div><h3>' + esc(title) + '</h3><p>' + esc(message) + '</p></div></div>'
    );
  }

  function errorCard(title, message) {
    return (
      '<div class="state-card state-error" role="alert">' +
      '<span class="state-icon" aria-hidden="true">' + icon('alert') + '</span>' +
      '<div><h3>' + esc(title) + '</h3><p>' + esc(message || 'The backend returned an error.') + '</p></div></div>'
    );
  }

  function emptyCard(title, message) {
    return '<div class="state-card"><div><h3>' + esc(title) + '</h3><p>' + esc(message) + '</p></div></div>';
  }

  function offlineCard() {
    return (
      '<div class="state-card state-error" role="alert">' +
      '<span class="state-icon" aria-hidden="true">' + icon('alert') + '</span>' +
      '<div><h3>Backend not reachable</h3>' +
      '<p>Start the local FastAPI server (run <code>run_project.bat</code> or ' +
      '<code>python -m uvicorn app.main:app --app-dir backend --host 127.0.0.1 --port 8000</code>) ' +
      'and reload this page. The dashboard reads every value from the real backend — no mock data is shown.</p>' +
      '<p class="state-actions"><button type="button" class="btn btn-primary" data-action="retry-connection">Retry connection</button></p>' +
      '</div></div>'
    );
  }

  function pendingHtml(state, key, loadingTitle, loadingMessage) {
    const status = state.status[key];
    if (status === 'loading') return loadingCard(loadingTitle, loadingMessage);
    if (status === 'error') return errorCard('The request failed', state.errors[key] || 'The backend returned an error.');
    return emptyCard('No data yet', 'Run the full experiment to populate this section.');
  }

  // ============================================================== config form
  function buildConfigForm() {
    const container = $('config-groups');
    if (!container) return;
    container.innerHTML = FIELD_GROUPS.map(function (group) {
      const wide = group.fields.length >= 5 ? ' config-card--wide' : '';
      const badgeHtml = group.badge
        ? '<span class="badge badge-' + (group.badge === 'Baseline' ? 'slate' : 'teal') + '">' + esc(group.badge) + '</span>'
        : '';
      return (
        '<div class="card config-card' + wide + '" data-group="' + esc(group.id) + '">' +
        '<div class="card-head"><div><h3>' + esc(group.title) + '</h3>' +
        (group.subtitle ? '<p class="card-sub">' + esc(group.subtitle) + '</p>' : '') + '</div>' + badgeHtml + '</div>' +
        '<div class="field-grid">' + group.fields.map(fieldHtml).join('') + '</div>' +
        '</div>'
      );
    }).join('');
  }

  function fieldHtml(field) {
    const id = 'field-' + field.path.replace(/\./g, '-');
    const rule = RULES[field.path] || {};
    const attrs = [
      'id="' + id + '"',
      'data-path="' + esc(field.path) + '"',
      'aria-describedby="' + id + '-error"',
    ];
    let control;
    if (field.type === 'select') {
      control =
        '<select ' + attrs.join(' ') + '>' +
        field.options
          .map(function (option) {
            return '<option value="' + esc(option.value) + '">' + esc(option.label) + '</option>';
          })
          .join('') +
        '</select>';
    } else {
      control =
        '<input type="number" inputmode="decimal" autocomplete="off" step="' + esc(field.step || 'any') + '"' +
        (rule.min !== undefined ? ' min="' + rule.min + '"' : '') +
        (rule.max !== undefined ? ' max="' + rule.max + '"' : '') +
        ' ' + attrs.join(' ') + '>';
    }
    const showWhen = field.showWhen
      ? ' data-show-when="' + esc(field.showWhen.path) + '" data-show-value="' + esc(field.showWhen.equals) + '"'
      : '';
    const unitHtml = field.unit ? '<span class="unit">' + esc(field.unit) + '</span>' : '';
    return (
      '<div class="field" data-field="' + esc(field.path) + '"' + showWhen + '>' +
      '<label for="' + id + '">' + esc(field.label) + '</label>' +
      '<div class="input-wrap' + (unitHtml ? ' has-unit' : '') + '">' + control + unitHtml + '</div>' +
      (field.hint ? '<p class="hint">' + esc(field.hint) + '</p>' : '') +
      '<p class="field-error" id="' + id + '-error" data-error-for="' + esc(field.path) + '" role="alert"></p>' +
      '</div>'
    );
  }

  function populateConfigForm(config) {
    FIELD_GROUPS.forEach(function (group) {
      group.fields.forEach(function (field) {
        const input = document.querySelector('#config-form [data-path="' + field.path + '"]');
        if (!input) return;
        const value = getPath(config, field.path);
        input.value = value === null || value === undefined ? '' : String(value);
      });
    });
    renderScheduleRows(config.simulation.occupancy_schedule);
    syncOutdoorFields();
    clearFormErrors();
    renderHints(readConfigForm());
  }

  function syncOutdoorFields() {
    const form = $('config-form');
    if (!form) return;
    form.querySelectorAll('[data-show-when]').forEach(function (field) {
      const sourcePath = field.getAttribute('data-show-when');
      const expected = field.getAttribute('data-show-value');
      const source = form.querySelector('[data-path="' + sourcePath + '"]');
      const visible = Boolean(source && source.value === expected);
      field.classList.toggle('is-hidden', !visible);
    });
  }

  function scheduleRowHtml(start, end, index) {
    return (
      '<div class="schedule-row" data-schedule-row>' +
      '<span class="schedule-index" aria-hidden="true">' + (index + 1) + '</span>' +
      '<label class="schedule-field"><span>Occupied from</span>' +
      '<input type="time" step="60" data-schedule="start" value="' + esc(start || '') + '"></label>' +
      '<span class="schedule-arrow" aria-hidden="true">→</span>' +
      '<label class="schedule-field"><span>until</span>' +
      '<input type="time" step="60" data-schedule="end" value="' + esc(end || '') + '"></label>' +
      '<button type="button" class="btn btn-ghost btn-sm schedule-remove" data-remove-row>Remove</button>' +
      '</div>'
    );
  }

  function renderScheduleRows(periods) {
    const list = $('schedule-list');
    if (!list) return;
    const items = periods && periods.length ? periods : [{ start: '07:00', end: '09:00' }];
    list.innerHTML = items
      .map(function (period, index) {
        return scheduleRowHtml(period.start, period.end, index);
      })
      .join('');
    renumberSchedule();
  }

  function renumberSchedule() {
    const rows = document.querySelectorAll('#schedule-list [data-schedule-row]');
    rows.forEach(function (row, index) {
      const label = row.querySelector('.schedule-index');
      if (label) label.textContent = String(index + 1);
    });
  }

  function readSchedule() {
    const rows = Array.prototype.slice.call(document.querySelectorAll('#schedule-list [data-schedule-row]'));
    return rows.map(function (row) {
      const start = row.querySelector('[data-schedule="start"]');
      const end = row.querySelector('[data-schedule="end"]');
      return {
        start: String((start && start.value) || '').slice(0, 5),
        end: String((end && end.value) || '').slice(0, 5),
      };
    });
  }

  function readConfigForm() {
    const config = {};
    FIELD_GROUPS.forEach(function (group) {
      group.fields.forEach(function (field) {
        const input = document.querySelector('#config-form [data-path="' + field.path + '"]');
        if (!input) return;
        let value;
        if (field.type === 'select') {
          value = input.value;
        } else {
          const raw = String(input.value).trim();
          value = raw === '' ? null : Number(raw);
        }
        setPath(config, field.path, value);
      });
    });
    if (config.simulation) config.simulation.occupancy_schedule = readSchedule();
    return config;
  }

  // ------------------------------------------------------------- schedule utils
  function parseClock(text) {
    if (typeof text !== 'string') return null;
    const match = /^(\d{2}):(\d{2})$/.exec(text);
    if (!match) return null;
    const hours = Number(match[1]);
    const minutes = Number(match[2]);
    if (hours > 23 || minutes > 59) return null;
    return hours * 60 + minutes;
  }

  function scheduleIntervals(periods) {
    if (!Array.isArray(periods) || !periods.length) {
      return { error: 'Add at least one occupied period.', minutes: null };
    }
    const occupied = new Array(1440).fill(false);
    let overlap = false;
    for (let i = 0; i < periods.length; i += 1) {
      const start = parseClock(periods[i] && periods[i].start);
      const end = parseClock(periods[i] && periods[i].end);
      if (start === null || end === null) {
        return { error: 'Period ' + (i + 1) + ': enter both times as HH:MM (24-hour clock).', minutes: null };
      }
      if (start === end) {
        return { error: 'Period ' + (i + 1) + ': start and end must differ (a period may wrap past midnight).', minutes: null };
      }
      const spans = start < end ? [[start, end]] : [[start, 1440], [0, end]];
      spans.forEach(function (span) {
        for (let m = span[0]; m < span[1]; m += 1) {
          if (occupied[m]) overlap = true;
          occupied[m] = true;
        }
      });
    }
    if (overlap) return { error: 'Occupied periods must not overlap.', minutes: null };
    return { error: null, minutes: occupied };
  }

  function occupancySummary(periods) {
    const result = scheduleIntervals(periods);
    if (result.error) return null;
    const total = result.minutes.filter(Boolean).length;
    return { hours: total / 60, periods: periods.length };
  }

  function occupancySegments(periods) {
    const segments = [];
    (periods || []).forEach(function (period) {
      const start = parseClock(period.start);
      const end = parseClock(period.end);
      if (start === null || end === null || start === end) return;
      if (start < end) segments.push([start / 60, end / 60]);
      else {
        segments.push([start / 60, 24]);
        segments.push([0, end / 60]);
      }
    });
    return segments;
  }

  function occupancyBands(periods, durationHours) {
    const segments = occupancySegments(periods);
    const days = Math.max(1, Math.ceil(durationHours / 24 - 1e-9));
    const bands = [];
    for (let day = 0; day < days; day += 1) {
      segments.forEach(function (segment) {
        const from = Math.max(0, segment[0] + day * 24);
        const to = Math.min(durationHours, segment[1] + day * 24);
        if (to - from > 1e-6) bands.push({ from: from, to: to });
      });
    }
    return bands;
  }

  // ------------------------------------------------------------- time helpers
  function clockParts(totalSeconds) {
    const seconds = Math.max(0, Math.round(totalSeconds));
    const dayIndex = Math.floor(seconds / 86400) + 1;
    const within = seconds % 86400;
    const hh = Math.floor(within / 3600);
    const mm = Math.floor((within % 3600) / 60);
    return {
      day: dayIndex,
      clock: String(hh).padStart(2, '0') + ':' + String(mm).padStart(2, '0'),
    };
  }

  function timeTooltipFormatter(durationHours) {
    const multiDay = durationHours > 24 + 1e-9;
    return function (hours) {
      const parts = clockParts(hours * 3600);
      if (multiDay) return 'Day ' + parts.day + ' · ' + parts.clock;
      if (Math.abs(hours - 24) < 1e-6) return '24:00';
      return parts.clock;
    };
  }

  function timeAxis(durationHours) {
    const tooltipFormat = timeTooltipFormatter(durationHours);
    const ticks = [];
    if (!(durationHours > 0)) return { ticks: [], xLabel: 'Time', tooltipFormat: tooltipFormat };
    if (durationHours <= 24 + 1e-9) {
      let step = 4;
      if (durationHours <= 4) step = 1;
      else if (durationHours <= 8) step = 2;
      for (let h = 0; h <= durationHours + 1e-9; h += step) {
        const value = Math.min(h, durationHours);
        const totalMinutes = Math.round(value * 60);
        let label;
        if (Math.abs(value - 24) < 1e-6) label = '24:00';
        else {
          label = String(Math.floor(totalMinutes / 60)).padStart(2, '0') + ':' + String(totalMinutes % 60).padStart(2, '0');
        }
        ticks.push({ value: value, label: label });
      }
      if (ticks.length && durationHours - ticks[ticks.length - 1].value > step * 0.35) {
        const totalMinutes = Math.round(durationHours * 60);
        ticks.push({
          value: durationHours,
          label: String(Math.floor(totalMinutes / 60)).padStart(2, '0') + ':' + String(totalMinutes % 60).padStart(2, '0'),
        });
      }
      return { ticks: ticks, xLabel: 'Time of day (hh:mm)', tooltipFormat: tooltipFormat };
    }
    let step = 12;
    if (durationHours <= 36) step = 6;
    else if (durationHours <= 48) step = 8;
    else if (durationHours <= 96) step = 12;
    else step = 24;
    for (let h = 0; h <= durationHours + 1e-9; h += step) {
      ticks.push({ value: h, label: fmt(h, 0) + ' h' });
    }
    if (ticks.length < 2) ticks.push({ value: durationHours, label: fmt(durationHours, 0) + ' h' });
    return { ticks: ticks, xLabel: 'Elapsed time (h)', tooltipFormat: tooltipFormat };
  }

  // ------------------------------------------------------------- validation
  function validateConfig(config) {
    const errors = {};
    Object.keys(RULES).forEach(function (path) {
      const rule = RULES[path];
      const value = getPath(config, path);
      if (typeof value !== 'number' || !Number.isFinite(value)) {
        errors[path] = 'Enter a valid number.';
        return;
      }
      if (rule.integer && !Number.isInteger(value)) {
        errors[path] = 'Must be a whole number.';
        return;
      }
      if (rule.gt !== undefined && !(value > rule.gt)) {
        errors[path] = 'Must be greater than ' + rule.gt + '.';
        return;
      }
      if (rule.min !== undefined && value < rule.min) {
        errors[path] = 'Must be at least ' + rule.min + '.';
        return;
      }
      if (rule.max !== undefined && value > rule.max) {
        errors[path] = 'Must be at most ' + rule.max + '.';
      }
    });

    const profile = getPath(config, 'simulation.outdoor_temperature.profile');
    if (profile !== 'constant' && profile !== 'daily_sine') {
      errors['simulation.outdoor_temperature.profile'] = 'Choose a supported profile.';
    }

    const schedule = readSchedule();
    const scheduleResult = scheduleIntervals(schedule);
    if (scheduleResult.error) errors['simulation.occupancy_schedule'] = scheduleResult.error;

    const lower = getPath(config, 'comfort.lower_c');
    const upper = getPath(config, 'comfort.upper_c');
    if (isNum(lower) && isNum(upper) && lower >= upper) {
      errors['comfort.upper_c'] = 'Upper limit must be above the lower limit.';
    }

    const t = {
      setpoint: getPath(config, 'controllers.thermostat.setpoint_c'),
      lower: getPath(config, 'controllers.thermostat.lower_threshold_c'),
      upper: getPath(config, 'controllers.thermostat.upper_threshold_c'),
    };
    if (isNum(t.setpoint) && isNum(t.lower) && isNum(t.upper)) {
      if (!(t.lower < t.setpoint && t.setpoint < t.upper)) {
        errors['controllers.thermostat.setpoint_c'] = 'Thresholds must satisfy lower < setpoint < upper.';
      }
    }

    const oa = {
      occupied: getPath(config, 'controllers.occupancy_aware.occupied_setpoint_c'),
      setback: getPath(config, 'controllers.occupancy_aware.setback_setpoint_c'),
    };
    if (isNum(oa.occupied) && isNum(oa.setback) && oa.setback > oa.occupied) {
      errors['controllers.occupancy_aware.setback_setpoint_c'] = 'Setback setpoint must not exceed the occupied setpoint.';
    }

    const resistance = getPath(config, 'physical.thermal_resistance_k_per_w');
    const capacitance = getPath(config, 'physical.thermal_capacitance_j_per_k');
    const dt = getPath(config, 'simulation.time_step_seconds');
    const duration = getPath(config, 'simulation.duration_hours');
    if (isNum(resistance) && isNum(capacitance) && isNum(dt)) {
      const tau = resistance * capacitance;
      if (dt >= 2 * tau) {
        errors['simulation.time_step_seconds'] =
          'Numerically unstable: Δt must be < 2·R·C = ' + fmt(2 * tau, 0) + ' s.';
      } else if (isNum(duration) && dt > duration * 3600) {
        errors['simulation.time_step_seconds'] =
          'Time step must not exceed the total duration (' + fmt(duration * 3600, 0) + ' s).';
      }
    }

    return errors;
  }

  function clearFormErrors() {
    const form = $('config-form');
    if (form) {
      form.querySelectorAll('.field-error').forEach(function (node) {
        node.textContent = '';
      });
      form.querySelectorAll('.field.has-error').forEach(function (node) {
        node.classList.remove('has-error');
      });
    }
    const scheduleError = $('schedule-error');
    if (scheduleError) {
      scheduleError.textContent = '';
      scheduleError.hidden = true;
    }
    const general = $('form-general-error');
    if (general) {
      general.textContent = '';
      general.hidden = true;
    }
  }

  function showFormErrors(errors) {
    clearFormErrors();
    const general = [];
    Object.keys(errors || {}).forEach(function (path) {
      const message = errors[path];
      if (path === 'simulation.occupancy_schedule') {
        const scheduleError = $('schedule-error');
        if (scheduleError) {
          scheduleError.textContent = message;
          scheduleError.hidden = false;
        }
        return;
      }
      const target = document.querySelector('#config-form [data-error-for="' + path + '"]');
      if (target) {
        target.textContent = message;
        const field = target.closest('.field');
        if (field) field.classList.add('has-error');
      } else {
        general.push(message);
      }
    });
    const generalEl = $('form-general-error');
    if (generalEl) {
      generalEl.textContent = general.join(' ');
      generalEl.hidden = general.length === 0;
    }
    return Object.keys(errors || {}).length;
  }

  function mapServerErrors(apiError) {
    const errors = {};
    ((apiError && apiError.errors) || []).forEach(function (item) {
      const key = String(item.field || '').replace(/^config\./, '');
      errors[key || '_general'] = item.message;
    });
    return errors;
  }

  // ------------------------------------------------------------------- hints
  function renderHints(config) {
    const container = $('hints-grid');
    if (!container) return;
    const items = [];
    const p = config.physical || {};
    const sim = config.simulation || {};
    const outdoor = sim.outdoor_temperature || {};
    const comfort = config.comfort || {};
    const sensor = sim.sensor || {};
    const oa = (config.controllers && config.controllers.occupancy_aware) || {};
    const R = p.thermal_resistance_k_per_w;
    const C = p.thermal_capacitance_j_per_k;
    const Ph = p.heater_power_w;
    const eta = p.heater_efficiency;
    const Qint = p.internal_heat_gains_w;
    const dt = sim.time_step_seconds;
    const duration = sim.duration_hours;

    // 1. time constant
    if (isNum(R) && isNum(C) && R > 0 && C > 0) {
      const tau = R * C;
      items.push({
        label: 'Thermal time constant τ = R·C',
        value: fmt(tau, 0) + ' s = ' + fmt(tau / 3600, 1) + ' h',
        note: 'Time to close 63.2 % of the gap to equilibrium.',
        tone: 'neutral',
      });

      // 2. numerical stability
      if (isNum(dt)) {
        const stable = dt > 0 && dt < 2 * tau;
        items.push({
          label: 'Explicit Euler stability',
          value: stable ? 'Stable' : 'Unstable',
          note: 'Δt = ' + fmt(dt, 0) + ' s must be < 2τ = ' + fmt(2 * tau, 0) + ' s.',
          tone: stable ? 'ok' : 'bad',
        });
      }
    }

    // 3. number of steps
    if (isNum(duration) && isNum(dt) && duration > 0 && dt > 0 && dt <= duration * 3600) {
      const total = duration * 3600;
      const steps = Math.ceil(total / dt - 1e-9);
      const remainder = total - Math.floor(total / dt + 1e-9) * dt;
      const hasPartial = remainder > 1e-6 && remainder > 0.5;
      items.push({
        label: 'Simulation steps',
        value: steps.toLocaleString('en-US') + ' steps',
        note: hasPartial
          ? 'Includes a final partial step of ' + fmt(remainder, 1) + ' s.'
          : 'Every step has the same length Δt.',
        tone: 'neutral',
      });
    }

    // 4. equilibria at the mean outdoor temperature
    const meanOutdoor = outdoor.profile === 'constant' ? outdoor.constant_temperature_c : outdoor.mean_temperature_c;
    if (isNum(meanOutdoor) && isNum(R) && isNum(Ph) && isNum(eta) && isNum(Qint)) {
      const eqOff = meanOutdoor + R * Qint;
      const eqOn = eqOff + R * eta * Ph;
      const lower = comfort.lower_c;
      let tone = 'neutral';
      let note = 'Steady state with heater OFF / ON at outdoor mean ' + fmt(meanOutdoor, 1) + ' °C.';
      if (isNum(lower) && eqOn < lower) {
        tone = 'warn';
        note += ' Even full heating stays below the lower comfort limit.';
      }
      items.push({
        label: 'Equilibrium temperatures',
        value: 'OFF ' + fmt(eqOff, 1) + ' °C · ON ' + fmt(eqOn, 1) + ' °C',
        note: note,
        tone: tone,
      });
    }

    // 5. occupancy
    const occ = occupancySummary(sim.occupancy_schedule);
    if (occ) {
      items.push({
        label: 'Occupancy schedule',
        value: fmt(occ.hours, 1) + ' h/day · ' + occ.periods + (occ.periods === 1 ? ' period' : ' periods'),
        note: 'The daily pattern repeats on every simulated day.',
        tone: 'neutral',
      });
    } else {
      items.push({
        label: 'Occupancy schedule',
        value: 'Invalid',
        note: scheduleIntervals(sim.occupancy_schedule).error || 'Check the occupied periods.',
        tone: 'bad',
      });
    }

    // 6. preheat estimate
    if (
      isNum(meanOutdoor) && isNum(R) && isNum(C) && isNum(Ph) && isNum(eta) && isNum(Qint) &&
      isNum(oa.occupied_setpoint_c) && isNum(oa.setback_setpoint_c) && isNum(oa.preheat_lead_time_minutes)
    ) {
      const target = oa.occupied_setpoint_c;
      const startTemp = oa.setback_setpoint_c;
      const leadHours = oa.preheat_lead_time_minutes / 60;
      const eqMax = meanOutdoor + R * (eta * Ph + Qint);
      if (eqMax <= target) {
        items.push({
          label: 'Preheat capability',
          value: 'Target unreachable',
          note: 'Max steady-state ' + fmt(eqMax, 1) + ' °C ≤ occupied setpoint ' + fmt(target, 1) + ' °C at ' + fmt(meanOutdoor, 1) + ' °C outdoors.',
          tone: 'bad',
        });
      } else if (startTemp >= target) {
        items.push({
          label: 'Preheat capability',
          value: 'No heating needed',
          note: 'The setback setpoint is already at or above the occupied setpoint.',
          tone: 'ok',
        });
      } else {
        const heatUpHours = (R * C * Math.log((eqMax - startTemp) / (eqMax - target))) / 3600;
        const enough = leadHours >= heatUpHours;
        items.push({
          label: 'Preheat capability',
          value: fmt(heatUpHours, 1) + ' h full heat-up',
          note:
            'From ' + fmt(startTemp, 1) + ' °C to ' + fmt(target, 1) + ' °C at ' + fmt(meanOutdoor, 1) + ' °C outdoors. ' +
            'Lead window ' + fmt(leadHours, 1) + ' h is ' + (enough ? 'long enough.' : 'shorter — preheat starts at the window and may not reach the setpoint by arrival.'),
          tone: enough ? 'ok' : 'warn',
        });
      }
    }

    // 7. sensor
    if (isNum(sensor.noise_std_c) && isNum(sensor.bias_c) && isNum(sensor.seed)) {
      const noisy = sensor.noise_std_c > 0 || sensor.bias_c !== 0;
      items.push({
        label: 'Sensor reading',
        value: 'σ ' + fmt(sensor.noise_std_c, 2) + ' °C · bias ' + signed(sensor.bias_c, 2) + ' °C',
        note: 'T_meas = T_actual + b + ε, ε ~ N(0, σ²), seed ' + fmt(sensor.seed, 0) + '.',
        tone: noisy ? 'warn' : 'neutral',
      });
    }

    container.innerHTML = items
      .map(function (item) {
        return (
          '<div class="hint-tile hint-tile--' + item.tone + '">' +
          '<p class="hint-label">' + esc(item.label) + '</p>' +
          '<p class="hint-value">' + esc(item.value) + '</p>' +
          '<p class="hint-note">' + esc(item.note) + '</p>' +
          '</div>'
        );
      })
      .join('');
  }

  // ---------------------------------------------------------------- scenarios
  function scenarioMeta(config) {
    const outdoor = config.simulation.outdoor_temperature;
    const weather =
      outdoor.profile === 'constant'
        ? 'Outdoor ' + fmt(outdoor.constant_temperature_c, 1) + ' °C constant'
        : 'Outdoor ' + fmt(outdoor.mean_temperature_c, 1) + ' °C ± ' + fmt(outdoor.amplitude_c, 1) + ' K';
    return [
      fmt(config.simulation.duration_hours, 0) + ' h · Δt ' + fmt(config.simulation.time_step_seconds, 0) + ' s',
      weather,
      'Lead ' + fmt(config.controllers.occupancy_aware.preheat_lead_time_minutes, 0) + ' min',
    ];
  }

  function renderScenarioList(state) {
    const container = $('scenario-list');
    if (!container) return;
    if (!state.scenarios || !state.scenarios.length) {
      container.innerHTML = '<p class="muted">Scenarios are loaded from the backend.</p>';
      return;
    }
    const busy = state.busy.full || state.busy.single || state.online === false;
    container.innerHTML = state.scenarios
      .map(function (scenario) {
        const applied = state.activeScenarioId === scenario.id && state.status.comparison === 'success';
        const active = applied && !state.formDirty;
        const tail = active
          ? '<span class="badge badge-teal">Active</span>'
          : applied && state.formDirty
            ? '<span class="scenario-run">Modified · rerun →</span>'
            : '<span class="scenario-run">Load &amp; run →</span>';
        return (
          '<button type="button" class="scenario-btn' + (active ? ' is-active' : '') + '" data-scenario="' + esc(scenario.id) + '"' +
          (busy ? ' disabled' : '') + ' aria-pressed="' + active + '">' +
          '<span class="scenario-top"><span class="scenario-name">' + esc(scenario.name) + '</span>' + tail + '</span>' +
          '<span class="scenario-desc">' + esc(scenario.description) + '</span>' +
          '<span class="scenario-meta">' +
          scenarioMeta(scenario.config)
            .map(function (item) {
              return '<span>' + esc(item) + '</span>';
            })
            .join('') +
          '</span></button>'
        );
      })
      .join('');
  }

  // ================================================================ chart builders
  function pairs(xs, ys, transform) {
    const out = new Array(xs.length);
    for (let i = 0; i < xs.length; i += 1) {
      out[i] = [xs[i], transform ? transform(ys[i]) : ys[i]];
    }
    return out;
  }

  function verdictInfo(verdict) {
    return VERDICTS[verdict] || { title: humanizeKey(verdict || 'unknown'), tone: 'slate' };
  }

  function verdictCard(c) {
    const info = verdictInfo(c.summary.verdict);
    return (
      '<div class="verdict verdict--' + info.tone + '">' +
      '<div class="verdict-top"><span class="badge badge-' + info.tone + '">' + esc(info.title) + '</span>' +
      '<span class="verdict-code">verdict: ' + esc(c.summary.verdict) + '</span></div>' +
      '<p class="verdict-main">' + esc(c.summary.overall_statement) + '</p>' +
      '<div class="verdict-grid">' +
      '<div><p class="verdict-label">Energy</p><p>' + esc(c.summary.energy_statement) + '</p></div>' +
      '<div><p class="verdict-label">Occupied comfort</p><p>' + esc(c.summary.comfort_statement) + '</p></div>' +
      '</div>' +
      '<ul class="verdict-notes">' +
      c.summary.notes.map(function (note) { return '<li>' + esc(note) + '</li>'; }).join('') +
      '</ul></div>'
    );
  }

  function configChips(cfg) {
    const s = cfg.simulation;
    const p = cfg.physical;
    const o = s.outdoor_temperature;
    const oa = cfg.controllers.occupancy_aware;
    const occ = occupancySummary(s.occupancy_schedule);
    const items = [
      o.profile === 'constant'
        ? 'Outdoor ' + fmt(o.constant_temperature_c, 1) + ' °C (constant)'
        : 'Outdoor ' + fmt(o.mean_temperature_c, 1) + ' °C ± ' + fmt(o.amplitude_c, 1) + ' K, peak ' + fmt(o.peak_hour, 0) + ':00',
      fmt(s.duration_hours, 0) + ' h horizon · Δt ' + fmt(s.time_step_seconds, 0) + ' s',
      occ
        ? fmt(occ.hours, 1) + ' occupied h/day · ' + occ.periods + (occ.periods === 1 ? ' period' : ' periods')
        : 'Occupancy schedule',
      'Preheat lead ' + fmt(oa.preheat_lead_time_minutes, 0) + ' min',
      s.sensor.noise_std_c === 0 && s.sensor.bias_c === 0
        ? 'Sensor ideal'
        : 'Sensor σ ' + fmt(s.sensor.noise_std_c, 2) + ' °C · bias ' + signed(s.sensor.bias_c, 2) + ' °C',
      'Comfort ' + fmt(cfg.comfort.lower_c, 1) + '–' + fmt(cfg.comfort.upper_c, 1) + ' °C',
      'R ' + fmt(p.thermal_resistance_k_per_w, 3) + ' K/W · C ' + fmt(p.thermal_capacitance_j_per_k / 1e6, 2) + ' MJ/K · P ' + fmt(p.heater_power_w, 0) + ' W',
    ];
    return items
      .map(function (text) { return '<span class="chip chip-outline">' + esc(text) + '</span>'; })
      .join('');
  }

  function energyBarConfig(c, extra) {
    const e = c.energy_comparison;
    return Object.assign(
      {
        title: 'Electrical energy consumption',
        subtitle: 'Primary energy metric · lower is better',
        categories: ['Conventional thermostat\n(baseline)', 'Occupancy-aware\ncontroller'],
        colorByCategory: true,
        groups: [
          {
            name: 'Electrical energy',
            colors: [Charts.PALETTE.baseline, Charts.PALETTE.alternative],
            values: [e.baseline_energy_kwh, e.alternative_energy_kwh],
          },
        ],
        xLabel: 'Controller',
        yLabel: 'Electrical energy (kWh)',
        tooltipUnit: 'kWh',
        valueFormat: function (v) { return fmt(v, 2); },
        valueLabelFormat: function (v) { return fmt(v, 1); },
        height: 290,
      },
      extra || {}
    );
  }

  function comfortBarConfig(c, extra) {
    const cmf = c.comfort_comparison;
    return Object.assign(
      {
        title: 'Occupied comfort',
        subtitle: 'Share of occupied time inside the comfort band · higher is better',
        categories: ['Conventional thermostat\n(baseline)', 'Occupancy-aware\ncontroller'],
        colorByCategory: true,
        groups: [
          {
            name: 'Occupied comfort',
            colors: [Charts.PALETTE.baseline, Charts.PALETTE.alternative],
            values: [cmf.baseline_occupied_comfort_percent, cmf.alternative_occupied_comfort_percent],
          },
        ],
        xLabel: 'Controller',
        yLabel: 'Occupied comfort (%)',
        yMax: 100,
        yTicks: [0, 20, 40, 60, 80, 100],
        tooltipUnit: '%',
        valueFormat: function (v) { return fmt(v, 1); },
        valueLabelFormat: function (v) { return fmt(v, 1) + '%'; },
        height: 290,
      },
      extra || {}
    );
  }

  function discomfortBarConfig(c, extra) {
    const cmf = c.comfort_comparison;
    return Object.assign(
      {
        title: 'Occupied discomfort duration',
        subtitle: 'Occupied time outside the comfort band · lower is better',
        categories: ['Conventional thermostat\n(baseline)', 'Occupancy-aware\ncontroller'],
        colorByCategory: true,
        groups: [
          {
            name: 'Occupied discomfort',
            colors: [Charts.PALETTE.baseline, Charts.PALETTE.alternative],
            values: [cmf.baseline_discomfort_seconds / 3600, cmf.alternative_discomfort_seconds / 3600],
          },
        ],
        xLabel: 'Controller',
        yLabel: 'Occupied discomfort (h)',
        tooltipUnit: 'h',
        valueFormat: function (v) { return fmt(v, 2); },
        valueLabelFormat: function (v) { return fmt(v, 2); },
        height: 290,
      },
      extra || {}
    );
  }

  function comparisonTempConfig(c) {
    const cfg = c.config;
    const duration = cfg.simulation.duration_hours;
    const time = timeAxis(duration);
    return {
      title: 'Indoor temperature: both controllers',
      subtitle: 'Actual room temperature with comfort band and occupied periods',
      xDomain: [0, duration],
      xTicks: time.ticks,
      xTooltipFormat: time.tooltipFormat,
      xLabel: time.xLabel,
      yLabel: 'Temperature (°C)',
      tooltipValueFormat: function (v) { return fmt(v, 2) + ' °C'; },
      bands: occupancyBands(cfg.simulation.occupancy_schedule, duration),
      yBands: [{ from: cfg.comfort.lower_c, to: cfg.comfort.upper_c, color: Charts.PALETTE.comfortBand }],
      legendExtras: [
        { label: 'Occupied period', color: Charts.PALETTE.occupiedBand, type: 'band' },
        { label: 'Comfort band', color: Charts.PALETTE.comfortBand, type: 'band' },
      ],
      series: [
        {
          name: 'Conventional thermostat',
          color: Charts.PALETTE.baseline,
          data: pairs(c.baseline.series.time_hours, c.baseline.series.indoor_temperature_c),
          width: 2.1,
        },
        {
          name: 'Occupancy-aware controller',
          color: Charts.PALETTE.alternative,
          data: pairs(c.alternative.series.time_hours, c.alternative.series.indoor_temperature_c),
          width: 2.3,
        },
      ],
      height: 330,
    };
  }

  function comparisonCumulativeConfig(c) {
    const cfg = c.config;
    const duration = cfg.simulation.duration_hours;
    const time = timeAxis(duration);
    return {
      title: 'Cumulative electrical energy',
      subtitle: 'Electrical energy accumulated over the simulated horizon',
      xDomain: [0, duration],
      xTicks: time.ticks,
      xTooltipFormat: time.tooltipFormat,
      xLabel: time.xLabel,
      yLabel: 'Cumulative electrical energy (kWh)',
      tooltipValueFormat: function (v) { return fmt(v, 2) + ' kWh'; },
      yIncludeZero: true,
      bands: occupancyBands(cfg.simulation.occupancy_schedule, duration),
      legendExtras: [{ label: 'Occupied period', color: Charts.PALETTE.occupiedBand, type: 'band' }],
      series: [
        {
          name: 'Conventional thermostat',
          color: Charts.PALETTE.baseline,
          data: pairs(c.baseline.series.time_hours, c.baseline.series.cumulative_energy_kwh),
          width: 2.1,
        },
        {
          name: 'Occupancy-aware controller',
          color: Charts.PALETTE.alternative,
          data: pairs(c.alternative.series.time_hours, c.alternative.series.cumulative_energy_kwh),
          width: 2.3,
        },
      ],
      height: 300,
    };
  }

  // ================================================================== overview
  function renderOverview(state) {
    const el = $('overview-content');
    if (!el) return;
    if (!state.comparison) {
      el.innerHTML = pendingHtml(
        state,
        'comparison',
        'Running the experiment…',
        'Simulating both controllers, validating the model and running the robustness experiments.'
      );
      return;
    }
    const c = state.comparison;
    const e = c.energy_comparison;
    const cmf = c.comfort_comparison;
    const saving = e.energy_saving_percent;
    const savingTone = saving === null ? 'slate' : saving > 0.05 ? 'green' : saving < -0.05 ? 'red' : 'slate';
    const comfortDelta = cmf.comfort_difference_percentage_points;
    const comfortTone = comfortDelta === null ? 'slate' : comfortDelta > 0.05 ? 'green' : comfortDelta < -0.05 ? 'red' : 'slate';
    const altMetrics = c.alternative.metrics;
    const baseMetrics = c.baseline.metrics;
    const lead = c.config.controllers.occupancy_aware.preheat_lead_time_minutes;
    const tauHours = c.config.physical.thermal_resistance_k_per_w * c.config.physical.thermal_capacitance_j_per_k / 3600;

    const kpis =
      '<div class="kpi-grid">' +
      kpi('Baseline energy · thermostat', fmt(e.baseline_energy_kwh, 2), 'kWh', 'Fixed ' + fmt(c.config.controllers.thermostat.setpoint_c, 1) + ' °C target, occupancy-blind', 'slate') +
      kpi('Smart controller energy', fmt(e.alternative_energy_kwh, 2), 'kWh', 'Occupancy-aware · preheat lead ' + fmt(lead, 0) + ' min', 'teal') +
      kpi('Electrical energy saving', saving === null ? 'n/a' : fmt(saving, 1), saving === null ? '' : '%', 'Difference: ' + fmt(e.energy_difference_kwh, 2) + ' kWh (baseline − smart)', savingTone) +
      kpi('Baseline occupied comfort', fmt(cmf.baseline_occupied_comfort_percent, 1), '%', 'Discomfort ' + fmt(cmf.baseline_discomfort_seconds / 3600, 2) + ' h of ' + fmt(baseMetrics.occupied_hours, 1) + ' occupied h', 'slate') +
      kpi('Smart occupied comfort', fmt(cmf.alternative_occupied_comfort_percent, 1), '%', 'Discomfort ' + fmt(cmf.alternative_discomfort_seconds / 3600, 2) + ' h of ' + fmt(altMetrics.occupied_hours, 1) + ' occupied h', 'teal') +
      kpi('Comfort change', comfortDelta === null ? 'n/a' : signed(comfortDelta, 1), comfortDelta === null ? '' : 'pp', 'Smart minus baseline · band ' + fmt(cmf.comfort_lower_c, 1) + '–' + fmt(cmf.comfort_upper_c, 1) + ' °C', comfortTone) +
      '</div>';

    const v = state.validation;
    const r = state.robustness;
    const validationText = v
      ? v.status === 'passed'
        ? 'Validation passed: ' + v.summary_counts.physical_checks_passed + '/' + v.summary_counts.physical_checks_total + ' physical checks, analytical error within ' + fmt(v.analytical_comparison.tolerance_c, 2) + ' K, and discretisation error shrinks with Δt.'
        : 'Validation failed — inspect the Validation section for the failing checks.'
      : 'Validation results are not available yet.';
    const robustnessText = r
      ? 'Power limit respected in all runs: ' + (r.power_limitation.all_power_limits_respected ? 'yes' : 'no') + '. Sensor noise uses seed ' + r.sensor_noise.seed + ' for both controllers.'
      : 'Robustness results are not available yet.';

    el.innerHTML =
      '<div class="home-hero">' +
      '<div class="card home-house-card"><svg class="animated-house" viewBox="0 0 360 220" role="img" aria-label="Animated thermal comfort house">' +
      '<path d="M55 105l125-78 125 78" fill="#94a3b8"/><rect x="75" y="105" width="210" height="92" rx="12" fill="#dbeafe"/><rect x="105" y="125" width="55" height="72" fill="#fff"/><rect x="205" y="125" width="55" height="72" fill="#fff"/>' +
      '<circle cx="180" cy="150" r="24" fill="#fef3c7" class="house-sun"/><path d="M180 126v48M156 150h48" stroke="#f59e0b" stroke-width="5" class="house-sun"/>' +
      '<g class="home-heat-arrows"><path d="M180 188v-55" stroke="#f97316" stroke-width="7" stroke-linecap="round"/><path d="M160 188v-38" stroke="#fb923c" stroke-width="5" stroke-linecap="round"/></g>' +
      '</svg></div>' +
      '<div class="card home-summary-card"><p class="eyebrow">Latest full result</p><h3>' + esc(c.summary.overall_statement) + '</h3>' +
      (comfortTone === 'red' || comfortDelta < -0.05
        ? '<div class="loss-banner"><strong>Smart comfort loss:</strong> ' + signed(comfortDelta, 1) + ' pp vs the thermostat; ' + fmt(cmf.alternative_discomfort_hours, 2) + ' occupied hours outside the comfort band.</div>'
        : '<p class="card-sub">Smart minus baseline comfort: ' + signed(comfortDelta, 1) + ' percentage points.</p>') +
      '</div></div>' +
      kpis +
      verdictCard(c) +
      '<div class="grid grid-2">' +
      '<div class="card chart-card"><div class="chart-mount" id="overview-energy-chart"></div></div>' +
      '<div class="card chart-card"><div class="chart-mount" id="overview-comfort-chart"></div></div>' +
      '</div>' +
      '<div class="card">' +
      '<div class="card-head"><div><h3>Active experiment</h3><p class="card-sub">Parameters applied to every result on this page.</p></div>' +
      (state.scenarioLabel ? '<span class="badge badge-teal">' + esc(state.scenarioLabel) + '</span>' : '<span class="badge badge-slate">Custom configuration</span>') +
      '</div><div class="chip-row">' + configChips(c.config) + '</div></div>' +
      '<div class="grid grid-3">' +
      '<div class="card info-card"><p class="eyebrow">1 · Physical model</p><h3>Single-zone thermal plant</h3>' +
      '<p>C dT<sub>i</sub>/dt = (T<sub>o</sub> − T<sub>i</sub>)/R + η·P<sub>h</sub>·u + Q<sub>int</sub>, integrated with Forward Euler at Δt = ' + fmt(c.config.simulation.time_step_seconds, 0) + ' s.</p>' +
      '<p class="muted">Thermal time constant τ = R·C = ' + fmt(tauHours, 1) + ' h. Controllers only ever read the measured temperature; the plant is the only place where temperature changes.</p></div>' +
      '<div class="card info-card"><p class="eyebrow">2 · Controllers</p><h3>Two strategies, one test bench</h3>' +
      '<p><strong>Baseline:</strong> fixed ' + fmt(c.config.controllers.thermostat.setpoint_c, 1) + ' °C thermostat with hysteresis (' + fmt(c.config.controllers.thermostat.lower_threshold_c, 1) + ' / ' + fmt(c.config.controllers.thermostat.upper_threshold_c, 1) + ' °C).</p>' +
      '<p><strong>Alternative:</strong> occupied ' + fmt(c.config.controllers.occupancy_aware.occupied_setpoint_c, 1) + ' °C, setback ' + fmt(c.config.controllers.occupancy_aware.setback_setpoint_c, 1) + ' °C, preheat lead ' + fmt(lead, 0) + ' min, analytical heat-up estimate.</p>' +
      '<p class="muted">Both run on identical plant, weather, occupancy, sensor and time grid.</p></div>' +
      '<div class="card info-card"><p class="eyebrow">3 · Verification</p><h3>Validated and stress-tested</h3>' +
      '<p>' + esc(validationText) + '</p><p>' + esc(robustnessText) + '</p>' +
      '<p class="muted">Results are reported as a trade-off: energy savings are never labelled an overall improvement when occupied comfort degrades.</p></div>' +
      '</div>';

    Charts.renderBarChart($('overview-energy-chart'), energyBarConfig(c, { height: 280 }));
    Charts.renderBarChart($('overview-comfort-chart'), comfortBarConfig(c, { height: 280 }));
  }

  // ================================================================== controls
  function parameterTile(label, value) {
    return '<div class="param"><span>' + esc(label) + '</span><strong>' + esc(value) + '</strong></div>';
  }

  function renderControls(state) {
    const el = $('controls-content');
    if (!el) return;
    const cfg = state.config || state.defaultConfig;
    if (!cfg) {
      el.innerHTML = loadingCard('Loading controller settings…', 'Controller parameters come from the validated backend configuration.');
      return;
    }
    const t = cfg.controllers.thermostat;
    const oa = cfg.controllers.occupancy_aware;
    const p = cfg.physical;
    const maxThermal = p.heater_efficiency * p.heater_power_w;
    const active = state.activeController;
    const busy = state.busy;
    const singleDisabled = busy.single || busy.full || state.online === false ? ' disabled' : '';

    const thermostatCard =
      '<article class="card controller-card' + (active === 'thermostat' ? ' is-selected' : '') + '">' +
      '<div class="card-head"><div><p class="eyebrow">Strategy 1 · Baseline</p><h3>Conventional thermostat</h3></div><span class="badge badge-slate">Occupancy-blind</span></div>' +
      '<p class="card-lead">A fixed-setpoint thermostat with a hysteresis band. It uses only the measured temperature and remembers its own previous switching state inside the band.</p>' +
      '<div class="param-grid">' +
      parameterTile('Setpoint', fmt(t.setpoint_c, 1) + ' °C') +
      parameterTile('Switch ON below', fmt(t.lower_threshold_c, 1) + ' °C') +
      parameterTile('Switch OFF above', fmt(t.upper_threshold_c, 1) + ' °C') +
      '</div>' +
      '<div class="band-row">' +
      '<div class="band-cell band-cell--on"><span>Heater ON</span><strong>T_meas &lt; ' + fmt(t.lower_threshold_c, 1) + ' °C</strong></div>' +
      '<div class="band-cell band-cell--hold"><span>Hysteresis band</span><strong>Hold previous state</strong></div>' +
      '<div class="band-cell band-cell--off"><span>Heater OFF</span><strong>T_meas &gt; ' + fmt(t.upper_threshold_c, 1) + ' °C</strong></div>' +
      '</div>' +
      '<ul class="rule-list">' +
      '<li>Target is fixed at ' + fmt(t.setpoint_c, 1) + ' °C around the clock — occupancy and weather are ignored.</li>' +
      '<li>Results in mode <em>heating</em> (below lower threshold), <em>maintaining</em> (inside band, was ON) or <em>idle</em> (OFF).</li>' +
      '<li>Provides the baseline for electrical energy and occupied comfort comparisons.</li>' +
      '</ul></article>';

    const occupancyCard =
      '<article class="card controller-card' + (active === 'occupancy_aware' ? ' is-selected' : '') + '">' +
      '<div class="card-head"><div><p class="eyebrow">Strategy 2 · Alternative</p><h3>Occupancy-aware controller</h3></div><span class="badge badge-teal">Occupancy-aware</span></div>' +
      '<p class="card-lead">A rule-based controller that lowers the target while the room is empty and preheats ahead of occupancy using the analytical heat-up time of the thermal model.</p>' +
      '<div class="param-grid">' +
      parameterTile('Occupied setpoint', fmt(oa.occupied_setpoint_c, 1) + ' °C') +
      parameterTile('Setback setpoint', fmt(oa.setback_setpoint_c, 1) + ' °C') +
      parameterTile('Preheat lead time', fmt(oa.preheat_lead_time_minutes, 0) + ' min') +
      parameterTile('Occupied band', fmt(oa.occupied_setpoint_c - oa.occupied_hysteresis_band_c, 2) + ' – ' + fmt(oa.occupied_setpoint_c + oa.occupied_hysteresis_band_c, 2) + ' °C') +
      parameterTile('Setback band', fmt(oa.setback_setpoint_c - oa.unoccupied_hysteresis_band_c, 2) + ' – ' + fmt(oa.setback_setpoint_c + oa.unoccupied_hysteresis_band_c, 2) + ' °C') +
      parameterTile('Max heater heat', fmt(maxThermal, 0) + ' W') +
      '</div>' +
      '<div class="band-row band-row--two">' +
      '<div class="band-cell band-cell--setback"><span>Unoccupied · outside window</span><strong>Setback ' + fmt(oa.setback_setpoint_c, 1) + ' °C ± ' + fmt(oa.unoccupied_hysteresis_band_c, 1) + ' K</strong></div>' +
      '<div class="band-cell band-cell--occupied"><span>Occupied / preheating</span><strong>Occupied ' + fmt(oa.occupied_setpoint_c, 1) + ' °C ± ' + fmt(oa.occupied_hysteresis_band_c, 1) + ' K</strong></div>' +
      '</div>' +
      '<ul class="rule-list">' +
      '<li><strong>Occupied:</strong> use the occupied hysteresis band; clear the preheat latch.</li>' +
      '<li><strong>Unoccupied, inside the lead-time window:</strong> estimate the heat-up time from the measured temperature to the occupied setpoint at current outdoor temperature and full heater power. Start preheating if the estimate is at least the time remaining — or if the target is unreachable.</li>' +
      '<li><strong>Preheating:</strong> latch the occupied band and target until occupancy begins. If the target is unreachable, keep heating at full power and flag the decision.</li>' +
      '<li><strong>Otherwise:</strong> use the setback band. The controller never sets room temperature directly — its command is only ON/OFF.</li>' +
      '</ul></article>';

    const seg =
      ['occupancy_aware', 'thermostat']
        .map(function (id) {
          return (
            '<button type="button" class="seg-btn' + (id === active ? ' is-active' : '') + '" data-controller="' + id + '" aria-pressed="' + (id === active) + '">' +
            esc(CONTROLLERS[id].short) + '</button>'
          );
        })
        .join('');

    let liveSummary;
    if (state.live) {
      const m = state.live.metrics;
      liveSummary =
        '<div class="live-summary-grid">' +
        '<div><span>Controller in live view</span><strong>' + esc(state.live.controller_name) + '</strong></div>' +
        '<div><span>Electrical energy</span><strong>' + fmt(m.total_electrical_energy_kwh, 2) + ' kWh</strong></div>' +
        '<div><span>Occupied comfort</span><strong>' + fmt(m.occupied_comfort_percent, 1) + ' %</strong></div>' +
        '<div><span>Heater activations</span><strong>' + fmt(m.heater_activation_count, 0) + '</strong></div>' +
        '</div>';
    } else {
      liveSummary = '<p class="muted">No live simulation result yet.</p>';
    }

    let singleStatus;
    if (busy.single) singleStatus = 'Running a single simulation…';
    else if (state.status.simulation === 'error' && state.errors.simulation && state.liveSource !== 'single') {
      singleStatus =
        'The last single simulation failed: ' + state.errors.simulation +
        ' The live view still shows the previous result; adjust the form and try again.';
    } else if (state.liveSource === 'single') {
      singleStatus = state.live
        ? 'Live view shows a single-controller run (POST /api/simulate).' +
          (state.formDirty || state.singleStale ? ' The form has changed since that run.' : '') +
          ' Comparison, validation, robustness and the full-experiment exports still reflect the last full experiment.'
        : 'The last single simulation failed: ' + (state.errors.simulation || 'unknown error') + '.';
    } else if (state.live) {
      singleStatus =
        (state.formDirty ? 'The form has unsaved changes that are not part of the last full experiment. ' : '') +
        'Live view currently mirrors the last full comparison run. Use “Run single simulation” to test the current form values with one controller only.';
    } else {
      singleStatus = 'Run a single simulation to preview the current form values in Live visualization.';
    }

    const modeLegend = Object.keys(MODES)
      .map(function (key) {
        const mode = MODES[key];
        return (
          '<div class="mode-item"><span class="mode-dot" style="background:' + mode.color + '"></span>' +
          '<div><p class="mode-name">' + esc(mode.label) + '</p><p class="mode-desc">' + esc(mode.description) + '</p></div></div>'
        );
      })
      .join('');

    el.innerHTML =
      '<div class="grid grid-2">' + thermostatCard + occupancyCard + '</div>' +
      '<div class="card">' +
      '<div class="card-head"><div><h3>Live simulation controller</h3><p class="card-sub">Choose which controller is shown in the Live visualization and run a single simulation with the current form values.</p></div>' +
      '<div class="segmented" role="group" aria-label="Controller for live simulation">' + seg + '</div></div>' +
      liveSummary +
      '<div class="single-run-row">' +
      '<button type="button" class="btn btn-secondary" data-action="run-single"' + singleDisabled + '>' +
      (busy.single ? '<span class="spinner spinner-sm" aria-hidden="true"></span>Running…' : 'Run single simulation') + '</button>' +
      '<p class="hint">Calls <code>POST /api/simulate</code> with the current form values for the selected controller. Only the Live visualization changes; use “Run full experiment” to refresh comparison, validation, robustness and exports.</p>' +
      '</div>' +
      '<p class="note" id="single-run-status">' + esc(singleStatus) + '</p>' +
      '</div>' +
      '<div class="card"><div class="card-head"><div><h3>Operating-mode legend</h3><p class="card-sub">Modes are decided by the controller at every step and logged in the simulation time series.</p></div></div>' +
      '<div class="mode-grid">' + modeLegend + '</div></div>';
  }

  // =============================================================== live view
  function liveStatsHtml(state, index) {
    const live = state.live;
    const s = live.series;
    const cfg = live.config;
    const temperature = s.indoor_temperature_c[index];
    const measured = s.measured_temperature_c[index];
    const outdoor = s.outdoor_temperature_c[index];
    const target = s.target_temperature_c[index];
    const lower = cfg.comfort.lower_c;
    const upper = cfg.comfort.upper_c;
    const modeKey = s.controller_mode[index];
    const mode = MODES[modeKey] || { label: modeKey, color: '#94a3b8', short: '', description: '' };
    const heaterOn = s.heater_on[index];
    const occupied = s.occupied[index];
    const sensorIdeal = cfg.simulation.sensor.noise_std_c === 0 && cfg.simulation.sensor.bias_c === 0;
    const outdoorCfg = cfg.simulation.outdoor_temperature;
    const outdoorNote =
      outdoorCfg.profile === 'constant'
        ? 'Constant profile ' + fmt(outdoorCfg.constant_temperature_c, 1) + ' °C'
        : 'Daily cycle · mean ' + fmt(outdoorCfg.mean_temperature_c, 1) + ' °C';

    let thermalStatus;
    let thermalTone;
    if (temperature < lower) {
      thermalStatus = fmt(lower - temperature, 2) + ' K below the comfort band';
      thermalTone = 'bad';
    } else if (temperature > upper) {
      thermalStatus = fmt(temperature - upper, 2) + ' K above the comfort band';
      thermalTone = 'amber';
    } else {
      thermalStatus = 'Inside the comfort band';
      thermalTone = 'good';
    }

    const tiles = [
      statTile('Indoor temperature (actual)', fmt(temperature, 2), '°C', thermalStatus, thermalTone),
      statTile('Measured temperature', fmt(measured, 2), '°C', sensorIdeal ? 'Ideal sensor (no noise, no bias)' : 'Residual T_meas − T_actual = ' + signed(measured - temperature, 2) + ' K', 'neutral'),
      statTile('Outdoor temperature', fmt(outdoor, 2), '°C', outdoorNote, 'neutral'),
      statTile('Controller target', fmt(target, 1), '°C', occupied ? 'Occupied regime' : 'Unoccupied regime' + (modeKey === 'preheating' ? ' · preheating' : ''), 'neutral'),
      statTile('Heater', heaterOn ? 'ON' : 'OFF', '', fmt(s.heater_electrical_power_w[index], 0) + ' W electrical → ' + fmt(s.heater_thermal_power_w[index], 0) + ' W heat', heaterOn ? 'amber' : 'neutral'),
      statTile('Operating mode', mode.label, '', mode.short, 'neutral', mode.color),
      statTile('Cumulative electrical energy', fmt(s.cumulative_energy_kwh[index], 2), 'kWh', 'This step: ' + fmt(s.step_energy_kwh[index], 3) + ' kWh', 'neutral'),
      statTile('Occupancy', occupied ? 'Occupied' : 'Unoccupied', '', 'Comfort band ' + fmt(lower, 1) + '–' + fmt(upper, 1) + ' °C', occupied ? 'teal' : 'neutral'),
    ];
    return tiles.join('');
  }

  function statTile(label, value, unit, sub, tone, dotColor) {
    return (
      '<div class="stat-tile' + (tone ? ' stat-tile--' + tone : '') + '">' +
      '<p class="stat-label">' + (dotColor ? '<span class="mode-dot" style="background:' + esc(dotColor) + '"></span>' : '') + esc(label) + '</p>' +
      '<p class="stat-value">' + esc(value) + (unit ? ' <span class="stat-unit">' + esc(unit) + '</span>' : '') + '</p>' +
      '<p class="stat-sub">' + esc(sub) + '</p></div>'
    );
  }

  function renderLiveCharts(live) {
    const cfg = live.config;
    const s = live.series;
    const duration = cfg.simulation.duration_hours;
    const time = timeAxis(duration);
    const t = s.time_hours;
    const bands = occupancyBands(cfg.simulation.occupancy_schedule, duration);
    const sensor = cfg.simulation.sensor;
    const occupiedLegend = { label: 'Occupied period', color: Charts.PALETTE.occupiedBand, type: 'band' };
    const comfortLegend = { label: 'Comfort band', color: Charts.PALETTE.comfortBand, type: 'band' };
    const horizonLabel = fmt(duration, 0) + ' h';

    const base = {
      xDomain: [0, duration],
      xTicks: time.ticks,
      xTooltipFormat: time.tooltipFormat,
      xLabel: time.xLabel,
      bands: bands,
    };

    // 1. indoor vs outdoor
    const tempSeries = [
      {
        name: 'Indoor temperature (actual)',
        color: Charts.PALETTE.indoor,
        data: pairs(t, s.indoor_temperature_c),
        width: 2.4,
      },
    ];
    if (sensor.noise_std_c > 0 || sensor.bias_c !== 0) {
      tempSeries.push({
        name: 'Measured temperature (sensor)',
        color: Charts.PALETTE.measured,
        data: pairs(t, s.measured_temperature_c),
        dashed: true,
        width: 1.5,
      });
    }
    tempSeries.push({
      name: 'Outdoor temperature',
      color: Charts.PALETTE.outdoor,
      data: pairs(t, s.outdoor_temperature_c),
      width: 2,
    });
    Charts.renderLineChart(
      $('live-chart-temp-outdoor'),
      Object.assign({}, base, {
        title: 'Indoor vs outdoor temperature',
        subtitle: live.controller_name + ' · ' + horizonLabel + ' simulated horizon',
        yLabel: 'Temperature (°C)',
        tooltipValueFormat: function (v) { return fmt(v, 2) + ' °C'; },
        legendExtras: [occupiedLegend],
        series: tempSeries,
      })
    );

    // 2. indoor vs controller target
    Charts.renderLineChart(
      $('live-chart-temp-target'),
      Object.assign({}, base, {
        title: 'Indoor temperature vs controller target',
        subtitle: 'Target = active setpoint; the shaded band is the comfort range',
        yLabel: 'Temperature (°C)',
        tooltipValueFormat: function (v) { return fmt(v, 2) + ' °C'; },
        yBands: [{ from: cfg.comfort.lower_c, to: cfg.comfort.upper_c, color: Charts.PALETTE.comfortBand }],
        legendExtras: [comfortLegend, occupiedLegend],
        series: [
          {
            name: 'Indoor temperature (actual)',
            color: Charts.PALETTE.indoor,
            data: pairs(t, s.indoor_temperature_c),
            width: 2.4,
          },
          {
            name: 'Controller target temperature',
            color: Charts.PALETTE.target,
            data: pairs(t, s.target_temperature_c),
            step: true,
            width: 2,
          },
        ],
      })
    );

    // 3. heater ON/OFF state
    Charts.renderLineChart(
      $('live-chart-heater'),
      Object.assign({}, base, {
        title: 'Heater ON/OFF state',
        subtitle: 'Digital heater command applied during each step (1 = ON, 0 = OFF)',
        yLabel: 'Heater command',
        yDomain: [0, 1.08],
        yTicks: [0, 1],
        yTickFormat: function (v) { return v === 1 ? 'ON' : v === 0 ? 'OFF' : ''; },
        tooltipValueFormat: function (v) { return v >= 0.5 ? 'ON' : 'OFF'; },
        legendExtras: [occupiedLegend],
        series: [
          {
            name: 'Heater state',
            color: Charts.PALETTE.heater,
            data: pairs(t, s.heater_on, function (on) { return on ? 1 : 0; }),
            step: true,
            fill: true,
            fillOpacity: 0.22,
            width: 1.6,
          },
        ],
      })
    );

    // 4. cumulative electrical energy
    Charts.renderLineChart(
      $('live-chart-energy'),
      Object.assign({}, base, {
        title: 'Cumulative electrical energy',
        subtitle: 'Energy consumed by the heater up to each step',
        yLabel: 'Cumulative electrical energy (kWh)',
        tooltipValueFormat: function (v) { return fmt(v, 3) + ' kWh'; },
        yIncludeZero: true,
        legendExtras: [occupiedLegend],
        series: [
          {
            name: 'Cumulative electrical energy',
            color: Charts.PALETTE.cumulative,
            data: pairs(t, s.cumulative_energy_kwh),
            fill: true,
            fillOpacity: 0.14,
            width: 2.2,
          },
        ],
      })
    );
  }

  function renderLive(state) {
    const el = $('live-content');
    if (!el) return;
    if (!state.live) {
      if (state.busy.single || state.status.simulation === 'loading') {
        el.innerHTML = loadingCard('Running the simulation…', 'Integrating the thermal model step by step through the FastAPI backend.');
        return;
      }
      if (state.status.simulation === 'error') {
        el.innerHTML = errorCard('The simulation could not be computed', state.errors.simulation || 'The backend returned an error.');
        return;
      }
      el.innerHTML = emptyCard('No simulation result yet', 'Run the full experiment or a single simulation to explore the time series.');
      return;
    }

    const live = state.live;
    const steps = live.series.time_seconds.length;
    const index = Math.min(Math.max(0, state.timeline.index), steps - 1);
    state.timeline.index = index;
    const controller = live.controller;
    const seg = ['occupancy_aware', 'thermostat']
      .map(function (id) {
        return (
          '<button type="button" class="seg-btn' + (id === controller ? ' is-active' : '') + '" data-controller="' + id + '" aria-pressed="' + (id === controller) + '">' +
          esc(CONTROLLERS[id].short) + '</button>'
        );
      })
      .join('');

    let sourceNote;
    if (state.liveSource === 'single') {
      sourceNote =
        'Single-controller run (POST /api/simulate) with the form values at the time of the run.' +
        (state.formDirty || state.singleStale ? ' The form has changed since this run.' : '') +
        ' Comparison, validation, robustness and exports still reflect the last full experiment.';
    } else {
      sourceNote = 'Showing the ' + live.controller_name + ' series from the last full comparison run' + (state.appliedAt ? ' (' + state.appliedAt + ')' : '') + '.';
    }

    const playLabel = state.timeline.playing ? 'Pause timeline' : 'Play timeline';
    const playIcon = state.timeline.playing ? icon('pause') : icon('play');

    const singleError =
      state.status.simulation === 'error' && state.errors.simulation && state.liveSource !== 'single'
        ? '<div class="callout callout--bad" role="alert"><strong>Single simulation failed.</strong> ' + esc(state.errors.simulation) + ' The previous live result is still shown below; comparison, validation, robustness and exports are unaffected.</div>'
        : '';

    el.innerHTML =
      singleError +
      '<div class="card live-toolbar">' +
      '<div class="live-toolbar-top">' +
      '<div class="segmented" role="group" aria-label="Controller shown in live visualization">' + seg + '</div>' +
      '<div class="timeline">' +
      '<button type="button" class="btn btn-icon btn-primary" id="btn-play" aria-label="' + playLabel + '">' + playIcon + '</button>' +
      '<input type="range" id="timeline-slider" min="0" max="' + (steps - 1) + '" step="1" value="' + index + '" aria-label="Timeline step">' +
      '<div class="timeline-readout"><strong id="live-time-label">—</strong><span id="live-step-label" class="muted">—</span></div>' +
      '</div>' +
      '</div>' +
      '<div class="live-speed" aria-label="Playback speed">' +
      '<span class="muted">Speed</span>' +
      '<button type="button" class="seg-btn' + (state.timeline.speed === 1 ? ' is-active' : '') + '" data-live-speed="1">1×</button>' +
      '<button type="button" class="seg-btn' + (state.timeline.speed === 5 ? ' is-active' : '') + '" data-live-speed="5">5×</button>' +
      '<button type="button" class="seg-btn' + (state.timeline.speed === 20 ? ' is-active' : '') + '" data-live-speed="20">20×</button>' +
      '</div>' +
      '<p class="live-source" id="live-source-note">' + esc(sourceNote) + '</p>' +
      '</div>' +
      '<div class="card live-scene-card">' +
      '<div class="live-scene-head"><div><p class="eyebrow">Real simulation series</p><h3 id="live-room-title">Indoor temperature</h3></div><span class="badge badge-slate" id="live-room-status">—</span></div>' +
      '<svg class="live-house" id="live-house" viewBox="0 0 700 260" role="img" aria-label="Animated thermal room scene">' +
      '<rect x="0" y="0" width="700" height="260" fill="#eef4f8"/>' +
      '<defs><marker id="liveArrow" markerWidth="8" markerHeight="8" refX="7" refY="3" orient="auto"><path d="M0,0 L0,6 L8,3 z" fill="#38bdf8"/></marker></defs>' +
      '<g class="outdoor-arrows" aria-label="Heat loss to outdoors"><path d="M550 78H630" marker-end="url(#liveArrow)"/><path d="M550 128H648" marker-end="url(#liveArrow)"/><path d="M550 178H630" marker-end="url(#liveArrow)"/></g>' +
      '<g class="house-body"><rect id="live-room-fill" x="220" y="55" width="330" height="150" rx="12" fill="#dbeafe"/><path d="M205 55l180-45 180 45" fill="#94a3b8"/><rect x="250" y="85" width="70" height="90" rx="4" fill="#fff"/><rect x="450" y="85" width="70" height="90" rx="4" fill="#fff"/><rect id="live-heater-glow" x="350" y="175" width="75" height="18" rx="9" fill="#94a3b8"/></g>' +
      '<g id="live-person" class="live-person" transform="translate(500 150)"><circle cx="0" cy="-18" r="12" fill="#475569"/><path d="M-14 40V6a14 14 0 0 1 28 0v34" fill="#64748b"/><path d="M-10 40h20" stroke="#475569" stroke-width="7" stroke-linecap="round"/></g>' +
      '<g class="thermometer" transform="translate(55 40)"><rect x="-10" y="0" width="20" height="150" rx="10" fill="#fff" stroke="#64748b" stroke-width="3"/><rect id="live-thermometer-fill" x="-7" y="75" width="14" height="72" rx="7" fill="#38bdf8"/><circle cx="0" cy="150" r="18" fill="#38bdf8"/><text id="live-temperature" x="24" y="155" font-size="18" fill="#0f172a">— °C</text></g>' +
      '</svg>' +
      '</div>' +
      '<div class="kpi-grid kpi-grid--4" id="live-stats" aria-live="off"></div>' +
      '<div class="charts-grid" id="live-charts">' +
      '<div class="card chart-card"><div class="chart-mount" id="live-chart-temp-outdoor"></div></div>' +
      '<div class="card chart-card"><div class="chart-mount" id="live-chart-temp-target"></div></div>' +
      '<div class="card chart-card"><div class="chart-mount" id="live-chart-heater"></div></div>' +
      '<div class="card chart-card"><div class="chart-mount" id="live-chart-energy"></div></div>' +
      '</div>' +
      '<p class="footnote">Hover or tap any chart for exact values. Occupied periods are shaded; the dashed vertical cursor marks the timeline position. All series come from <code>POST /api/compare</code> or <code>POST /api/simulate</code>.</p>';

    renderLiveCharts(live);
    updateLiveCursor(state);
  }

  function updateLiveCursor(state) {
    const live = state.live;
    if (!live) return;
    const s = live.series;
    const steps = s.time_seconds.length;
    if (!steps) return;
    const index = Math.min(Math.max(0, state.timeline.index), steps - 1);
    state.timeline.index = index;
    const duration = live.config.simulation.duration_hours;
    const timeText = timeTooltipFormatter(duration)(s.time_hours[index]);

    const timeLabel = $('live-time-label');
    if (timeLabel) timeLabel.textContent = timeText;
    const stepLabel = $('live-step-label');
    if (stepLabel) stepLabel.textContent = 'Step ' + (index + 1).toLocaleString('en-US') + ' of ' + steps.toLocaleString('en-US');
    const temperature = s.indoor_temperature_c[index];
    const heaterOn = Boolean(s.heater_on[index]);
    const occupied = Boolean(s.occupied[index]);
    const outdoor = s.outdoor_temperature_c[index];
    const roomFill = $('live-room-fill');
    if (roomFill) {
      const normalized = Math.max(0, Math.min(1, (temperature - 15) / 11));
      const r = Math.round(219 + 36 * normalized);
      const g = Math.round(234 - 95 * normalized);
      const b = Math.round(254 - 150 * normalized);
      roomFill.setAttribute('fill', 'rgb(' + r + ',' + g + ',' + b + ')');
    }
    const heaterGlow = $('live-heater-glow');
    if (heaterGlow) {
      heaterGlow.setAttribute('fill', heaterOn ? '#f97316' : '#94a3b8');
      heaterGlow.classList.toggle('is-on', heaterOn);
    }
    const person = $('live-person');
    if (person) person.style.display = occupied ? '' : 'none';
    const thermometerFill = $('live-thermometer-fill');
    if (thermometerFill) {
      const height = Math.max(8, Math.min(72, ((temperature - 15) / 12) * 72));
      thermometerFill.setAttribute('y', String(147 - height));
      thermometerFill.setAttribute('height', String(height));
    }
    const temperatureLabel = $('live-temperature');
    if (temperatureLabel) temperatureLabel.textContent = fmt(temperature, 1) + ' °C';
    const roomStatus = $('live-room-status');
    if (roomStatus) {
      roomStatus.textContent = (heaterOn ? 'Heater ON · ' : 'Heater OFF · ') + (occupied ? 'Occupied' : 'Unoccupied') + ' · Outdoor ' + fmt(outdoor, 1) + ' °C';
    }
    const slider = $('timeline-slider');
    if (slider && Number(slider.value) !== index) slider.value = String(index);
    const stats = $('live-stats');
    if (stats) stats.innerHTML = liveStatsHtml(state, index);
    const play = $('btn-play');
    if (play) {
      play.innerHTML = state.timeline.playing ? icon('pause') : icon('play');
      play.setAttribute('aria-label', state.timeline.playing ? 'Pause timeline' : 'Play timeline');
    }
    const durationHours = duration;
    if (durationHours !== undefined) {
      const theme = document.querySelectorAll('#live-charts .chart-mount');
      theme.forEach(function (mount) {
        Charts.setCursor(mount, s.time_hours[index]);
      });
    }
  }

  // ================================================================ comparison
  function comparisonRows(c) {
    const b = c.baseline.metrics;
    const a = c.alternative.metrics;
    return [
      { metric: 'Electrical energy', unit: 'kWh', base: b.total_electrical_energy_kwh, alt: a.total_electrical_energy_kwh, digits: 2 },
      { metric: 'Delivered thermal energy', unit: 'kWh', base: b.total_thermal_energy_delivered_kwh, alt: a.total_thermal_energy_delivered_kwh, digits: 2 },
      { metric: 'Occupied comfort', unit: '%', base: b.occupied_comfort_percent, alt: a.occupied_comfort_percent, digits: 1 },
      { metric: 'Occupied discomfort', unit: 'h', base: b.occupied_discomfort_hours, alt: a.occupied_discomfort_hours, digits: 2 },
      { metric: 'Degree-hours below comfort band', unit: 'K·h', base: b.occupied_degree_hours_below, alt: a.occupied_degree_hours_below, digits: 2 },
      { metric: 'Degree-hours above comfort band', unit: 'K·h', base: b.occupied_degree_hours_above, alt: a.occupied_degree_hours_above, digits: 2 },
      { metric: 'Max occupied comfort deviation', unit: 'K', base: b.max_occupied_comfort_deviation_c, alt: a.max_occupied_comfort_deviation_c, digits: 2 },
      { metric: 'Heater ON time', unit: 'h', base: b.heater_on_hours, alt: a.heater_on_hours, digits: 2 },
      { metric: 'Heater duty cycle', unit: '%', base: b.heater_duty_cycle_percent, alt: a.heater_duty_cycle_percent, digits: 1 },
      { metric: 'Heater activations (OFF→ON)', unit: 'count', base: b.heater_activation_count, alt: a.heater_activation_count, digits: 0 },
      { metric: 'Unreachable preheat target steps', unit: 'steps', base: b.unreachable_target_steps, alt: a.unreachable_target_steps, digits: 0 },
      { metric: 'Average indoor temperature', unit: '°C', base: b.average_indoor_temperature_c, alt: a.average_indoor_temperature_c, digits: 2 },
      { metric: 'Minimum indoor temperature', unit: '°C', base: b.min_indoor_temperature_c, alt: a.min_indoor_temperature_c, digits: 2 },
      { metric: 'Maximum indoor temperature', unit: '°C', base: b.max_indoor_temperature_c, alt: a.max_indoor_temperature_c, digits: 2 },
      { metric: 'Indoor temperature std. deviation', unit: 'K', base: b.indoor_temperature_std_c, alt: a.indoor_temperature_std_c, digits: 2 },
      { metric: 'Final indoor temperature (after last step)', unit: '°C', base: c.baseline.final_indoor_temperature_c, alt: c.alternative.final_indoor_temperature_c, digits: 2 },
    ];
  }

  function comparisonTableHtml(c) {
    const rows = comparisonRows(c)
      .map(function (row) {
        const diff = row.alt - row.base;
        return (
          '<tr><td>' + esc(row.metric) + '</td><td class="num muted">' + esc(row.unit) + '</td>' +
          '<td class="num">' + fmt(row.base, row.digits) + '</td>' +
          '<td class="num">' + fmt(row.alt, row.digits) + '</td>' +
          '<td class="num">' + signed(diff, row.digits) + '</td></tr>'
        );
      })
      .join('');
    return (
      '<div class="table-wrap"><table class="data-table">' +
      '<thead><tr><th>Metric</th><th class="num">Unit</th><th class="num">Conventional thermostat (baseline)</th><th class="num">Occupancy-aware (smart)</th><th class="num">Change (smart − baseline)</th></tr></thead>' +
      '<tbody>' + rows + '</tbody></table></div>'
    );
  }

  function renderComparison(state) {
    const el = $('comparison-content');
    if (!el) return;
    if (!state.comparison) {
      el.innerHTML = pendingHtml(
        state,
        'comparison',
        'Running the comparison…',
        'Both controllers are simulated on identical plant, weather, occupancy, sensor and time grid.'
      );
      return;
    }
    const c = state.comparison;
    const e = c.energy_comparison;
    const cmf = c.comfort_comparison;
    const ic = c.identical_conditions;
    const saving = e.energy_saving_percent;
    const comfortDelta = cmf.comfort_difference_percentage_points;
    const discomfortDelta = (cmf.alternative_discomfort_seconds - cmf.baseline_discomfort_seconds) / 3600;
    const maxDevDelta = cmf.alternative_max_comfort_deviation_c - cmf.baseline_max_comfort_deviation_c;

    const kpis =
      '<div class="kpi-grid kpi-grid--4">' +
      kpi('Electrical energy saving', saving === null ? 'n/a' : fmt(saving, 1), saving === null ? '' : '%', saving === null ? 'Baseline consumed no energy' : fmt(e.energy_difference_kwh, 2) + ' kWh less than baseline', saving === null ? 'slate' : saving > 0.05 ? 'green' : saving < -0.05 ? 'red' : 'slate') +
      kpi('Occupied comfort change', comfortDelta === null ? 'n/a' : signed(comfortDelta, 1), comfortDelta === null ? '' : 'pp', fmt(cmf.baseline_occupied_comfort_percent, 1) + ' % → ' + fmt(cmf.alternative_occupied_comfort_percent, 1) + ' %', comfortDelta === null ? 'slate' : comfortDelta > 0.05 ? 'green' : comfortDelta < -0.05 ? 'red' : 'slate') +
      kpi('Discomfort duration change', signed(discomfortDelta, 2), 'h', 'Negative = less occupied discomfort than baseline', discomfortDelta < -1e-9 ? 'green' : discomfortDelta > 1e-9 ? 'red' : 'slate') +
      kpi('Max comfort deviation change', signed(maxDevDelta, 2), 'K', 'Baseline ' + fmt(cmf.baseline_max_comfort_deviation_c, 2) + ' K → smart ' + fmt(cmf.alternative_max_comfort_deviation_c, 2) + ' K', maxDevDelta < -0.005 ? 'green' : maxDevDelta > 0.005 ? 'red' : 'slate') +
      '</div>';

    const checks = Object.keys(ic.checks)
      .map(function (key) {
        return '<li>' + passBadge(ic.checks[key], 'Verified', 'Failed') + '<span>' + esc(humanizeKey(key)) + '</span></li>';
      })
      .join('');

    el.innerHTML =
      kpis +
      verdictCard(c) +
      '<div class="grid grid-2">' +
      '<div class="card chart-card"><div class="chart-mount" id="cmp-chart-energy"></div></div>' +
      '<div class="card chart-card"><div class="chart-mount" id="cmp-chart-comfort"></div></div>' +
      '</div>' +
      '<div class="card chart-card"><div class="chart-mount" id="cmp-chart-temp"></div></div>' +
      '<div class="grid grid-2">' +
      '<div class="card chart-card"><div class="chart-mount" id="cmp-chart-discomfort"></div></div>' +
      '<div class="card chart-card"><div class="chart-mount" id="cmp-chart-cumulative"></div></div>' +
      '</div>' +
      '<div class="card"><div class="card-head"><div><h3>Comparison of all recorded metrics</h3>' +
      '<p class="card-sub">Primary metric: electrical input energy. Comfort uses the actual indoor temperature during occupied steps only.</p></div></div>' +
      comparisonTableHtml(c) + '</div>' +
      '<div class="card"><div class="card-head"><div><h3>Identical-conditions verification</h3>' +
      '<p class="card-sub">The comparison is only valid if both controllers saw the same environment, occupancy, initial state and time grid.</p></div>' +
      (ic.all_identical ? '<span class="badge badge-green">' + icon('check') + 'All conditions identical</span>' : '<span class="badge badge-bad">' + icon('x') + 'Mismatch detected</span>') +
      '</div><ul class="check-list">' + checks + '</ul>' +
      '<p class="footnote">' + esc(c.conditions.duration_hours) + ' h horizon · Δt ' + esc(c.conditions.time_step_seconds) + ' s · sensor noise σ ' + esc(c.conditions.sensor.noise_std_c) + ' °C, bias ' + esc(c.conditions.sensor.bias_c) + ' °C, seed ' + esc(c.conditions.sensor.seed) + ' (identical noise sequence drawn for both controllers).</p>' +
      '</div>';

    Charts.renderBarChart($('cmp-chart-energy'), energyBarConfig(c, { height: 300 }));
    Charts.renderBarChart($('cmp-chart-comfort'), comfortBarConfig(c, { height: 300 }));
    Charts.renderLineChart($('cmp-chart-temp'), comparisonTempConfig(c));
    Charts.renderBarChart($('cmp-chart-discomfort'), discomfortBarConfig(c, { height: 300 }));
    Charts.renderLineChart($('cmp-chart-cumulative'), comparisonCumulativeConfig(c));
  }

  // ================================================================= validation
  function analyticalChartConfig(a) {
    return {
      title: 'Analytical solution vs Forward Euler',
      subtitle:
        'Final temperature after ' + fmt(a.duration_hours, 0) + ' h with constant heater state at outdoor ' +
        fmt(a.reference_outdoor_temperature_c, 1) + ' °C (Δt = ' + fmt(a.time_step_seconds, 0) + ' s)',
      categories: a.cases.map(function (c) {
        return (c.heater_on ? 'Heater ON' : 'Heater OFF') + '\n' + fmt(c.delivered_thermal_power_w, 0) + ' W delivered';
      }),
      groups: [
        {
          name: 'Analytical (exact)',
          color: Charts.PALETTE.target,
          values: a.cases.map(function (c) { return c.analytical_final_temperature_c; }),
        },
        {
          name: 'Forward Euler (numerical)',
          color: Charts.PALETTE.alternative,
          values: a.cases.map(function (c) { return c.numerical_final_temperature_c; }),
        },
      ],
      xLabel: 'Open-loop validation case',
      yLabel: 'Final indoor temperature (°C)',
      tooltipUnit: '°C',
      valueFormat: function (v) { return fmt(v, 4); },
      valueLabelFormat: function (v) { return fmt(v, 2); },
      height: 300,
    };
  }

  function timeStepChartConfig(ts) {
    return {
      title: 'Time-step sensitivity',
      subtitle:
        'Absolute final-temperature error against the analytical solution (' + fmt(ts.duration_hours, 0) +
        ' h, outdoor ' + fmt(ts.reference_outdoor_temperature_c, 1) + ' °C)',
      categories: ts.steps.map(function (entry) {
        return 'Δt = ' + fmt(entry.time_step_seconds, 0) + ' s' + (entry.stable ? '' : '\n(unstable)');
      }),
      groups: [
        {
          name: 'Heater ON · |error|',
          color: Charts.PALETTE.baseline,
          values: ts.steps.map(function (entry) {
            return entry.stable ? entry.cases.heater_on.absolute_error_c : null;
          }),
        },
        {
          name: 'Heater OFF · |error|',
          color: Charts.PALETTE.alternative,
          values: ts.steps.map(function (entry) {
            return entry.stable ? entry.cases.heater_off.absolute_error_c : null;
          }),
        },
      ],
      hRefs: [{ value: ts.tolerance_c, label: 'Tolerance ' + fmt(ts.tolerance_c, 2) + ' K', color: Charts.PALETTE.tolerance }],
      xLabel: 'Integration time step Δt',
      yLabel: 'Absolute final-temperature error (K)',
      tooltipUnit: 'K',
      valueFormat: function (v) { return fmt(v, 4); },
      valueLabelFormat: function (v) { return fmt(v, 4); },
      yTickFormat: function (v) { return fmt(v, 3); },
      height: 310,
    };
  }

  function renderValidation(state) {
    const el = $('validation-content');
    if (!el) return;
    if (!state.validation) {
      el.innerHTML = pendingHtml(
        state,
        'validation',
        'Validating the thermal model…',
        'Running executable physical checks, comparing against the exact analytical solution and testing time-step sensitivity.'
      );
      return;
    }
    const v = state.validation;
    const a = v.analytical_comparison;
    const ts = v.time_step_sensitivity;
    const counts = v.summary_counts;
    const ref = v.reference_conditions;
    const p = a;
    const passed = v.status === 'passed';
    const caseLabels = { heater_on: 'Heater ON', heater_off: 'Heater OFF' };
    const errors = a.cases
      .map(function (c) { return c.absolute_error_c; })
      .filter(function (x) { return isNum(x); });
    const maxError = errors.length ? Math.max.apply(null, errors) : null;

    const kpis =
      '<div class="kpi-grid kpi-grid--4">' +
      kpi('Validation status', passed ? 'Passed' : 'Failed', '', passed ? 'All physical, analytical and time-step checks passed.' : 'At least one validation check failed — see details below.', passed ? 'green' : 'red') +
      kpi('Physical checks', counts.physical_checks_passed + ' / ' + counts.physical_checks_total, '', 'Executable sanity checks of the model and its components.', counts.physical_checks_passed === counts.physical_checks_total ? 'green' : 'red') +
      kpi('Analytical comparison', counts.analytical_cases_passed + ' / ' + counts.analytical_cases_total, '', 'Within ±' + fmt(a.tolerance_c, 2) + ' K of the exact solution at Δt = ' + fmt(a.time_step_seconds, 0) + ' s.', counts.analytical_cases_passed === counts.analytical_cases_total ? 'green' : 'red') +
      kpi('Largest analytical error', maxError === null ? 'n/a' : fmt(maxError, 4), 'K', 'Tolerance ±' + fmt(a.tolerance_c, 2) + ' K · errors shrink as Δt shrinks: ' + (ts.errors_decrease_as_step_shrinks ? 'yes' : 'no'), isNum(maxError) && maxError <= a.tolerance_c ? 'green' : 'red') +
      '</div>';

    const failureBanner = passed
      ? ''
      : '<div class="callout callout--bad" role="alert"><strong>Validation failed.</strong> One or more checks did not pass with the submitted physical parameters. Failing entries are marked in red below; reduce the time step or review the plant parameters.</div>';

    const facts =
      '<div class="card"><div class="card-head"><div><h3>Reference conditions and derived quantities</h3>' +
      '<p class="card-sub">Validation is open loop (no controller) and uses the physical parameters of the submitted configuration. Expected values are computed from the analytical solution, never hardcoded in the engine.</p></div>' +
      (passed ? '<span class="badge badge-green">' + icon('check') + 'Passed</span>' : '<span class="badge badge-bad">' + icon('x') + 'Failed</span>') +
      '</div>' +
      '<div class="param-grid param-grid--4">' +
      parameterTile('Thermal time constant τ = R·C', fmt(a.time_constant_s, 0) + ' s = ' + fmt(a.time_constant_s / 3600, 2) + ' h') +
      parameterTile('Equilibrium with heater OFF', fmt(a.equilibrium_heater_off_c, 4) + ' °C') +
      parameterTile('Equilibrium with heater ON', fmt(a.equilibrium_heater_on_c, 4) + ' °C') +
      parameterTile('Initial indoor temperature', fmt(a.initial_indoor_temperature_c, 2) + ' °C') +
      parameterTile('Reference outdoor temperature', fmt(a.reference_outdoor_temperature_c, 1) + ' °C (constant)') +
      parameterTile('Simulation duration', fmt(a.duration_hours, 0) + ' h') +
      parameterTile('Comparison time step', 'Δt = ' + fmt(a.time_step_seconds, 0) + ' s') +
      parameterTile('Analytical tolerance', '±' + fmt(a.tolerance_c, 2) + ' K') +
      '</div>' +
      '<p class="footnote">Time-step levels tested: ' + (ref.time_step_levels_seconds || ts.steps.map(function (s) { return s.time_step_seconds; })).map(function (s) { return fmt(s, 0) + ' s'; }).join(', ') + '. Physical parameters used: R = ' + fmt(v.physical.thermal_resistance_k_per_w, 4) + ' K/W, C = ' + fmt(v.physical.thermal_capacitance_j_per_k, 0) + ' J/K, P_h = ' + fmt(v.physical.heater_power_w, 1) + ' W, η = ' + fmt(v.physical.heater_efficiency, 3) + ', Q_int = ' + fmt(v.physical.internal_heat_gains_w, 1) + ' W.</p>' +
      '</div>';

    const physicalRows = v.physical_checks
      .map(function (check) {
        return (
          '<li class="check-item ' + (check.passed ? 'check-item--ok' : 'check-item--bad') + '">' +
          passBadge(check.passed, 'Pass', 'Fail') +
          '<div><p class="check-title">' + esc(check.name) + '</p><p class="check-detail">' + esc(check.detail) + '</p></div></li>'
        );
      })
      .join('');
    const physicalCard =
      '<div class="card"><div class="card-head"><div><h3>Executable physical checks</h3>' +
      '<p class="card-sub">' + counts.physical_checks_passed + ' of ' + counts.physical_checks_total + ' checks passed · each check runs against the real model classes.</p></div></div>' +
      '<ul class="check-list check-list--stack">' + physicalRows + '</ul></div>';

    const analyticalTableRows = a.cases
      .map(function (c) {
        return (
          '<tr class="' + (c.passed ? '' : 'row-bad') + '"><td>' + esc(caseLabels[c.case] || c.case) + '</td>' +
          '<td class="num">' + fmt(c.delivered_thermal_power_w, 1) + '</td>' +
          '<td class="num">' + fmt(c.analytical_final_temperature_c, 4) + '</td>' +
          '<td class="num">' + (isNum(c.numerical_final_temperature_c) ? fmt(c.numerical_final_temperature_c, 4) : '—') + '</td>' +
          '<td class="num">' + (isNum(c.absolute_error_c) ? fmt(c.absolute_error_c, 5) : '—') + '</td>' +
          '<td class="num">' + (isNum(c.relative_error_percent) ? fmt(c.relative_error_percent, 4) + ' %' : '—') + '</td>' +
          '<td>' + passBadge(c.passed, 'Within ±' + fmt(a.tolerance_c, 2) + ' K', 'Outside tolerance') + '</td></tr>'
        );
      })
      .join('');
    const analyticalCard =
      '<div class="card"><div class="card-head"><div><h3>Analytical solution comparison</h3>' +
      '<p class="card-sub">Forward Euler integration (heater constantly ON or OFF) versus the closed-form solution T<sub>i</sub>(t) = T<sub>eq</sub> + (T<sub>i0</sub> − T<sub>eq</sub>)·e<sup>−t/τ</sup>.</p></div>' +
      (a.passed ? '<span class="badge badge-green">' + icon('check') + 'All cases within tolerance</span>' : '<span class="badge badge-bad">' + icon('x') + 'Tolerance exceeded</span>') +
      '</div><div class="chart-mount" id="val-chart-analytical"></div>' +
      '<div class="table-wrap"><table class="data-table"><thead><tr><th>Case</th><th class="num">Delivered heat (W)</th><th class="num">Analytical final (°C)</th><th class="num">Numerical final (°C)</th><th class="num">|Error| (K)</th><th class="num">Relative error</th><th>Result</th></tr></thead>' +
      '<tbody>' + analyticalTableRows + '</tbody></table></div></div>';

    const stepRows = ts.steps
      .map(function (entry) {
        return ['heater_on', 'heater_off']
          .map(function (key, caseIndex) {
            const c = entry.cases[key] || {};
            const numerical = entry.stable && isNum(c.numerical_final_temperature_c) ? fmt(c.numerical_final_temperature_c, 4) : '—';
            const absErr = entry.stable && isNum(c.absolute_error_c) ? fmt(c.absolute_error_c, 5) : '—';
            const relErr = entry.stable && isNum(c.relative_error_percent) ? fmt(c.relative_error_percent, 4) + ' %' : '—';
            const ok = entry.stable && c.within_tolerance;
            return (
              '<tr class="' + (ok ? '' : 'row-bad') + '">' +
              (caseIndex === 0 ? '<td rowspan="2" class="num"><strong>' + fmt(entry.time_step_seconds, 0) + ' s</strong>' + (entry.stable ? '' : '<br><span class="badge badge-bad">Unstable</span>') + '</td>' : '') +
              '<td>' + esc(caseLabels[key]) + '</td>' +
              '<td class="num">' + numerical + '</td>' +
              '<td class="num">' + fmt(c.analytical_final_temperature_c, 4) + '</td>' +
              '<td class="num">' + absErr + '</td>' +
              '<td class="num">' + relErr + '</td>' +
              '<td>' + (ok ? '<span class="badge badge-green">' + icon('check') + 'Within tolerance</span>' : '<span class="badge badge-bad">' + icon('x') + (entry.stable ? 'Outside tolerance' : 'Integration rejected') + '</span>') + '</td></tr>'
            );
          })
          .join('');
      })
      .join('');

    const convergenceByCase = Object.keys(ts.convergence_by_case || {})
      .map(function (key) {
        return (caseLabels[key] || key) + ': ' + (ts.convergence_by_case[key] ? 'errors decrease monotonically' : 'not verified');
      })
      .join(' · ');

    const timeStepCard =
      '<div class="card"><div class="card-head"><div><h3>Time-step sensitivity</h3>' +
      '<p class="card-sub">The same open-loop cases are re-integrated with coarser and finer time steps. Refining the step must reduce the discretisation error.</p></div>' +
      (ts.passed ? '<span class="badge badge-green">' + icon('check') + 'Converging</span>' : '<span class="badge badge-bad">' + icon('x') + 'Check failed</span>') +
      '</div>' +
      '<div class="callout ' + (ts.passed ? 'callout--ok' : 'callout--bad') + '">' +
      '<strong>' + (ts.errors_decrease_as_step_shrinks ? 'Discretisation error decreases as Δt shrinks.' : 'Errors do not decrease monotonically.') + '</strong> ' +
      'All cases within ±' + fmt(ts.tolerance_c, 2) + ' K: ' + (ts.all_within_tolerance ? 'yes' : 'no') + '. ' + esc(convergenceByCase) + '.' +
      '</div>' +
      '<div class="chart-mount" id="val-chart-timestep"></div>' +
      '<div class="table-wrap"><table class="data-table"><thead><tr><th class="num">Δt</th><th>Case</th><th class="num">Numerical final (°C)</th><th class="num">Analytical final (°C)</th><th class="num">|Error| (K)</th><th class="num">Relative error</th><th>Result</th></tr></thead>' +
      '<tbody>' + stepRows + '</tbody></table></div></div>';

    el.innerHTML =
      failureBanner + kpis + facts + physicalCard +
      '<div class="grid grid-1">' + analyticalCard + timeStepCard + '</div>';

    Charts.renderBarChart($('val-chart-analytical'), analyticalChartConfig(a));
    Charts.renderBarChart($('val-chart-timestep'), timeStepChartConfig(ts));
  }

  // ================================================================= robustness
  function noiseCategory(level) {
    if (!(level.noise_std_c > 0)) return 'No noise\nσ = 0 °C';
    const name = level.id === 'small' ? 'Small noise' : level.id === 'large' ? 'Large noise' : 'Noise';
    return name + '\nσ = ' + fmt(level.noise_std_c, 1) + ' °C';
  }

  function noiseTooltipTitle(level) {
    return (
      level.label + ' · bias ' + signed(level.bias_c, 2) + ' K · seed ' + fmt(level.seed, 0)
    );
  }

  function powerCategory(level) {
    return fmt(level.power_fraction * 100, 0) + ' % power\n' + fmt(level.heater_power_w, 0) + ' W';
  }

  function noiseBarConfig(sensor, options) {
    return {
      title: options.title,
      subtitle: options.subtitle + ' · fixed seed ' + sensor.seed + ' (identical noise sequence for both controllers)',
      categories: sensor.levels.map(noiseCategory),
      groups: [
        {
          name: 'Conventional thermostat',
          color: Charts.PALETTE.baseline,
          values: sensor.levels.map(function (level) { return options.value(level.controllers.thermostat); }),
        },
        {
          name: 'Occupancy-aware controller',
          color: Charts.PALETTE.alternative,
          values: sensor.levels.map(function (level) { return options.value(level.controllers.occupancy_aware); }),
        },
      ],
      xLabel: 'Sensor noise level',
      yLabel: options.yLabel,
      tooltipUnit: options.unit,
      tooltipTitle: function (i) { return noiseTooltipTitle(sensor.levels[i]); },
      tooltipFooter: 'Comfort is evaluated on the actual indoor temperature, not on the noisy measurement.',
      valueFormat: options.valueFormat,
      valueLabelFormat: options.valueLabelFormat,
      height: 300,
    };
  }

  function powerBarConfig(power, options) {
    return {
      title: options.title,
      subtitle: options.subtitle + ' · daily mean outdoor ' + fmt(power.mean_outdoor_temperature_c, 2) + ' °C',
      categories: power.levels.map(powerCategory),
      groups: [
        {
          name: 'Conventional thermostat',
          color: Charts.PALETTE.baseline,
          values: power.levels.map(function (level) { return options.value(level.controllers.thermostat, level); }),
        },
        {
          name: 'Occupancy-aware controller',
          color: Charts.PALETTE.alternative,
          values: power.levels.map(function (level) { return options.value(level.controllers.occupancy_aware, level); }),
        },
      ],
      xLabel: 'Heater power level',
      yLabel: options.yLabel,
      tooltipUnit: options.unit,
      tooltipTitle: function (i) {
        const level = power.levels[i];
        return (
          level.label + ' · max heat ' + fmt(level.max_thermal_power_w, 0) + ' W · equilibrium ' +
          fmt(level.equilibrium_temperature_at_mean_outdoor_c, 2) + ' °C'
        );
      },
      valueFormat: options.valueFormat,
      valueLabelFormat: options.valueLabelFormat,
      height: 300,
    };
  }

  function renderRobustness(state) {
    const el = $('robustness-content');
    if (!el) return;
    if (!state.robustness) {
      el.innerHTML = pendingHtml(
        state,
        'robustness',
        'Running robustness experiments…',
        'Both controllers are re-run with three sensor-noise levels and four heater-power levels under identical conditions.'
      );
      return;
    }
    const r = state.robustness;
    const sensor = r.sensor_noise;
    const power = r.power_limitation;
    const levels = sensor.levels;
    const noNoise = levels[0];
    const large = levels[levels.length - 1];
    const worst = power.levels[power.levels.length - 1];
    let recoveryCard = '';
    if (state.recovery) {
      const recovery = state.recovery;
      const thermostat = recovery.controllers.thermostat;
      const smart = recovery.controllers.occupancy_aware;
      recoveryCard =
        '<div class="card"><div class="card-head"><div><p class="eyebrow">Recovery experiment</p><h3>Heater power fault and restoration</h3>' +
        '<p class="card-sub">' + fmt(recovery.duration_h, 0) + ' h run; power limited to ' + fmt(recovery.power_fraction_during_fault * 100, 0) + '% from ' + fmt(recovery.fault_start_h, 0) + ' h to ' + fmt(recovery.fault_end_h, 0) + ' h.</p></div></div>' +
        '<div class="kpi-grid kpi-grid--3">' +
        kpi('Thermostat fault comfort', fmt(thermostat.faulty.occupied_comfort_percent, 1), '%', 'Healthy: ' + fmt(thermostat.healthy.occupied_comfort_percent, 1) + '%', 'slate') +
        kpi('Smart fault comfort', fmt(smart.faulty.occupied_comfort_percent, 1), '%', 'Healthy: ' + fmt(smart.healthy.occupied_comfort_percent, 1) + '%', smart.faulty.occupied_comfort_percent < smart.healthy.occupied_comfort_percent ? 'red' : 'teal') +
        kpi('Smart recovery', smart.recovery_time_h_after_restore === null ? 'Not reached' : fmt(smart.recovery_time_h_after_restore, 1), smart.recovery_time_h_after_restore === null ? '' : 'h after restore', 'Thermostat: ' + (thermostat.recovery_time_h_after_restore === null ? 'not reached' : fmt(thermostat.recovery_time_h_after_restore, 1) + ' h'), 'amber') +
        '</div><p class="footnote"><a href="/api/recovery/plot" target="_blank" rel="noopener">Open recovery plot</a> · <a href="/api/recovery/csv" target="_blank" rel="noopener">Download CSV</a> · <a href="/api/recovery" target="_blank" rel="noopener">Open JSON summary</a></p></div>';
    }
    const runCount = power.levels.length * 2 + levels.length * 2;
    const allLimits = power.all_power_limits_respected;

    const smartLarge = large.controllers.occupancy_aware;
    const smartLargeChange = large.change_vs_no_noise.occupancy_aware;
    const baseLargeChange = large.change_vs_no_noise.thermostat;

    const kpis =
      '<div class="kpi-grid kpi-grid--4">' +
      kpi('Heater power limits respected', allLimits ? 'Yes' : 'No', '', 'Every observed electrical and thermal power ≤ configured limit across ' + runCount + ' robustness runs.', allLimits ? 'green' : 'red') +
      kpi('Smart comfort at large noise (σ ' + fmt(large.noise_std_c, 1) + ' °C)', fmt(smartLarge.occupied_comfort_percent, 1), '%', 'Change vs noise-free: ' + signed(smartLargeChange.comfort_delta_percentage_points, 2) + ' pp · thermostat ' + signed(baseLargeChange.comfort_delta_percentage_points, 2) + ' pp', (smartLargeChange.comfort_delta_percentage_points || 0) < -0.05 ? 'red' : 'teal') +
      kpi('Lowest equilibrium temperature', fmt(worst.equilibrium_temperature_at_mean_outdoor_c, 2), '°C', 'At ' + fmt(worst.power_fraction * 100, 0) + ' % power (' + fmt(worst.heater_power_w, 0) + ' W) with mean outdoor ' + fmt(worst.mean_outdoor_temperature_c, 1) + ' °C.', worst.comfort_lower_reachable_at_mean_outdoor ? 'neutral' : 'amber') +
      kpi('Unreachable preheat steps at ' + fmt(worst.power_fraction * 100, 0) + ' % power', fmt(worst.controllers.occupancy_aware.unreachable_target_steps, 0), '', 'Steps where the smart controller flagged that full heating cannot reach the occupied setpoint.', worst.controllers.occupancy_aware.unreachable_target_steps > 0 ? 'amber' : 'slate') +
      '</div>';

    // ---- sensor noise --------------------------------------------------------
    const noiseChartConfigs = [
      {
        id: 'rob-chart-noise-comfort',
        title: 'Occupied comfort vs sensor noise',
        subtitle: 'Occupied comfort stays evaluated on the actual room temperature',
        value: function (m) { return m.occupied_comfort_percent; },
        yLabel: 'Occupied comfort (%)',
        unit: '%',
        valueFormat: function (v) { return fmt(v, 1); },
        valueLabelFormat: function (v) { return fmt(v, 1) + '%'; },
        extra: { yMax: 100, yTicks: [0, 20, 40, 60, 80, 100] },
      },
      {
        id: 'rob-chart-noise-switching',
        title: 'Heater switching vs sensor noise',
        subtitle: 'Count of OFF→ON heater transitions over the simulated horizon',
        value: function (m) { return m.heater_activation_count; },
        yLabel: 'Heater activations (OFF→ON)',
        unit: 'activations',
        valueFormat: function (v) { return fmt(v, 0); },
        valueLabelFormat: function (v) { return fmt(v, 0); },
        extra: {},
      },
      {
        id: 'rob-chart-noise-energy',
        title: 'Electrical energy vs sensor noise',
        subtitle: 'Primary energy metric under increasing measurement noise',
        value: function (m) { return m.total_electrical_energy_kwh; },
        yLabel: 'Electrical energy (kWh)',
        unit: 'kWh',
        valueFormat: function (v) { return fmt(v, 2); },
        valueLabelFormat: function (v) { return fmt(v, 2); },
        extra: {},
      },
    ];

    const noiseRows = sensor.levels
      .map(function (level) {
        return ['thermostat', 'occupancy_aware']
          .map(function (controllerId, index) {
            const m = level.controllers[controllerId];
            const ch = level.change_vs_no_noise[controllerId];
            return (
              '<tr><td>' + (index === 0 ? '<strong>' + esc(level.label) + '</strong><br><span class="muted">bias ' + signed(level.bias_c, 2) + ' K · seed ' + fmt(level.seed, 0) + '</span>' : '') + '</td>' +
              '<td><span class="legend-swatch legend-swatch--box" style="background:' + CONTROLLERS[controllerId].color + '"></span>' + esc(CONTROLLERS[controllerId].short) + '</td>' +
              '<td class="num">' + fmt(m.total_electrical_energy_kwh, 3) + '</td>' +
              '<td class="num">' + signed(ch.energy_delta_kwh, 3) + '</td>' +
              '<td class="num">' + fmt(m.occupied_comfort_percent, 2) + '</td>' +
              '<td class="num">' + signed(ch.comfort_delta_percentage_points, 2) + '</td>' +
              '<td class="num">' + fmt(m.heater_activation_count, 0) + '</td>' +
              '<td class="num">' + signed(ch.switching_delta, 0) + '</td>' +
              '<td class="num">' + fmt(m.heater_on_hours, 2) + '</td>' +
              '<td class="num">' + signed(ch.heater_on_hours_delta, 2) + '</td>' +
              '<td class="num">' + fmt(m.occupied_degree_hours_below, 2) + '</td>' +
              '<td class="num">' + fmt(m.unreachable_target_steps, 0) + '</td></tr>'
            );
          })
          .join('');
      })
      .join('');

    // ---- power limitation ----------------------------------------------------
    const worstPower = power.levels[power.levels.length - 1];
    const powerChartConfigs = [
      {
        id: 'rob-chart-power-comfort',
        title: 'Occupied comfort vs heater power limit',
        subtitle: 'Comfort when the heater can deliver only a fraction of its rated power',
        value: function (m) { return m.occupied_comfort_percent; },
        yLabel: 'Occupied comfort (%)',
        unit: '%',
        valueFormat: function (v) { return fmt(v, 1); },
        valueLabelFormat: function (v) { return fmt(v, 1) + '%'; },
        extra: { yMax: 100, yTicks: [0, 20, 40, 60, 80, 100] },
      },
      {
        id: 'rob-chart-power-energy',
        title: 'Electrical energy vs heater power limit',
        subtitle: 'Energy consumed when heating capacity is restricted',
        value: function (m) { return m.total_electrical_energy_kwh; },
        yLabel: 'Electrical energy (kWh)',
        unit: 'kWh',
        valueFormat: function (v) { return fmt(v, 2); },
        valueLabelFormat: function (v) { return fmt(v, 2); },
        extra: {},
      },
    ];

    const powerRows = power.levels
      .map(function (level) {
        const t = level.controllers.thermostat;
        const s = level.controllers.occupancy_aware;
        const limitOk = t.power_limit_respected && s.power_limit_respected;
        return (
          '<tr><td><strong>' + esc(level.label) + '</strong><br><span class="muted">' + fmt(level.power_fraction * 100, 0) + ' % · ' + fmt(level.heater_power_w, 0) + ' W electrical · ' + fmt(level.max_thermal_power_w, 0) + ' W heat</span></td>' +
          '<td class="num">' + fmt(level.equilibrium_temperature_at_mean_outdoor_c, 2) + '</td>' +
          '<td>' + passBadge(level.comfort_lower_reachable_at_mean_outdoor, 'Reachable', 'Not reachable') + '</td>' +
          '<td>' + passBadge(level.occupied_setpoint_reachable_at_mean_outdoor, 'Reachable', 'Not reachable') + '</td>' +
          '<td class="num">' + fmt(t.occupied_comfort_percent, 1) + ' %</td>' +
          '<td class="num">' + fmt(s.occupied_comfort_percent, 1) + ' %</td>' +
          '<td class="num">' + fmt(t.total_electrical_energy_kwh, 2) + '</td>' +
          '<td class="num">' + fmt(s.total_electrical_energy_kwh, 2) + '</td>' +
          '<td class="num">' + fmt(s.unreachable_target_steps, 0) + '</td>' +
          '<td class="num">' + fmt(Math.max(t.max_observed_electrical_power_w, s.max_observed_electrical_power_w), 0) + ' W</td>' +
          '<td>' + passBadge(limitOk, 'Respected', 'Exceeded') + '</td></tr>'
        );
      })
      .join('');

    el.innerHTML =
      kpis +
      recoveryCard +
      '<div class="callout callout--info"><strong>How the robustness tests work.</strong> Sensor noise is added only to the measured temperature seen by the controllers; the actual room temperature, occupancy and weather stay identical, and the same seeded noise sequence is reused for both controllers (common random numbers). Power limitation changes the rated heater power of the plant, so the closed-loop simulation itself runs with the reduced limit and the smart controller uses that limit in its preheat estimate.</div>' +
      '<div class="card"><div class="card-head"><div><p class="eyebrow">Robustness experiment 1</p><h3>Sensor noise</h3>' +
      '<p class="card-sub">' + esc(sensor.note) + '</p></div>' +
      '<div class="badge-row"><span class="badge badge-teal">Fixed seed ' + fmt(sensor.seed, 0) + '</span><span class="badge badge-slate">Bias ' + signed(sensor.bias_c, 2) + ' K</span><span class="badge badge-slate">' + sensor.levels.length + ' noise levels × 2 controllers</span></div>' +
      '</div>' +
      '<div class="charts-grid charts-grid--3">' +
      noiseChartConfigs.map(function (opt) {
        return '<div class="chart-mount" id="' + opt.id + '"></div>';
      }).join('') +
      '</div>' +
      '<details class="table-details" open><summary>Detailed sensor-noise results (both controllers, all levels)</summary>' +
      '<div class="table-wrap"><table class="data-table data-table--compact"><thead><tr><th>Noise level</th><th>Controller</th><th class="num">Energy (kWh)</th><th class="num">Δ energy (kWh)</th><th class="num">Comfort (%)</th><th class="num">Δ comfort (pp)</th><th class="num">Activations</th><th class="num">Δ activations</th><th class="num">ON time (h)</th><th class="num">Δ ON time (h)</th><th class="num">Below band (K·h)</th><th class="num">Unreach. steps</th></tr></thead>' +
      '<tbody>' + noiseRows + '</tbody></table></div>' +
      '<p class="footnote">Δ values are relative to the noise-free run (σ = ' + fmt(noNoise.noise_std_c, 1) + ' °C) for the same controller. A larger comfort drop for the thermostat than for the smart controller indicates that noise-induced switching is being limited.</p></details></div>' +

      '<div class="card"><div class="card-head"><div><p class="eyebrow">Robustness experiment 2</p><h3>Heater power limitation</h3>' +
      '<p class="card-sub">' + esc(power.note) + '</p></div>' +
      '<div class="badge-row">' + (allLimits ? '<span class="badge badge-green">' + icon('check') + 'All power limits respected</span>' : '<span class="badge badge-bad">' + icon('x') + 'Power limit exceeded</span>') +
      '<span class="badge badge-slate">Nominal ' + fmt(power.nominal_heater_power_w, 0) + ' W · η ' + fmt(power.heater_efficiency, 2) + '</span><span class="badge badge-slate">Mean outdoor ' + fmt(power.mean_outdoor_temperature_c, 2) + ' °C</span></div>' +
      '</div>' +
      '<div class="charts-grid charts-grid--2">' +
      powerChartConfigs.map(function (opt) {
        return '<div class="chart-mount" id="' + opt.id + '"></div>';
      }).join('') +
      '<div class="chart-mount" id="rob-chart-power-equilibrium"></div>' +
      '<div class="card chart-note-card"><p class="eyebrow">Reading the equilibrium chart</p><h3>When the heater cannot hold the band</h3>' +
      '<p>At steady state with the heater constantly ON, the room settles at T<sub>eq</sub> = T<sub>o,mean</sub> + R·(η·P<sub>h,limit</sub> + Q<sub>int</sub>). The dashed reference lines show the lower comfort limit (' + fmt(worstPower.comfort_lower_c, 1) + ' °C) and the occupied setpoint (' + fmt(worstPower.occupied_setpoint_c, 1) + ' °C).</p>' +
      '<p>Once the equilibrium temperature drops below the occupied setpoint, preheating cannot reach the target: the smart controller sets <code>target_reachable = false</code> (counted as unreachable steps) and keeps heating, and the comfort metrics show the resulting degradation instead of hiding it.</p>' +
      '<p class="muted">' + (worstPower.occupied_setpoint_reachable_at_mean_outdoor ? 'At the lowest tested power the occupied setpoint is still reachable at the mean outdoor temperature.' : 'At ' + fmt(worstPower.power_fraction * 100, 0) + ' % power the occupied setpoint is no longer reachable at the mean outdoor temperature.') + '</p>' +
      '</div>' +
      '</div>' +
      '<details class="table-details" open><summary>Detailed power-limitation results (both controllers, all levels)</summary>' +
      '<div class="table-wrap"><table class="data-table data-table--compact"><thead><tr><th>Power level</th><th class="num">Equilibrium (°C)</th><th>Comfort lower reachable</th><th>Occupied setpoint reachable</th><th class="num">Thermostat comfort</th><th class="num">Smart comfort</th><th class="num">Thermostat energy (kWh)</th><th class="num">Smart energy (kWh)</th><th class="num">Smart unreachable steps</th><th class="num">Max observed power</th><th>Power limit</th></tr></thead>' +
      '<tbody>' + powerRows + '</tbody></table></div>' +
      '<p class="footnote">Equilibrium temperature and reachability are evaluated at the mean outdoor temperature of the configured weather profile. Comfort and energy are measured from the full closed-loop simulations.</p></details></div>';

    noiseChartConfigs.forEach(function (opt) {
      const cfg = noiseBarConfig(sensor, {
        title: opt.title,
        subtitle: opt.subtitle,
        value: opt.value,
        yLabel: opt.yLabel,
        unit: opt.unit,
        valueFormat: opt.valueFormat,
        valueLabelFormat: opt.valueLabelFormat,
      });
      Charts.renderBarChart($(opt.id), Object.assign(cfg, opt.extra));
    });
    powerChartConfigs.forEach(function (opt) {
      const cfg = powerBarConfig(power, {
        title: opt.title,
        subtitle: opt.subtitle,
        value: opt.value,
        yLabel: opt.yLabel,
        unit: opt.unit,
        valueFormat: opt.valueFormat,
        valueLabelFormat: opt.valueLabelFormat,
      });
      Charts.renderBarChart($(opt.id), Object.assign(cfg, opt.extra));
    });

    Charts.renderBarChart($('rob-chart-power-equilibrium'), {
      title: 'Heating equilibrium temperature vs power limit',
      subtitle: 'Maximum steady-state temperature with heater constantly ON at the daily mean outdoor temperature',
      categories: power.levels.map(powerCategory),
      groups: [
        {
          name: 'Equilibrium temperature (heater ON)',
          color: '#0f766e',
          values: power.levels.map(function (level) { return level.equilibrium_temperature_at_mean_outdoor_c; }),
        },
      ],
      hRefs: [
        { value: power.levels[0].comfort_lower_c, label: 'Lower comfort limit ' + fmt(power.levels[0].comfort_lower_c, 1) + ' °C', color: Charts.PALETTE.ok },
        { value: power.levels[0].occupied_setpoint_c, label: 'Occupied setpoint ' + fmt(power.levels[0].occupied_setpoint_c, 1) + ' °C', color: Charts.PALETTE.target },
      ],
      xLabel: 'Heater power level',
      yLabel: 'Equilibrium indoor temperature (°C)',
      tooltipUnit: '°C',
      tooltipTitle: function (i) {
        const level = power.levels[i];
        return level.label + ' · equilibrium ' + fmt(level.equilibrium_temperature_at_mean_outdoor_c, 2) + ' °C · comfort lower reachable: ' + (level.comfort_lower_reachable_at_mean_outdoor ? 'yes' : 'no');
      },
      valueFormat: function (v) { return fmt(v, 2); },
      valueLabelFormat: function (v) { return fmt(v, 2) + '°'; },
      height: 300,
    });
  }

  // ==================================================================== exports
  function csvEscape(value) {
    if (value === null || value === undefined) return '';
    const text = String(value);
    if (/[",\r\n]/.test(text)) return '"' + text.replace(/"/g, '""') + '"';
    return text;
  }

  function csvNumber(value, digits) {
    if (typeof value !== 'number' || !Number.isFinite(value)) return '';
    const d = digits === undefined ? 6 : digits;
    const rounded = Number(value.toFixed(d));
    return String(rounded);
  }

  function toCsv(rows) {
    return rows.map(function (row) { return row.map(csvEscape).join(','); }).join('\r\n') + '\r\n';
  }

  function clockOf(totalSeconds) {
    const seconds = Math.max(0, Math.round(totalSeconds));
    const within = seconds % 86400;
    const hh = Math.floor(within / 3600);
    const mm = Math.floor((within % 3600) / 60);
    return String(hh).padStart(2, '0') + ':' + String(mm).padStart(2, '0');
  }

  function exportCell(value) {
    if (value === null || value === undefined) return '';
    if (typeof value === 'boolean') return value ? 'true' : 'false';
    if (typeof value === 'number') return csvNumber(value, 6);
    return String(value);
  }

  function buildSimulationCsv(sim) {
    const s = sim.series;
    const header = [
      'step', 'time_seconds', 'time_hours', 'day', 'clock', 'time_step_seconds',
      'indoor_temperature_c', 'measured_temperature_c', 'outdoor_temperature_c', 'target_temperature_c',
      'occupied', 'heater_on', 'heater_electrical_power_w', 'heater_thermal_power_w',
      'step_energy_kwh', 'cumulative_energy_kwh', 'controller_mode', 'target_reachable',
    ];
    const total = s.time_seconds.length;
    const rows = [header];
    for (let i = 0; i < total; i += 1) {
      const seconds = s.time_seconds[i];
      rows.push([
        i + 1,
        csvNumber(seconds, 3),
        csvNumber(s.time_hours[i], 6),
        Math.floor(seconds / 86400) + 1,
        clockOf(seconds),
        csvNumber(s.step_seconds[i], 3),
        csvNumber(s.indoor_temperature_c[i], 6),
        csvNumber(s.measured_temperature_c[i], 6),
        csvNumber(s.outdoor_temperature_c[i], 6),
        csvNumber(s.target_temperature_c[i], 6),
        s.occupied[i] ? 'true' : 'false',
        s.heater_on[i] ? 'true' : 'false',
        csvNumber(s.heater_electrical_power_w[i], 6),
        csvNumber(s.heater_thermal_power_w[i], 6),
        csvNumber(s.step_energy_kwh[i], 9),
        csvNumber(s.cumulative_energy_kwh[i], 9),
        s.controller_mode[i],
        s.target_reachable[i] ? 'true' : 'false',
      ]);
    }
    return toCsv(rows);
  }

  function comparisonCategory(metric) {
    if (metric === 'Electrical energy' || metric === 'Delivered thermal energy') return 'Energy';
    if (
      metric === 'Heater ON time' ||
      metric === 'Heater duty cycle' ||
      metric === 'Heater activations (OFF→ON)' ||
      metric === 'Unreachable preheat target steps'
    ) {
      return 'Heater operation';
    }
    if (/temperature/i.test(metric) && metric !== 'Occupied comfort') return 'Indoor temperature';
    return 'Occupied comfort';
  }

  function buildComparisonCsv(c) {
    const e = c.energy_comparison;
    const rows = [['category', 'metric', 'unit', 'conventional_thermostat', 'occupancy_aware', 'change_smart_minus_baseline']];
    rows.push([
      'Energy',
      'Electrical energy saving vs baseline',
      '%',
      '',
      csvNumber(e.energy_saving_percent, 6),
      '',
    ]);
    comparisonRows(c).forEach(function (row) {
      const digits = row.digits === 0 ? 0 : 6;
      rows.push([
        comparisonCategory(row.metric),
        row.metric,
        row.unit,
        csvNumber(row.base, digits),
        csvNumber(row.alt, digits),
        csvNumber(row.alt - row.base, digits),
      ]);
    });
    return toCsv(rows);
  }

  function buildValidationCsv(v) {
    const rows = [['section', 'item', 'metric', 'value', 'unit', 'passed', 'note']];
    function add(section, item, metric, value, unit, passed, note) {
      rows.push([section, item, metric, exportCell(value), unit || '', exportCell(passed), note || '']);
    }
    const counts = v.summary_counts;
    const ref = v.reference_conditions;
    const a = v.analytical_comparison;
    const ts = v.time_step_sensitivity;

    add('summary', 'overall', 'status', v.status, '', v.status === 'passed', 'Overall validation status');
    add('summary', 'overall', 'physical_checks_passed', counts.physical_checks_passed, 'checks', counts.physical_checks_passed === counts.physical_checks_total, 'of ' + counts.physical_checks_total);
    add('summary', 'overall', 'physical_checks_total', counts.physical_checks_total, 'checks', '');
    add('summary', 'overall', 'analytical_cases_passed', counts.analytical_cases_passed, 'cases', counts.analytical_cases_passed === counts.analytical_cases_total, 'of ' + counts.analytical_cases_total);
    add('summary', 'overall', 'analytical_cases_total', counts.analytical_cases_total, 'cases', '');
    add('summary', 'overall', 'time_step_sensitivity_passed', counts.time_step_sensitivity_passed, 'boolean', counts.time_step_sensitivity_passed);

    add('reference_conditions', 'reference', 'outdoor_profile', ref.outdoor_profile, '', '');
    add('reference_conditions', 'reference', 'outdoor_temperature_c', ref.outdoor_temperature_c, 'degC', '');
    add('reference_conditions', 'reference', 'duration_hours', ref.duration_hours, 'h', '');
    add('reference_conditions', 'reference', 'time_step_seconds', ref.time_step_seconds, 's', '');
    add('reference_conditions', 'reference', 'time_step_levels_seconds', (ref.time_step_levels_seconds || ts.steps.map(function (s) { return s.time_step_seconds; })).join('; '), 's', '');
    add('reference_conditions', 'reference', 'analytical_tolerance_c', ref.analytical_tolerance_c, 'K', '');

    add('analytical_comparison', 'summary', 'initial_indoor_temperature_c', a.initial_indoor_temperature_c, 'degC', '');
    add('analytical_comparison', 'summary', 'time_constant_s', a.time_constant_s, 's', '');
    add('analytical_comparison', 'summary', 'equilibrium_heater_off_c', a.equilibrium_heater_off_c, 'degC', '');
    add('analytical_comparison', 'summary', 'equilibrium_heater_on_c', a.equilibrium_heater_on_c, 'degC', '');
    add('analytical_comparison', 'summary', 'tolerance_c', a.tolerance_c, 'K', '');
    add('analytical_comparison', 'summary', 'passed', a.passed, 'boolean', a.passed);
    a.cases.forEach(function (c) {
      const item = c.case;
      add('analytical_case', item, 'delivered_thermal_power_w', c.delivered_thermal_power_w, 'W', '');
      add('analytical_case', item, 'analytical_final_temperature_c', c.analytical_final_temperature_c, 'degC', '');
      add('analytical_case', item, 'numerical_final_temperature_c', c.numerical_final_temperature_c, 'degC', '');
      add('analytical_case', item, 'absolute_error_c', c.absolute_error_c, 'K', '');
      add('analytical_case', item, 'relative_error_percent', c.relative_error_percent, '%', '');
      add('analytical_case', item, 'within_tolerance', c.within_tolerance, 'boolean', c.within_tolerance);
      add('analytical_case', item, 'result', c.passed ? 'pass' : 'fail', '', c.passed, c.note || '');
    });

    add('time_step_sensitivity', 'summary', 'errors_decrease_as_step_shrinks', ts.errors_decrease_as_step_shrinks, 'boolean', ts.errors_decrease_as_step_shrinks === true);
    add('time_step_sensitivity', 'summary', 'all_within_tolerance', ts.all_within_tolerance, 'boolean', ts.all_within_tolerance);
    add('time_step_sensitivity', 'summary', 'passed', ts.passed, 'boolean', ts.passed);
    ts.steps.forEach(function (entry) {
      ['heater_on', 'heater_off'].forEach(function (caseKey) {
        const c = entry.cases[caseKey];
        const item = 'dt_' + String(entry.time_step_seconds).replace('.', 'p') + 's_' + caseKey;
        add('time_step_case', item, 'time_step_seconds', entry.time_step_seconds, 's', '');
        add('time_step_case', item, 'stable', entry.stable, 'boolean', entry.stable);
        add('time_step_case', item, 'numerical_final_temperature_c', entry.stable ? c.numerical_final_temperature_c : null, 'degC', '');
        add('time_step_case', item, 'analytical_final_temperature_c', c.analytical_final_temperature_c, 'degC', '');
        add('time_step_case', item, 'absolute_error_c', entry.stable ? c.absolute_error_c : null, 'K', '');
        add('time_step_case', item, 'relative_error_percent', entry.stable ? c.relative_error_percent : null, '%', '');
        add('time_step_case', item, 'within_tolerance', entry.stable && c.within_tolerance, 'boolean', entry.stable && c.within_tolerance);
        add('time_step_case', item, 'result', entry.stable && c.within_tolerance ? 'pass' : 'fail', '', entry.stable && c.within_tolerance, c.note || '');
      });
    });

    v.physical_checks.forEach(function (check) {
      add('physical_check', check.id, 'result', check.passed ? 'pass' : 'fail', '', check.passed, check.name + ' — ' + check.detail);
    });
    return toCsv(rows);
  }

  function buildRobustnessCsv(r) {
    const rows = [['experiment', 'level', 'level_label', 'controller', 'metric', 'value', 'unit', 'passed', 'note']];
    function add(experiment, levelId, levelLabel, controller, metric, value, unit, passed, note) {
      rows.push([experiment, levelId, levelLabel, controller, metric, exportCell(value), unit || '', exportCell(passed), note || '']);
    }
    const sensor = r.sensor_noise;
    const power = r.power_limitation;
    const controllerIds = ['thermostat', 'occupancy_aware'];

    add('sensor_noise', 'all', 'All noise levels', 'both', 'seed', sensor.seed, '', '', 'Fixed seed; identical noise sequence for both controllers');
    add('sensor_noise', 'all', 'All noise levels', 'both', 'bias_c', sensor.bias_c, 'K', '', 'Sensor bias applied at every noise level');
    sensor.levels.forEach(function (level) {
      add('sensor_noise', level.id, level.label, 'both', 'noise_std_c', level.noise_std_c, 'degC', '');
      add('sensor_noise', level.id, level.label, 'both', 'bias_c', level.bias_c, 'K', '');
      add('sensor_noise', level.id, level.label, 'both', 'seed', level.seed, '', '');
      controllerIds.forEach(function (cid) {
        const m = level.controllers[cid];
        const ch = level.change_vs_no_noise[cid];
        add('sensor_noise', level.id, level.label, cid, 'total_electrical_energy_kwh', m.total_electrical_energy_kwh, 'kWh');
        add('sensor_noise', level.id, level.label, cid, 'energy_delta_kwh', ch.energy_delta_kwh, 'kWh', '', 'vs noise-free run');
        add('sensor_noise', level.id, level.label, cid, 'occupied_comfort_percent', m.occupied_comfort_percent, '%');
        add('sensor_noise', level.id, level.label, cid, 'comfort_delta_percentage_points', ch.comfort_delta_percentage_points, 'pp', '', 'vs noise-free run');
        add('sensor_noise', level.id, level.label, cid, 'occupied_discomfort_hours', m.occupied_discomfort_seconds / 3600, 'h');
        add('sensor_noise', level.id, level.label, cid, 'occupied_degree_hours_below', m.occupied_degree_hours_below, 'K.h');
        add('sensor_noise', level.id, level.label, cid, 'occupied_degree_hours_above', m.occupied_degree_hours_above, 'K.h');
        add('sensor_noise', level.id, level.label, cid, 'max_occupied_comfort_deviation_c', m.max_occupied_comfort_deviation_c, 'K');
        add('sensor_noise', level.id, level.label, cid, 'heater_on_hours', m.heater_on_hours, 'h');
        add('sensor_noise', level.id, level.label, cid, 'heater_on_hours_delta', ch.heater_on_hours_delta, 'h', '', 'vs noise-free run');
        add('sensor_noise', level.id, level.label, cid, 'heater_activation_count', m.heater_activation_count, 'count');
        add('sensor_noise', level.id, level.label, cid, 'switching_delta', ch.switching_delta, 'count', '', 'vs noise-free run');
        add('sensor_noise', level.id, level.label, cid, 'indoor_temperature_std_c', m.indoor_temperature_std_c, 'K');
        add('sensor_noise', level.id, level.label, cid, 'min_indoor_temperature_c', m.min_indoor_temperature_c, 'degC');
        add('sensor_noise', level.id, level.label, cid, 'max_indoor_temperature_c', m.max_indoor_temperature_c, 'degC');
        add('sensor_noise', level.id, level.label, cid, 'final_indoor_temperature_c', m.final_indoor_temperature_c, 'degC');
        add('sensor_noise', level.id, level.label, cid, 'unreachable_target_steps', m.unreachable_target_steps, 'steps');
      });
    });

    add('power_limitation', 'all', 'All power levels', 'both', 'nominal_heater_power_w', power.nominal_heater_power_w, 'W', '', 'Rated heater power of the submitted config');
    add('power_limitation', 'all', 'All power levels', 'both', 'heater_efficiency', power.heater_efficiency, '', '');
    add('power_limitation', 'all', 'All power levels', 'both', 'mean_outdoor_temperature_c', power.mean_outdoor_temperature_c, 'degC', '');
    add('power_limitation', 'all', 'All power levels', 'both', 'all_power_limits_respected', power.all_power_limits_respected, 'boolean', power.all_power_limits_respected);
    power.levels.forEach(function (level) {
      add('power_limitation', level.id, level.label, 'both', 'power_fraction', level.power_fraction, 'fraction of nominal');
      add('power_limitation', level.id, level.label, 'both', 'heater_power_w', level.heater_power_w, 'W');
      add('power_limitation', level.id, level.label, 'both', 'max_electrical_power_w', level.max_electrical_power_w, 'W');
      add('power_limitation', level.id, level.label, 'both', 'max_thermal_power_w', level.max_thermal_power_w, 'W');
      add('power_limitation', level.id, level.label, 'both', 'equilibrium_temperature_at_mean_outdoor_c', level.equilibrium_temperature_at_mean_outdoor_c, 'degC');
      add('power_limitation', level.id, level.label, 'both', 'comfort_lower_reachable_at_mean_outdoor', level.comfort_lower_reachable_at_mean_outdoor, 'boolean', level.comfort_lower_reachable_at_mean_outdoor, 'comfort lower ' + level.comfort_lower_c + ' degC');
      add('power_limitation', level.id, level.label, 'both', 'occupied_setpoint_reachable_at_mean_outdoor', level.occupied_setpoint_reachable_at_mean_outdoor, 'boolean', level.occupied_setpoint_reachable_at_mean_outdoor, 'occupied setpoint ' + level.occupied_setpoint_c + ' degC');
      controllerIds.forEach(function (cid) {
        const m = level.controllers[cid];
        add('power_limitation', level.id, level.label, cid, 'total_electrical_energy_kwh', m.total_electrical_energy_kwh, 'kWh');
        add('power_limitation', level.id, level.label, cid, 'occupied_comfort_percent', m.occupied_comfort_percent, '%');
        add('power_limitation', level.id, level.label, cid, 'occupied_discomfort_hours', m.occupied_discomfort_seconds / 3600, 'h');
        add('power_limitation', level.id, level.label, cid, 'occupied_degree_hours_below', m.occupied_degree_hours_below, 'K.h');
        add('power_limitation', level.id, level.label, cid, 'occupied_degree_hours_above', m.occupied_degree_hours_above, 'K.h');
        add('power_limitation', level.id, level.label, cid, 'max_occupied_comfort_deviation_c', m.max_occupied_comfort_deviation_c, 'K');
        add('power_limitation', level.id, level.label, cid, 'heater_on_hours', m.heater_on_hours, 'h');
        add('power_limitation', level.id, level.label, cid, 'heater_activation_count', m.heater_activation_count, 'count');
        add('power_limitation', level.id, level.label, cid, 'indoor_temperature_std_c', m.indoor_temperature_std_c, 'K');
        add('power_limitation', level.id, level.label, cid, 'min_indoor_temperature_c', m.min_indoor_temperature_c, 'degC');
        add('power_limitation', level.id, level.label, cid, 'max_indoor_temperature_c', m.max_indoor_temperature_c, 'degC');
        add('power_limitation', level.id, level.label, cid, 'final_indoor_temperature_c', m.final_indoor_temperature_c, 'degC');
        add('power_limitation', level.id, level.label, cid, 'unreachable_target_steps', m.unreachable_target_steps, 'steps');
        add('power_limitation', level.id, level.label, cid, 'max_observed_electrical_power_w', m.max_observed_electrical_power_w, 'W');
        add('power_limitation', level.id, level.label, cid, 'max_observed_thermal_power_w', m.max_observed_thermal_power_w, 'W');
        add('power_limitation', level.id, level.label, cid, 'power_limit_respected', m.power_limit_respected, 'boolean', m.power_limit_respected);
      });
    });
    return toCsv(rows);
  }

  function buildSummaryMarkdown(state, generatedAt) {
    const c = state.comparison;
    const when = generatedAt || new Date().toISOString().replace('T', ' ').slice(0, 19) + ' UTC';
    if (!c) {
      return '# Intelligent Thermal Comfort Control — experiment summary\n\nGenerated: ' + when + '\n\nNo full experiment has been run yet.\n';
    }
    const cfg = c.config;
    const sim = cfg.simulation;
    const ph = cfg.physical;
    const th = cfg.controllers.thermostat;
    const oa = cfg.controllers.occupancy_aware;
    const e = c.energy_comparison;
    const cmf = c.comfort_comparison;
    const verdict = verdictInfo(c.summary.verdict);
    const outdoor = sim.outdoor_temperature;
    const occ = occupancySummary(sim.occupancy_schedule);
    const scheduleText = sim.occupancy_schedule
      .map(function (period) { return period.start + '–' + period.end; })
      .join(', ');
    const v = state.validation;
    const r = state.robustness;
    const lines = [];

    lines.push('# Intelligent Thermal Comfort Control — experiment summary');
    lines.push('');
    lines.push('Generated: ' + when);
    lines.push('');
    lines.push('Experiment: **' + (state.scenarioLabel || 'Custom configuration') + '**' +
      (state.appliedAt ? ' · applied ' + state.appliedAt : ''));
    lines.push('');
    lines.push('## 1. Experiment conditions');
    lines.push('');
    lines.push('- Outdoor temperature: ' + (outdoor.profile === 'constant'
      ? fmt(outdoor.constant_temperature_c, 1) + ' °C (constant)'
      : 'daily cosine profile, mean ' + fmt(outdoor.mean_temperature_c, 1) + ' °C, amplitude ±' + fmt(outdoor.amplitude_c, 1) + ' K, peak at ' + fmt(outdoor.peak_hour, 1) + ':00'));
    lines.push('- Horizon: ' + fmt(sim.duration_hours, 0) + ' h with Δt = ' + fmt(sim.time_step_seconds, 0) + ' s (' + c.baseline.steps + ' steps per controller)');
    lines.push('- Occupancy schedule (daily): ' + scheduleText + (occ ? ' (' + fmt(occ.hours, 1) + ' h/day)' : ''));
    lines.push('- Comfort band (evaluation only): ' + fmt(cfg.comfort.lower_c, 1) + '–' + fmt(cfg.comfort.upper_c, 1) + ' °C');
    lines.push('- Thermal plant: R = ' + fmt(ph.thermal_resistance_k_per_w, 4) + ' K/W, C = ' + fmt(ph.thermal_capacitance_j_per_k, 0) + ' J/K (τ = R·C = ' + fmt(ph.thermal_resistance_k_per_w * ph.thermal_capacitance_j_per_k, 0) + ' s = ' + fmt(ph.thermal_resistance_k_per_w * ph.thermal_capacitance_j_per_k / 3600, 2) + ' h), P_h = ' + fmt(ph.heater_power_w, 1) + ' W, η = ' + fmt(ph.heater_efficiency, 3) + ', Q_int = ' + fmt(ph.internal_heat_gains_w, 1) + ' W, T_i(0) = ' + fmt(ph.initial_indoor_temperature_c, 1) + ' °C');
    lines.push('- Sensor: T_meas = T_actual + b + ε, b = ' + fmt(sim.sensor.bias_c, 2) + ' °C, σ = ' + fmt(sim.sensor.noise_std_c, 2) + ' °C, seed = ' + fmt(sim.sensor.seed, 0));
    lines.push('- Baseline (Strategy 1, conventional thermostat): setpoint ' + fmt(th.setpoint_c, 1) + ' °C, switch ON below ' + fmt(th.lower_threshold_c, 1) + ' °C, switch OFF above ' + fmt(th.upper_threshold_c, 1) + ' °C, fixed regardless of occupancy');
    lines.push('- Alternative (Strategy 2, occupancy-aware): occupied setpoint ' + fmt(oa.occupied_setpoint_c, 1) + ' °C, setback ' + fmt(oa.setback_setpoint_c, 1) + ' °C, occupied hysteresis ±' + fmt(oa.occupied_hysteresis_band_c, 2) + ' K, setback hysteresis ±' + fmt(oa.unoccupied_hysteresis_band_c, 2) + ' K, preheat lead time ' + fmt(oa.preheat_lead_time_minutes, 0) + ' min');
    lines.push('');
    lines.push('## 2. Headline comparison (identical conditions)');
    lines.push('');
    lines.push('| Category | Metric | Unit | Conventional thermostat (baseline) | Occupancy-aware (smart) | Change (smart − baseline) |');
    lines.push('| --- | --- | --- | ---: | ---: | ---: |');
    comparisonRows(c).forEach(function (row) {
      lines.push('| ' + comparisonCategory(row.metric) + ' | ' + row.metric + ' | ' + row.unit + ' | ' +
        fmt(row.base, row.digits) + ' | ' + fmt(row.alt, row.digits) + ' | ' + signed(row.alt - row.base, row.digits) + ' |');
    });
    lines.push('');
    lines.push('- Electrical energy saving: **' + (e.energy_saving_percent === null ? 'n/a' : fmt(e.energy_saving_percent, 2) + ' %') + '** (' + fmt(e.energy_difference_kwh, 3) + ' kWh, baseline − smart)');
    lines.push('- Occupied comfort change: **' + (cmf.comfort_difference_percentage_points === null ? 'n/a' : signed(cmf.comfort_difference_percentage_points, 2) + ' pp') + '** (' + fmt(cmf.baseline_occupied_comfort_percent, 2) + ' % → ' + fmt(cmf.alternative_occupied_comfort_percent, 2) + ' %)');
    lines.push('- Verdict: **' + verdict.title + '** (`' + c.summary.verdict + '`)');
    lines.push('- Identical plant, weather, occupancy, time grid and sensor across both runs: **' + (c.identical_conditions.all_identical ? 'verified' : 'NOT verified') + '**');
    lines.push('');
    lines.push('> ' + c.summary.overall_statement);
    lines.push('');
    lines.push('## 3. Model validation');
    lines.push('');
    if (v) {
      lines.push('- Overall status: **' + v.status + '**');
      lines.push('- Physical checks: ' + v.summary_counts.physical_checks_passed + ' / ' + v.summary_counts.physical_checks_total + ' passed');
      lines.push('- Analytical comparison: ' + v.summary_counts.analytical_cases_passed + ' / ' + v.summary_counts.analytical_cases_total + ' open-loop cases within ±' + fmt(v.analytical_comparison.tolerance_c, 2) + ' K at Δt = ' + fmt(v.analytical_comparison.time_step_seconds, 0) + ' s (τ = ' + fmt(v.analytical_comparison.time_constant_s, 0) + ' s; T_eq OFF = ' + fmt(v.analytical_comparison.equilibrium_heater_off_c, 3) + ' °C, T_eq ON = ' + fmt(v.analytical_comparison.equilibrium_heater_on_c, 3) + ' °C)');
      lines.push('- Time-step sensitivity: ' + v.time_step_sensitivity.steps.map(function (entry) {
        return 'Δt ' + fmt(entry.time_step_seconds, 0) + ' s → |err| ON ' + (isNum(entry.cases.heater_on.absolute_error_c) ? fmt(entry.cases.heater_on.absolute_error_c, 4) : 'n/a') + ' K / OFF ' + (isNum(entry.cases.heater_off.absolute_error_c) ? fmt(entry.cases.heater_off.absolute_error_c, 4) : 'n/a') + ' K';
      }).join('; '));
      lines.push('- Errors decrease as the step shrinks: **' + (v.time_step_sensitivity.errors_decrease_as_step_shrinks ? 'yes' : 'no') + '**; passing: **' + (v.time_step_sensitivity.passed ? 'yes' : 'no') + '**');
    } else {
      lines.push('- Validation results were not available when this summary was generated.');
    }
    lines.push('');
    lines.push('## 4. Robustness');
    lines.push('');
    if (r) {
      const sensor = r.sensor_noise;
      const power = r.power_limitation;
      lines.push('### Sensor noise (fixed seed ' + sensor.seed + ', bias ' + fmt(sensor.bias_c, 2) + ' °C)');
      lines.push('');
      sensor.levels.forEach(function (level) {
        const t = level.controllers.thermostat;
        const s = level.controllers.occupancy_aware;
        const tc = level.change_vs_no_noise.thermostat;
        const sc = level.change_vs_no_noise.occupancy_aware;
        lines.push('- ' + level.label + ': thermostat ' + fmt(t.occupied_comfort_percent, 1) + ' % comfort (' + signed(tc.comfort_delta_percentage_points, 2) + ' pp), ' + fmt(t.total_electrical_energy_kwh, 2) + ' kWh, ' + t.heater_activation_count + ' activations (' + signed(tc.switching_delta, 0) + ') · smart ' + fmt(s.occupied_comfort_percent, 1) + ' % comfort (' + signed(sc.comfort_delta_percentage_points, 2) + ' pp), ' + fmt(s.total_electrical_energy_kwh, 2) + ' kWh, ' + s.heater_activation_count + ' activations (' + signed(sc.switching_delta, 0) + ')');
      });
      lines.push('');
      lines.push('### Heater power limitation');
      lines.push('');
      lines.push('- Power limits respected in every run: **' + (power.all_power_limits_respected ? 'yes' : 'no') + '**');
      power.levels.forEach(function (level) {
        const t = level.controllers.thermostat;
        const s = level.controllers.occupancy_aware;
        lines.push('- ' + level.label + ' (' + fmt(level.heater_power_w, 0) + ' W electrical, ' + fmt(level.max_thermal_power_w, 0) + ' W heat, equilibrium ' + fmt(level.equilibrium_temperature_at_mean_outdoor_c, 2) + ' °C at mean outdoor ' + fmt(level.mean_outdoor_temperature_c, 2) + ' °C): thermostat ' + fmt(t.occupied_comfort_percent, 1) + ' % comfort / ' + fmt(t.total_electrical_energy_kwh, 2) + ' kWh · smart ' + fmt(s.occupied_comfort_percent, 1) + ' % comfort / ' + fmt(s.total_electrical_energy_kwh, 2) + ' kWh · unreachable preheat steps (smart) ' + s.unreachable_target_steps + ' · comfort lower reachable at mean outdoor: ' + (level.comfort_lower_reachable_at_mean_outdoor ? 'yes' : 'no') + ', occupied setpoint reachable: ' + (level.occupied_setpoint_reachable_at_mean_outdoor ? 'yes' : 'no'));
      });
    } else {
      lines.push('- Robustness results were not available when this summary was generated.');
    }
    lines.push('');
    lines.push('## 5. Notes and exports');
    lines.push('');
    c.summary.notes.forEach(function (note) { lines.push('- ' + note); });
    lines.push('- All numbers in this summary come from the local FastAPI backend; nothing is mocked or hardcoded in the dashboard.');
    lines.push('- Companion exports: simulation_<controller>.csv (per-step time series), comparison_metrics.csv, validation_results.csv, robustness_results.csv.');
    lines.push('');
    return lines.join('\n');
  }

  // ==================================================================== results
  function exportButton(exportId, label, filename, primary, disabled, disabledReason) {
    return (
      '<button type="button" class="btn ' + (primary ? 'btn-primary' : 'btn-secondary') + '" data-export="' + esc(exportId) + '"' +
      (disabled ? ' disabled title="' + esc(disabledReason || 'Not available yet') + '"' : '') + '>' +
      icon('download') + '<span>' + esc(label) + '</span></button>' +
      '<p class="export-file"><code>' + esc(filename) + '</code>' + (disabled && disabledReason ? ' · ' + esc(disabledReason) : '') + '</p>'
    );
  }

  function datasetRow(label, value, note) {
    return '<div class="dataset-row"><span class="dataset-label">' + esc(label) + '</span><strong class="dataset-value">' + esc(value) + '</strong><span class="dataset-note">' + esc(note || '') + '</span></div>';
  }

  function renderResults(state) {
    const el = $('results-content');
    if (!el) return;
    if (!state.comparison) {
      el.innerHTML = pendingHtml(
        state,
        'comparison',
        'Waiting for experiment results…',
        'Exports become available as soon as the full experiment finishes.'
      );
      return;
    }
    const c = state.comparison;
    const v = state.validation;
    const r = state.robustness;
    const cfg = c.config;
    const live = state.live;
    const liveLabel = live ? CONTROLLERS[live.controller].short : 'No simulation';
    const liveNote = live
      ? (state.liveSource === 'single'
          ? 'Single-controller run via POST /api/simulate' + (state.formDirty || state.singleStale ? ' · form changed since' : '')
          : 'From the full comparison run' + (state.formDirty ? ' · form changed since' : ''))
      : 'No live simulation available';
    const occ = occupancySummary(cfg.simulation.occupancy_schedule);

    const datasetCard =
      '<div class="card"><div class="card-head"><div><h3>Current dataset</h3>' +
      '<p class="card-sub">Everything below was produced by the FastAPI backend from the configuration applied to the last full experiment.</p></div>' +
      (state.scenarioLabel ? '<span class="badge badge-teal">' + esc(state.scenarioLabel) + '</span>' : '<span class="badge badge-slate">Custom configuration</span>') +
      '</div>' +
      '<div class="dataset-list">' +
      datasetRow('Comparison', c.baseline.steps + ' steps × 2 controllers', fmt(cfg.simulation.duration_hours, 0) + ' h at Δt = ' + fmt(cfg.simulation.time_step_seconds, 0) + ' s · ' + (occ ? fmt(occ.hours, 1) + ' occupied h/day' : 'schedule') + ' · applied ' + (state.appliedAt || '—')) +
      datasetRow('Validation', v ? v.status.toUpperCase() : 'not available', v ? v.summary_counts.physical_checks_passed + '/' + v.summary_counts.physical_checks_total + ' physical checks · ' + v.summary_counts.analytical_cases_passed + '/' + v.summary_counts.analytical_cases_total + ' analytical cases' : 'Run the full experiment') +
      datasetRow('Robustness', r ? (r.sensor_noise.levels.length + r.power_limitation.levels.length + ' levels · ' + (r.sensor_noise.levels.length + r.power_limitation.levels.length) * 2 + ' runs') : 'not available', r ? 'Power limits respected: ' + (r.power_limitation.all_power_limits_respected ? 'yes' : 'no') + ' · noise seed ' + r.sensor_noise.seed : 'Run the full experiment') +
      datasetRow('Live view', liveLabel, liveNote) +
      '</div></div>';

    const exportCards =
      '<div class="export-grid">' +
      '<div class="card export-card"><p class="eyebrow">Time series</p><h3>Simulation CSV</h3>' +
      '<p>Full per-step record for each controller from the last full experiment: actual, measured, outdoor and target temperatures, occupancy, heater command, electrical and thermal power, step and cumulative energy, operating mode and reachability flag.</p>' +
      '<div class="export-actions">' +
      exportButton('sim-thermostat', 'Thermostat series', 'simulation_thermostat.csv', false, !c.baseline) +
      exportButton('sim-occupancy', 'Occupancy-aware series', 'simulation_occupancy_aware.csv', false, !c.alternative) +
      exportButton('sim-live', 'Current live view (' + liveLabel + ')', live ? 'simulation_' + live.controller + '_live.csv' : 'simulation_live.csv', false, !live, 'No live simulation') +
      '</div></div>' +
      '<div class="card export-card"><p class="eyebrow">Comparison</p><h3>Comparison CSV</h3>' +
      '<p>Every recorded metric side by side for the baseline thermostat and the occupancy-aware controller, with units and the change (smart − baseline), plus the relative electrical energy saving.</p>' +
      '<div class="export-actions">' + exportButton('comparison', 'Download comparison CSV', 'comparison_metrics.csv', true, false) + '</div></div>' +
      '<div class="card export-card"><p class="eyebrow">Model verification</p><h3>Validation CSV</h3>' +
      '<p>Tidy long-format export of the validation report: reference conditions, physical checks with their detail text, analytical comparison cases with errors, and every time-step sensitivity case with pass/fail flags.</p>' +
      '<div class="export-actions">' + exportButton('validation', 'Download validation CSV', 'validation_results.csv', false, !v, 'Run the full experiment') + '</div></div>' +
      '<div class="card export-card"><p class="eyebrow">Robustness</p><h3>Robustness CSV</h3>' +
      '<p>Tidy long-format export of all sensor-noise and heater-power runs: metrics per level and controller, deltas versus the noise-free run, reachability and power-limit checks.</p>' +
      '<div class="export-actions">' + exportButton('robustness', 'Download robustness CSV', 'robustness_results.csv', false, !r, 'Run the full experiment') + '</div></div>' +
      '<div class="card export-card export-card--wide"><p class="eyebrow">Report</p><h3>Concise experiment summary</h3>' +
      '<p>Markdown summary with the experiment conditions, the headline comparison table, the honest verdict, validation status and robustness highlights — ready to paste into the project report. It is regenerated from the current results each time you download it.</p>' +
      '<div class="export-actions">' + exportButton('summary', 'Download summary (Markdown)', 'experiment_summary.md', true, false) + '</div></div>' +
      '</div>';

    const md = buildSummaryMarkdown(state);
    const previewCard =
      '<div class="card"><div class="card-head"><div><h3>Summary preview</h3>' +
      '<p class="card-sub">Exactly what the Markdown summary export contains right now (generated ' + esc(md.split('\n')[2].replace('Generated: ', '')) + ').</p></div></div>' +
      '<pre class="summary-preview" id="summary-preview" tabindex="0" aria-label="Summary preview">' + esc(md) + '</pre></div>' +
      '<div class="callout callout--info"><strong>Export notes.</strong> Files are generated in your browser from the real backend responses currently displayed and saved through a local download — no data leaves this computer. If you change form values after a full experiment, the comparison, validation, robustness and summary exports still describe the last full experiment; use “Run single simulation” and the live-view export to inspect new form values without overwriting the full dataset.</div>';

    el.innerHTML = datasetCard + exportCards + previewCard;
  }

  // =================================================================== public API
  global.Dash = {
    CONTROLLERS: CONTROLLERS,
    MODES: MODES,
    FIELD_GROUPS: FIELD_GROUPS,
    RULES: RULES,
    fmt: fmt,
    signed: signed,
    humanizeKey: humanizeKey,
    icon: icon,
    badge: badge,
    passBadge: passBadge,
    clockParts: clockParts,
    buildConfigForm: buildConfigForm,
    populateConfigForm: populateConfigForm,
    readConfigForm: readConfigForm,
    validateConfig: validateConfig,
    showFormErrors: showFormErrors,
    clearFormErrors: clearFormErrors,
    mapServerErrors: mapServerErrors,
    renderHints: renderHints,
    syncOutdoorFields: syncOutdoorFields,
    renderScheduleRows: renderScheduleRows,
    readSchedule: readSchedule,
    scheduleRowHtml: scheduleRowHtml,
    renumberSchedule: renumberSchedule,
    parseClock: parseClock,
    scheduleIntervals: scheduleIntervals,
    occupancySummary: occupancySummary,
    renderScenarios: renderScenarioList,
    renderScenarioList: renderScenarioList,
    renderOverview: renderOverview,
    renderControls: renderControls,
    renderLive: renderLive,
    updateLiveCursor: updateLiveCursor,
    renderComparison: renderComparison,
    renderValidation: renderValidation,
    renderRobustness: renderRobustness,
    renderResults: renderResults,
    loadingCard: loadingCard,
    errorCard: errorCard,
    emptyCard: emptyCard,
    offlineCard: offlineCard,
    buildSimulationCsv: buildSimulationCsv,
    buildComparisonCsv: buildComparisonCsv,
    buildValidationCsv: buildValidationCsv,
    buildRobustnessCsv: buildRobustnessCsv,
    buildSummaryMarkdown: buildSummaryMarkdown,
  };
})(window);
