/*
 * Lightweight, dependency-free SVG chart library for the dashboard.
 *
 * Two chart types are provided:
 *   - renderLineChart(mount, options)  line / step / area time-series charts
 *   - renderBarChart(mount, options)   grouped vertical bar charts
 *
 * Both support axis labels with units, legends, grid lines, optional
 * reference lines/bands and pointer-driven tooltips (mouse, pen and touch).
 * Charts are rendered with a fixed SVG viewBox and scale responsively via CSS.
 */
(function (global) {
  'use strict';

  const NS = 'http://www.w3.org/2000/svg';
  const WIDTH = 860;
  let uidCounter = 0;

  const PALETTE = {
    indoor: '#0f766e',
    indoorSoft: '#2dd4bf',
    measured: '#8b9bb0',
    outdoor: '#2563eb',
    target: '#d97706',
    baseline: '#64748b',
    alternative: '#0f766e',
    heater: '#dc2626',
    cumulative: '#d97706',
    ok: '#15803d',
    bad: '#b91c1c',
    occupiedBand: 'rgba(13, 148, 136, 0.085)',
    occupiedBandStroke: 'rgba(13, 148, 136, 0.35)',
    comfortBand: 'rgba(22, 163, 74, 0.13)',
    comfortBandStroke: 'rgba(22, 163, 74, 0.45)',
    tolerance: '#b91c1c',
    grid: '#e4eaf1',
    axis: '#94a3b8',
    text: '#475569',
    textStrong: '#0f172a',
    reference: '#94a3b8',
  };

  // ------------------------------------------------------------------ utilities
  function clear(node) {
    while (node.firstChild) node.removeChild(node.firstChild);
  }

  function escapeHtml(value) {
    return String(value === null || value === undefined ? '' : value)
      .replace(/&/g, '&amp;')
      .replace(/</g, '&lt;')
      .replace(/>/g, '&gt;')
      .replace(/"/g, '&quot;')
      .replace(/'/g, '&#39;');
  }

  function trimZeros(text) {
    if (text.indexOf('.') === -1) return text;
    return text.replace(/\.?0+$/, '');
  }

  function defaultFormat(value) {
    if (typeof value !== 'number' || !Number.isFinite(value)) return '—';
    const abs = Math.abs(value);
    if (abs === 0) return '0';
    if (abs >= 1000) return value.toLocaleString('en-US', { maximumFractionDigits: 0 });
    if (abs >= 100) return trimZeros(value.toFixed(1));
    if (abs >= 1) return trimZeros(value.toFixed(2));
    return trimZeros(value.toFixed(3));
  }

  function clamp(value, lo, hi) {
    return Math.min(Math.max(value, lo), hi);
  }

  function svg(tag, attrs, text) {
    const node = document.createElementNS(NS, tag);
    if (attrs) {
      Object.keys(attrs).forEach((key) => {
        const value = attrs[key];
        if (value === null || value === undefined || value === false) return;
        node.setAttribute(key, String(value));
      });
    }
    if (text !== undefined && text !== null) node.textContent = String(text);
    return node;
  }

  /** Round a raw step to a readable 1 / 2 / 2.5 / 5 / 10 multiple of a power of ten. */
  function niceStep(range, count) {
    if (!(range > 0)) return 1;
    const raw = range / Math.max(1, count);
    const power = Math.pow(10, Math.floor(Math.log10(raw)));
    const fraction = raw / power;
    let nice;
    if (fraction <= 1) nice = 1;
    else if (fraction <= 2) nice = 2;
    else if (fraction <= 2.5) nice = 2.5;
    else if (fraction <= 5) nice = 5;
    else nice = 10;
    return nice * power;
  }

  function ticksFor(min, max, count) {
    if (!Number.isFinite(min) || !Number.isFinite(max) || max <= min) return [min];
    const step = niceStep(max - min, count || 5);
    const start = Math.ceil(min / step - 1e-9) * step;
    const out = [];
    for (let i = 0; i < 100; i += 1) {
      const value = start + i * step;
      if (value > max + step * 1e-7) break;
      out.push(Number(value.toFixed(10)));
    }
    return out.length ? out : [min, max];
  }

  function ticksUpTo(yMax, count) {
    const step = niceStep(yMax, count || 5);
    const out = [];
    for (let i = 0; i <= 100; i += 1) {
      const value = i * step;
      if (value > yMax + step * 1e-6) break;
      out.push(Number(value.toFixed(10)));
    }
    if (!out.length) out.push(0);
    if (out[out.length - 1] < yMax - step * 0.25) out.push(Number(yMax.toFixed(10)));
    return out;
  }

  function downsample(data, maxPoints) {
    if (!Array.isArray(data) || data.length <= maxPoints) return data;
    const stride = Math.ceil(data.length / maxPoints);
    const out = [];
    for (let i = 0; i < data.length; i += stride) out.push(data[i]);
    if (out[out.length - 1] !== data[data.length - 1]) out.push(data[data.length - 1]);
    return out;
  }

  function nearestPoint(points, x) {
    let lo = 0;
    let hi = points.length - 1;
    if (x <= points[0][0]) return points[0];
    if (x >= points[hi][0]) return points[hi];
    while (hi - lo > 1) {
      const mid = (lo + hi) >> 1;
      if (points[mid][0] <= x) lo = mid;
      else hi = mid;
    }
    return x - points[lo][0] <= points[hi][0] - x ? points[lo] : points[hi];
  }

  function buildPath(points, sx, sy, step) {
    let d = '';
    for (let i = 0; i < points.length; i += 1) {
      const x = sx(points[i][0]);
      const y = sy(points[i][1]);
      if (i === 0) {
        d += 'M ' + x.toFixed(2) + ' ' + y.toFixed(2);
      } else if (step) {
        const previousY = sy(points[i - 1][1]);
        d += ' L ' + x.toFixed(2) + ' ' + previousY.toFixed(2) + ' L ' + x.toFixed(2) + ' ' + y.toFixed(2);
      } else {
        d += ' L ' + x.toFixed(2) + ' ' + y.toFixed(2);
      }
    }
    return d;
  }

  function emptyState(message) {
    const node = document.createElement('div');
    node.className = 'chart-empty';
    node.textContent = message;
    return node;
  }

  // --------------------------------------------------------------- DOM helpers
  function buildHeader(cfg, legendItems) {
    const head = document.createElement('div');
    head.className = 'chart-head';
    const titles = document.createElement('div');
    titles.className = 'chart-titles';
    if (cfg.title) {
      const h = document.createElement('h4');
      h.className = 'chart-title';
      h.textContent = cfg.title;
      titles.appendChild(h);
    }
    if (cfg.subtitle) {
      const p = document.createElement('p');
      p.className = 'chart-subtitle';
      p.textContent = cfg.subtitle;
      titles.appendChild(p);
    }
    head.appendChild(titles);
    if (legendItems && legendItems.length) {
      const ul = document.createElement('ul');
      ul.className = 'chart-legend';
      legendItems.forEach((item) => {
        const li = document.createElement('li');
        const sw = document.createElement('span');
        sw.className = 'legend-swatch legend-' + (item.type || 'line');
        sw.style.setProperty('--swatch-color', item.color || PALETTE.reference);
        li.appendChild(sw);
        li.appendChild(document.createTextNode(item.label));
        ul.appendChild(li);
      });
      head.appendChild(ul);
    }
    return head;
  }

  function makePlotWrap(svgRoot) {
    const plotWrap = document.createElement('div');
    plotWrap.className = 'chart-plot';
    plotWrap.appendChild(svgRoot);
    const tooltip = document.createElement('div');
    tooltip.className = 'chart-tooltip';
    tooltip.setAttribute('aria-hidden', 'true');
    plotWrap.appendChild(tooltip);
    return { plotWrap, tooltip };
  }

  function positionTooltip(tooltip, plotWrap, clientX, clientY) {
    const wrapRect = plotWrap.getBoundingClientRect();
    const tw = tooltip.offsetWidth;
    const th = tooltip.offsetHeight;
    let left = clientX - wrapRect.left + 14;
    if (left + tw > wrapRect.width - 4) left = clientX - wrapRect.left - tw - 14;
    left = Math.max(4, Math.min(left, Math.max(4, wrapRect.width - tw - 4)));
    let top = clientY - wrapRect.top - th - 12;
    if (top < 4) top = clientY - wrapRect.top + 16;
    top = Math.max(4, Math.min(top, Math.max(4, wrapRect.height - th - 4)));
    tooltip.style.left = left + 'px';
    tooltip.style.top = top + 'px';
  }

  // ----------------------------------------------------------------- line chart
  function renderLineChart(mount, config) {
    if (!mount) return null;
    clear(mount);
    mount.classList.add('chart');
    const cfg = config || {};

    const rawSeries = (cfg.series || []).filter((s) => s && Array.isArray(s.data) && s.data.length > 0);
    const series = rawSeries
      .map((s, index) => ({
        name: s.name || 'Series ' + (index + 1),
        color: s.color || [PALETTE.indoor, PALETTE.outdoor, PALETTE.target, PALETTE.measured][index % 4],
        step: Boolean(s.step),
        fill: Boolean(s.fill),
        dashed: Boolean(s.dashed),
        width: s.width || 2.2,
        fillOpacity: s.fillOpacity === undefined ? 0.16 : s.fillOpacity,
        format: s.format,
        hideInTooltip: Boolean(s.hideInTooltip),
        points: downsample(s.data, cfg.maxPoints || 2600)
          .map((p) => [Number(p[0]), Number(p[1])])
          .filter((p) => Number.isFinite(p[0]) && Number.isFinite(p[1]))
          .sort((a, b) => a[0] - b[0]),
      }))
      .filter((s) => s.points.length > 0);

    const legendItems = series.map((s) => ({
      label: s.name,
      color: s.color,
      type: s.fill ? 'area' : s.step ? 'step' : s.dashed ? 'dash' : 'line',
    }));
    if (cfg.legendExtras) cfg.legendExtras.forEach((item) => legendItems.push(item));

    if (!series.length) {
      mount.appendChild(buildHeader(cfg, []));
      mount.appendChild(emptyState('No data available for this chart.'));
      return null;
    }

    const H = cfg.height || 320;
    const margin = { top: 18, right: 28, bottom: 56, left: 70 };
    const plotW = WIDTH - margin.left - margin.right;
    const plotH = H - margin.top - margin.bottom;
    const left = margin.left;
    const top = margin.top;
    const right = left + plotW;
    const bottom = top + plotH;

    // x domain ---------------------------------------------------------------
    let xMin = Infinity;
    let xMax = -Infinity;
    if (Array.isArray(cfg.xDomain)) {
      xMin = cfg.xDomain[0];
      xMax = cfg.xDomain[1];
    } else {
      series.forEach((s) => {
        xMin = Math.min(xMin, s.points[0][0]);
        xMax = Math.max(xMax, s.points[s.points.length - 1][0]);
      });
      if (xMax === xMin) xMax = xMin + 1;
    }

    // y domain ---------------------------------------------------------------
    let yMin;
    let yMax;
    if (Array.isArray(cfg.yDomain)) {
      yMin = cfg.yDomain[0];
      yMax = cfg.yDomain[1];
    } else {
      const values = [];
      series.forEach((s) => s.points.forEach((p) => values.push(p[1])));
      (cfg.hRefs || []).forEach((ref) => {
        if (Number.isFinite(ref.value)) values.push(ref.value);
      });
      (cfg.yBands || []).forEach((band) => {
        if (cfg.includeBandsInDomain) {
          values.push(band.from, band.to);
        }
      });
      yMin = Math.min.apply(null, values);
      yMax = Math.max.apply(null, values);
      if (cfg.yIncludeZero) {
        yMin = Math.min(0, yMin);
        yMax = Math.max(0, yMax);
      }
      if (yMax === yMin) {
        yMin -= 1;
        yMax += 1;
      }
      const pad = (yMax - yMin) * (cfg.yPad === undefined ? 0.08 : cfg.yPad);
      yMin -= pad;
      yMax += pad;
      if (cfg.yIncludeZero) yMin = Math.max(0, yMin);
      if (cfg.yClampMin !== undefined) yMin = Math.max(cfg.yClampMin, yMin);
      if (cfg.yClampMax !== undefined) yMax = Math.min(cfg.yClampMax, yMax);
      if (yMax <= yMin) yMax = yMin + 1;
    }

    const sx = (x) => left + ((x - xMin) / (xMax - xMin)) * plotW;
    const sy = (y) => bottom - ((y - yMin) / (yMax - yMin)) * plotH;
    const yFormat = cfg.yTickFormat || cfg.valueFormat || defaultFormat;
    const xFormat = cfg.xFormat || defaultFormat;
    const xTooltipFormat = cfg.xTooltipFormat || xFormat;
    const tooltipValueFormat = cfg.tooltipValueFormat || cfg.valueFormat || defaultFormat;

    // ticks ------------------------------------------------------------------
    let xTicks;
    if (Array.isArray(cfg.xTicks) && cfg.xTicks.length) {
      xTicks = cfg.xTicks.filter((tick) => tick.value >= xMin - 1e-9 && tick.value <= xMax + 1e-9);
    } else {
      xTicks = ticksFor(xMin, xMax, 6).map((value) => ({ value, label: xFormat(value) }));
      if (!xTicks.length) xTicks = [{ value: xMin, label: xFormat(xMin) }, { value: xMax, label: xFormat(xMax) }];
    }
    let yTickValues;
    if (Array.isArray(cfg.yTicks) && cfg.yTicks.length) {
      yTickValues = cfg.yTicks.slice();
    } else {
      yTickValues = ticksFor(yMin, yMax, cfg.yTickCount || 5);
    }

    // SVG skeleton -----------------------------------------------------------
    const svgRoot = svg('svg', {
      viewBox: '0 0 ' + WIDTH + ' ' + H,
      class: 'chart-svg',
      role: 'img',
      'aria-label': cfg.ariaLabel || cfg.title || 'Line chart',
      preserveAspectRatio: 'xMidYMid meet',
    });
    const clipId = 'chart-clip-' + (++uidCounter);
    const defs = svg('defs');
    const clip = svg('clipPath', { id: clipId });
    clip.appendChild(svg('rect', { x: left, y: top, width: plotW, height: plotH }));
    defs.appendChild(clip);
    svgRoot.appendChild(defs);

    svgRoot.appendChild(
      svg('rect', { x: left, y: top, width: plotW, height: plotH, fill: '#fbfdff', stroke: 'none' })
    );

    // occupancy / event bands (x ranges)
    (cfg.bands || []).forEach((band) => {
      const x1 = clamp(sx(band.from), left, right);
      const x2 = clamp(sx(band.to), left, right);
      if (x2 - x1 <= 0) return;
      svgRoot.appendChild(
        svg('rect', {
          x: x1,
          y: top,
          width: x2 - x1,
          height: plotH,
          fill: band.color || PALETTE.occupiedBand,
        })
      );
    });

    // horizontal target / comfort bands (y ranges)
    (cfg.yBands || []).forEach((band) => {
      const a = sy(clamp(band.from, yMin, yMax));
      const b = sy(clamp(band.to, yMin, yMax));
      svgRoot.appendChild(
        svg('rect', {
          x: left,
          y: Math.min(a, b),
          width: plotW,
          height: Math.abs(b - a),
          fill: band.color || PALETTE.comfortBand,
        })
      );
    });

    // grid + y ticks
    yTickValues.forEach((value) => {
      if (value < yMin - 1e-9 || value > yMax + 1e-9) return;
      const y = sy(value);
      svgRoot.appendChild(
        svg('line', { x1: left, x2: right, y1: y, y2: y, stroke: PALETTE.grid, 'stroke-width': 1 })
      );
      svgRoot.appendChild(
        svg('text', { x: left - 10, y: y + 4, 'text-anchor': 'end', class: 'chart-tick-label' }, yFormat(value))
      );
    });

    // x ticks
    xTicks.forEach((tick) => {
      const x = sx(tick.value);
      if (x < left - 0.5 || x > right + 0.5) return;
      svgRoot.appendChild(
        svg('line', {
          x1: x,
          x2: x,
          y1: top,
          y2: bottom,
          stroke: PALETTE.grid,
          'stroke-width': 1,
          'stroke-dasharray': '2 4',
        })
      );
      svgRoot.appendChild(
        svg('text', { x, y: bottom + 20, 'text-anchor': 'middle', class: 'chart-tick-label' }, tick.label)
      );
    });

    // axes
    svgRoot.appendChild(
      svg('line', { x1: left, x2: right, y1: bottom, y2: bottom, stroke: PALETTE.axis, 'stroke-width': 1.2 })
    );
    svgRoot.appendChild(
      svg('line', { x1: left, x2: left, y1: top, y2: bottom, stroke: PALETTE.axis, 'stroke-width': 1.2 })
    );

    if (cfg.xLabel) {
      svgRoot.appendChild(
        svg('text', { x: left + plotW / 2, y: H - 10, 'text-anchor': 'middle', class: 'chart-axis-label' }, cfg.xLabel)
      );
    }
    if (cfg.yLabel) {
      const cy = top + plotH / 2;
      svgRoot.appendChild(
        svg(
          'text',
          {
            x: 18,
            y: cy,
            'text-anchor': 'middle',
            class: 'chart-axis-label',
            transform: 'rotate(-90 18 ' + cy + ')',
          },
          cfg.yLabel
        )
      );
    }

    // reference lines
    (cfg.hRefs || []).forEach((ref) => {
      if (!Number.isFinite(ref.value) || ref.value < yMin || ref.value > yMax) return;
      const y = sy(ref.value);
      const color = ref.color || PALETTE.tolerance;
      svgRoot.appendChild(
        svg('line', {
          x1: left,
          x2: right,
          y1: y,
          y2: y,
          stroke: color,
          'stroke-width': 1.3,
          'stroke-dasharray': '6 5',
        })
      );
      if (ref.label) {
        svgRoot.appendChild(
          svg(
            'text',
            {
              x: right - 6,
              y: y - 6,
              'text-anchor': 'end',
              class: 'chart-ref-label',
              fill: color,
              stroke: '#fbfdff',
              'stroke-width': 3,
              'paint-order': 'stroke',
            },
            ref.label
          )
        );
      }
    });

    // series
    const seriesGroup = svg('g', { 'clip-path': 'url(#' + clipId + ')' });
    const baseValue = clamp(0, yMin, yMax);
    const baseY = sy(baseValue);
    series.forEach((s) => {
      const linePath = buildPath(s.points, sx, sy, s.step);
      if (s.fill) {
        const firstX = sx(s.points[0][0]);
        const lastX = sx(s.points[s.points.length - 1][0]);
        const areaPath = linePath + ' L ' + lastX.toFixed(2) + ' ' + baseY.toFixed(2) + ' L ' + firstX.toFixed(2) + ' ' + baseY.toFixed(2) + ' Z';
        seriesGroup.appendChild(
          svg('path', { d: areaPath, fill: s.color, 'fill-opacity': s.fillOpacity, stroke: 'none' })
        );
      }
      seriesGroup.appendChild(
        svg('path', {
          d: linePath,
          fill: 'none',
          stroke: s.color,
          'stroke-width': s.width,
          'stroke-linejoin': 'round',
          'stroke-linecap': 'round',
          'stroke-dasharray': s.dashed ? '5 5' : null,
        })
      );
    });
    svgRoot.appendChild(seriesGroup);

    // hover helpers + live cursor
    const hoverLine = svg('line', {
      class: 'chart-hover-line',
      x1: 0,
      x2: 0,
      y1: top,
      y2: bottom,
      visibility: 'hidden',
    });
    svgRoot.appendChild(hoverLine);
    const hoverDots = series.map((s) => {
      const dot = svg('circle', {
        r: 4.2,
        fill: '#ffffff',
        stroke: s.color,
        'stroke-width': 2.4,
        visibility: 'hidden',
      });
      svgRoot.appendChild(dot);
      return dot;
    });
    const cursorLine = svg('line', {
      class: 'chart-live-cursor',
      x1: 0,
      x2: 0,
      y1: top,
      y2: bottom,
      visibility: 'hidden',
    });
    svgRoot.appendChild(cursorLine);
    const capture = svg('rect', {
      x: left,
      y: top,
      width: plotW,
      height: plotH,
      fill: 'transparent',
      class: 'chart-capture',
    });
    svgRoot.appendChild(capture);

    const wrap = makePlotWrap(svgRoot);
    const plotWrap = wrap.plotWrap;
    const tooltip = wrap.tooltip;

    function hideHover() {
      hoverLine.setAttribute('visibility', 'hidden');
      hoverDots.forEach((dot) => dot.setAttribute('visibility', 'hidden'));
      tooltip.classList.remove('is-visible');
    }

    function showHover(clientX, clientY) {
      const rect = svgRoot.getBoundingClientRect();
      if (!rect.width || !rect.height) return;
      const vx = ((clientX - rect.left) / rect.width) * WIDTH;
      if (vx < left || vx > right) {
        hideHover();
        return;
      }
      const xValue = xMin + ((vx - left) / plotW) * (xMax - xMin);
      const anchor = nearestPoint(series[0].points, xValue);
      const anchorX = anchor[0];
      const px = sx(anchorX);
      hoverLine.setAttribute('x1', px);
      hoverLine.setAttribute('x2', px);
      hoverLine.setAttribute('visibility', 'visible');

      const rows = [];
      series.forEach((s, idx) => {
        const p = nearestPoint(s.points, anchorX);
        const tolerance = (xMax - xMin) * 0.02;
        if (Math.abs(p[0] - anchorX) > tolerance) {
          hoverDots[idx].setAttribute('visibility', 'hidden');
        } else {
          hoverDots[idx].setAttribute('cx', sx(p[0]));
          hoverDots[idx].setAttribute('cy', sy(p[1]));
          hoverDots[idx].setAttribute('visibility', 'visible');
        }
        if (s.hideInTooltip) return;
        const valueFormatter = s.format || tooltipValueFormat;
        rows.push(
          '<div class="tt-row"><span class="tt-swatch" style="background:' +
            escapeHtml(s.color) +
            '"></span><span class="tt-name">' +
            escapeHtml(s.name) +
            '</span><span class="tt-value">' +
            escapeHtml(valueFormatter(p[1])) +
            '</span></div>'
        );
      });

      tooltip.innerHTML =
        '<div class="tt-title">' +
        escapeHtml(xTooltipFormat(anchorX)) +
        '</div>' +
        rows.join('') +
        (cfg.tooltipFooter ? '<div class="tt-foot">' + escapeHtml(cfg.tooltipFooter) + '</div>' : '');
      tooltip.classList.add('is-visible');
      positionTooltip(tooltip, plotWrap, clientX, clientY);
    }

    capture.addEventListener('pointermove', (event) => showHover(event.clientX, event.clientY));
    capture.addEventListener('pointerdown', (event) => showHover(event.clientX, event.clientY));
    capture.addEventListener('pointerleave', hideHover);
    capture.addEventListener('pointercancel', hideHover);

    const head = buildHeader(cfg, legendItems);
    mount.appendChild(head);
    mount.appendChild(plotWrap);

    mount.__chart = {
      type: 'line',
      sx,
      sy,
      xMin,
      xMax,
      cursorLine,
      width: WIDTH,
      height: H,
      left,
      top,
      plotWidth: plotW,
      plotHeight: plotH,
    };
    return mount.__chart;
  }

  // ------------------------------------------------------------------ bar chart
  function renderBarChart(mount, config) {
    if (!mount) return null;
    clear(mount);
    mount.classList.add('chart');
    const cfg = config || {};
    const categories = cfg.categories || [];
    const groups = (cfg.groups || [])
      .filter((g) => g && Array.isArray(g.values))
      .map((g, index) => ({
        name: g.name || 'Series ' + (index + 1),
        color: g.color || [PALETTE.baseline, PALETTE.alternative, PALETTE.target][index % 3],
        colors: Array.isArray(g.colors) ? g.colors : null,
        values: g.values,
        format: g.format,
      }));

    let legendItems;
    if (cfg.colorByCategory && groups[0].colors) {
      legendItems = categories.map((category, i) => ({
        label: String(category).split('\n')[0],
        color: groups[0].colors[i % groups[0].colors.length] || groups[0].color,
        type: 'box',
      }));
    } else {
      legendItems = groups.map((g) => ({ label: g.name, color: g.color, type: 'box' }));
    }
    (cfg.hRefs || []).forEach((ref) => {
      if (ref.label) legendItems.push({ label: ref.label, color: ref.color || PALETTE.tolerance, type: 'dash' });
    });
    if (cfg.legendExtras) cfg.legendExtras.forEach((item) => legendItems.push(item));

    if (!categories.length || !groups.length) {
      mount.appendChild(buildHeader(cfg, []));
      mount.appendChild(emptyState('No data available for this chart.'));
      return null;
    }

    const H = cfg.height || 300;
    const margin = { top: 24, right: 24, bottom: 64, left: 70 };
    const plotW = WIDTH - margin.left - margin.right;
    const plotH = H - margin.top - margin.bottom;
    const left = margin.left;
    const top = margin.top;
    const right = left + plotW;
    const bottom = top + plotH;

    // y scale ----------------------------------------------------------------
    let maxValue = 0;
    groups.forEach((g) =>
      g.values.forEach((value) => {
        if (Number.isFinite(value)) maxValue = Math.max(maxValue, value);
      })
    );
    (cfg.hRefs || []).forEach((ref) => {
      if (Number.isFinite(ref.value)) maxValue = Math.max(maxValue, ref.value);
    });

    let yMax;
    let yTickValues;
    if (cfg.yMax !== undefined && cfg.yMax !== null) {
      yMax = cfg.yMax;
      yTickValues = cfg.yTicks || ticksUpTo(yMax, cfg.yTickCount || 5);
    } else {
      const target = maxValue > 0 ? maxValue * 1.12 : 1;
      const step = niceStep(target, cfg.yTickCount || 5);
      yMax = Math.max(step, Math.ceil(target / step - 1e-9) * step);
      yTickValues = [];
      const tickCount = Math.round(yMax / step);
      for (let i = 0; i <= tickCount; i += 1) yTickValues.push(Number((i * step).toFixed(10)));
    }
    const sy = (value) => bottom - (Math.max(0, value) / yMax) * plotH;
    const valueFormat = cfg.valueFormat || defaultFormat;
    const labelFormat = cfg.valueLabelFormat || valueFormat;
    const yTickFormat = cfg.yTickFormat || valueFormat;
    const showValues = cfg.showValues !== false;

    const svgRoot = svg('svg', {
      viewBox: '0 0 ' + WIDTH + ' ' + H,
      class: 'chart-svg',
      role: 'img',
      'aria-label': cfg.ariaLabel || cfg.title || 'Bar chart',
      preserveAspectRatio: 'xMidYMid meet',
    });
    svgRoot.appendChild(
      svg('rect', { x: left, y: top, width: plotW, height: plotH, fill: '#fbfdff', stroke: 'none' })
    );

    // grid + y ticks
    yTickValues.forEach((value) => {
      const y = sy(value);
      if (y < top - 1) return;
      svgRoot.appendChild(
        svg('line', { x1: left, x2: right, y1: y, y2: y, stroke: PALETTE.grid, 'stroke-width': 1 })
      );
      svgRoot.appendChild(
        svg('text', { x: left - 10, y: y + 4, 'text-anchor': 'end', class: 'chart-tick-label' }, yTickFormat(value))
      );
    });

    // axes
    svgRoot.appendChild(
      svg('line', { x1: left, x2: right, y1: bottom, y2: bottom, stroke: PALETTE.axis, 'stroke-width': 1.2 })
    );
    svgRoot.appendChild(
      svg('line', { x1: left, x2: left, y1: top, y2: bottom, stroke: PALETTE.axis, 'stroke-width': 1.2 })
    );
    if (cfg.yLabel) {
      const cy = top + plotH / 2;
      svgRoot.appendChild(
        svg(
          'text',
          {
            x: 18,
            y: cy,
            'text-anchor': 'middle',
            class: 'chart-axis-label',
            transform: 'rotate(-90 18 ' + cy + ')',
          },
          cfg.yLabel
        )
      );
    }
    if (cfg.xLabel) {
      svgRoot.appendChild(
        svg('text', { x: left + plotW / 2, y: H - 9, 'text-anchor': 'middle', class: 'chart-axis-label' }, cfg.xLabel)
      );
    }

    const n = categories.length;
    const bandW = plotW / n;
    const inner = Math.min(18, bandW * 0.08);
    const usable = bandW - inner * 2;
    const nGroups = groups.length;
    const gap = nGroups > 1 ? Math.min(12, usable * 0.08) : 0;
    const barW = Math.max(6, Math.min(54, (usable - gap * (nGroups - 1)) / nGroups));
    const groupW = barW * nGroups + gap * (nGroups - 1);

    // hover highlight bands (drawn below the bars)
    const highlights = categories.map((_, i) => {
      const rect = svg('rect', {
        x: left + i * bandW + 3,
        y: top,
        width: bandW - 6,
        height: plotH,
        rx: 6,
        fill: '#0f766e',
        'fill-opacity': 0.06,
        visibility: 'hidden',
      });
      svgRoot.appendChild(rect);
      return rect;
    });

    // bars
    categories.forEach((category, i) => {
      const bandX = left + i * bandW;
      const startX = bandX + (bandW - groupW) / 2;
      groups.forEach((group, gi) => {
        const raw = group.values[i];
        const value = Number.isFinite(raw) ? raw : 0;
        const x = startX + gi * (barW + gap);
        const y = sy(value);
        const height = Math.max(0, bottom - y);
        const barColor = group.colors && group.colors[i] !== undefined ? group.colors[i] : group.color;
        svgRoot.appendChild(
          svg('rect', {
            x,
            y,
            width: barW,
            height,
            rx: Math.min(4, barW / 3),
            fill: barColor,
            class: 'chart-bar',
          })
        );
        if (showValues) {
          const label = labelFormat(value);
          if (label !== '—' && height > 0.5) {
            svgRoot.appendChild(
              svg(
                'text',
                {
                  x: x + barW / 2,
                  y: Math.max(top + 4, y - 6),
                  'text-anchor': 'middle',
                  class: 'chart-value-label',
                },
                label
              )
            );
          }
        }
      });

      // category labels (support "\n" for two-line labels)
      const lines = String(category).split('\n');
      lines.forEach((line, li) => {
        svgRoot.appendChild(
          svg(
            'text',
            {
              x: bandX + bandW / 2,
              y: bottom + 20 + li * 14,
              'text-anchor': 'middle',
              class: 'chart-tick-label',
            },
            line
          )
        );
      });
    });

    // reference lines
    (cfg.hRefs || []).forEach((ref) => {
      if (!Number.isFinite(ref.value) || ref.value < 0 || ref.value > yMax) return;
      const y = sy(ref.value);
      const color = ref.color || PALETTE.tolerance;
      svgRoot.appendChild(
        svg('line', {
          x1: left,
          x2: right,
          y1: y,
          y2: y,
          stroke: color,
          'stroke-width': 1.3,
          'stroke-dasharray': '6 5',
        })
      );
      if (ref.label) {
        svgRoot.appendChild(
          svg(
            'text',
            {
              x: left + 6,
              y: y - 6,
              'text-anchor': 'start',
              class: 'chart-ref-label',
              fill: color,
              stroke: '#fbfdff',
              'stroke-width': 3,
              'paint-order': 'stroke',
            },
            ref.label
          )
        );
      }
    });

    const wrap = makePlotWrap(svgRoot);
    const plotWrap = wrap.plotWrap;
    const tooltip = wrap.tooltip;

    function hideAll() {
      highlights.forEach((rect) => rect.setAttribute('visibility', 'hidden'));
      tooltip.classList.remove('is-visible');
    }

    categories.forEach((category, i) => {
      const capture = svg('rect', {
        x: left + i * bandW,
        y: top,
        width: bandW,
        height: plotH,
        fill: 'transparent',
        class: 'chart-capture',
      });
      function show(event) {
        highlights.forEach((rect, idx) => rect.setAttribute('visibility', idx === i ? 'visible' : 'hidden'));
        const lines = String(category).split('\n');
        const title = cfg.tooltipTitle ? cfg.tooltipTitle(i) : lines.join(' ');
        const rows = groups.map((group) => {
          const value = group.values[i];
          const formatter = group.format || valueFormat;
          const unit = cfg.tooltipUnit ? ' ' + cfg.tooltipUnit : '';
          const swatchColor =
            group.colors && group.colors[i] !== undefined ? group.colors[i] : group.color;
          return (
            '<div class="tt-row"><span class="tt-swatch" style="background:' +
            escapeHtml(swatchColor) +
            '"></span><span class="tt-name">' +
            escapeHtml(group.name) +
            '</span><span class="tt-value">' +
            escapeHtml(formatter(value) + unit) +
            '</span></div>'
          );
        });
        tooltip.innerHTML = '<div class="tt-title">' + escapeHtml(title) + '</div>' + rows.join('');
        tooltip.classList.add('is-visible');
        positionTooltip(tooltip, plotWrap, event.clientX, event.clientY);
      }
      capture.addEventListener('pointermove', show);
      capture.addEventListener('pointerdown', show);
      capture.addEventListener('pointerleave', hideAll);
      capture.addEventListener('pointercancel', hideAll);
      svgRoot.appendChild(capture);
    });

    mount.appendChild(buildHeader(cfg, legendItems));
    mount.appendChild(plotWrap);
    mount.__chart = { type: 'bar' };
    return mount.__chart;
  }

  // ------------------------------------------------------------- live cursor
  function setCursor(mount, xValue) {
    const meta = mount && mount.__chart;
    if (!meta || !meta.cursorLine) return;
    if (
      xValue === null ||
      xValue === undefined ||
      !Number.isFinite(xValue) ||
      xValue < meta.xMin - 1e-9 ||
      xValue > meta.xMax + 1e-9
    ) {
      meta.cursorLine.setAttribute('visibility', 'hidden');
      return;
    }
    const px = meta.sx(xValue);
    meta.cursorLine.setAttribute('x1', px);
    meta.cursorLine.setAttribute('x2', px);
    meta.cursorLine.setAttribute('visibility', 'visible');
  }

  function hideCursor(mount) {
    setCursor(mount, null);
  }

  global.Charts = {
    PALETTE,
    WIDTH,
    defaultFormat,
    ticksFor,
    ticksUpTo,
    niceStep,
    escapeHtml,
    clear,
    renderLineChart,
    renderBarChart,
    setCursor,
    hideCursor,
  };
})(window);
