// Render a sanitized dashboard HTML template inside an iframe with injected data.
(function () {
  'use strict';

  const $ = (s) => document.querySelector(s);

  document.addEventListener('DOMContentLoaded', () => {
    const frame = $('#dashboard-frame');
    const fullFrame = $('#fullscreen-frame');
    const loading = $('#dashboard-loading');
    const errorBox = $('#dashboard-error');
    const reloadBtn = $('#reload-dashboard-btn');
    const refreshBtn = $('#refresh-btn-dashboard');
    const downloadBtn = $('#download-btn-dashboard');

    const template = window.dynadashDashboardTemplateHtml;
    const data = window.dynadashDatasetJson;

    function build(html, rows) {
      const safeData = Array.isArray(rows) ? rows : [];
      const script = `<script>window.dynadashData=${JSON.stringify(safeData)};
        if(window.Chart){Chart.defaults.maintainAspectRatio=true;Chart.defaults.aspectRatio=2;}
        <\/script>`;
      const headEnd = html.toLowerCase().lastIndexOf('</head>');
      if (headEnd !== -1) return html.slice(0, headEnd) + script + html.slice(headEnd);
      const bodyStart = html.toLowerCase().indexOf('<body');
      if (bodyStart !== -1) {
        const after = html.indexOf('>', bodyStart) + 1;
        return html.slice(0, after) + script + html.slice(after);
      }
      return script + html;
    }

    function showError(msg) {
      if (loading) loading.style.display = 'none';
      if (frame) frame.style.display = 'none';
      if (errorBox) {
        errorBox.style.display = 'block';
        const p = errorBox.querySelector('p');
        if (p) p.textContent = msg;
      }
    }

    function load() {
      if (!frame || !template) { showError('Dashboard content missing.'); return; }
      if (loading) loading.style.display = 'flex';
      if (errorBox) errorBox.style.display = 'none';
      if (frame) frame.style.display = 'none';

      try {
        const parsed = typeof data === 'string' ? JSON.parse(data) : data;
        const doc = build(template, parsed);
        frame.onload = () => {
          if (loading) loading.style.display = 'none';
          frame.style.display = 'block';
        };
        frame.srcdoc = doc;
        if (fullFrame) fullFrame.srcdoc = doc;
      } catch (err) {
        showError('Failed to load dashboard: ' + err.message);
      }
    }

    [reloadBtn, refreshBtn].forEach((b) => b && b.addEventListener('click', load));

    if (downloadBtn) {
      downloadBtn.addEventListener('click', () => {
        try {
          const parsed = typeof data === 'string' ? JSON.parse(data) : data;
          const blob = new Blob([build(template, parsed)], { type: 'text/html;charset=utf-8' });
          const url = URL.createObjectURL(blob);
          const a = document.createElement('a');
          a.href = url;
          a.download = 'dynadash_dashboard.html';
          document.body.appendChild(a);
          a.click();
          a.remove();
          URL.revokeObjectURL(url);
        } catch (err) {
          alert('Download failed: ' + err.message);
        }
      });
    }

    load();
  });
})();
