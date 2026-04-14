// Upload page: drag-drop, preview, processing modal. Vanilla JS.
(function () {
  'use strict';

  const $ = (s) => document.querySelector(s);

  document.addEventListener('DOMContentLoaded', () => {
    const dropZone = $('#drop-zone');
    const fileInput = $('#file');
    const fileInfo = $('#file-info');
    const fileName = $('#file-name');
    const removeBtn = $('#remove-file');
    const previewBtn = $('#preview-btn');
    const previewBox = $('#preview-container');
    const previewContent = $('#preview-content');
    const form = $('#upload-form');
    const modal = $('#processing-modal');

    function setFile(file) {
      if (!file) {
        fileInfo.classList.add('hidden');
        previewBtn.classList.add('hidden');
        previewBox.classList.add('hidden');
        return;
      }
      fileName.textContent = file.name;
      fileInfo.classList.remove('hidden');
      previewBtn.classList.remove('hidden');
    }

    if (dropZone) {
      dropZone.addEventListener('click', (e) => {
        if (e.target.closest('button')) return;
        fileInput.click();
      });
      ['dragover', 'dragenter'].forEach((ev) =>
        dropZone.addEventListener(ev, (e) => {
          e.preventDefault();
          dropZone.classList.add('is-dragover');
        })
      );
      ['dragleave', 'drop'].forEach((ev) =>
        dropZone.addEventListener(ev, (e) => {
          e.preventDefault();
          dropZone.classList.remove('is-dragover');
        })
      );
      dropZone.addEventListener('drop', (e) => {
        const files = e.dataTransfer && e.dataTransfer.files;
        if (files && files.length) {
          fileInput.files = files;
          setFile(files[0]);
        }
      });
    }

    if (fileInput) {
      fileInput.addEventListener('change', () => setFile(fileInput.files[0]));
    }
    if (removeBtn) {
      removeBtn.addEventListener('click', () => {
        fileInput.value = '';
        setFile(null);
      });
    }

    if (previewBtn) {
      previewBtn.addEventListener('click', () => {
        const file = fileInput.files[0];
        if (!file) return;
        const reader = new FileReader();
        reader.onload = (e) => {
          const text = e.target.result;
          if (file.name.toLowerCase().endsWith('.csv')) {
            previewContent.innerHTML = renderCsv(text);
          } else if (file.name.toLowerCase().endsWith('.json')) {
            try {
              const data = JSON.parse(text);
              previewContent.innerHTML =
                '<pre style="margin:0;white-space:pre-wrap;font-size:0.85rem;">' +
                escapeHtml(JSON.stringify(data, null, 2).slice(0, 4000)) +
                '</pre>';
            } catch (err) {
              previewContent.innerHTML =
                '<div class="alert alert-danger">Invalid JSON</div>';
            }
          }
          previewBox.classList.remove('hidden');
        };
        reader.readAsText(file.slice(0, 200 * 1024));
      });
    }

    if (form) {
      form.addEventListener('submit', () => {
        if (modal) modal.classList.remove('hidden');
      });
    }
  });

  function renderCsv(text) {
    const rows = text.split(/\r?\n/).slice(0, 10).filter(Boolean);
    let html = '<div class="table-wrap"><table><thead><tr>';
    const header = splitCsvRow(rows[0] || '');
    header.forEach((h) => (html += '<th>' + escapeHtml(h) + '</th>'));
    html += '</tr></thead><tbody>';
    rows.slice(1).forEach((r) => {
      html += '<tr>';
      splitCsvRow(r).forEach((c) => (html += '<td>' + escapeHtml(c) + '</td>'));
      html += '</tr>';
    });
    return html + '</tbody></table></div>';
  }

  function splitCsvRow(row) {
    const out = [];
    let cur = '', inQ = false;
    for (let i = 0; i < row.length; i++) {
      const ch = row[i];
      if (ch === '"') { inQ = !inQ; continue; }
      if (ch === ',' && !inQ) { out.push(cur); cur = ''; continue; }
      cur += ch;
    }
    out.push(cur);
    return out;
  }

  function escapeHtml(s) {
    return String(s).replace(/[&<>"']/g, (c) => ({
      '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;', "'": '&#39;',
    })[c]);
  }
})();
