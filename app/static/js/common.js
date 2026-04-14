// DynaDash — shared bootstrap (vanilla JS, no jQuery).
(function () {
  'use strict';

  const $ = (sel, root) => (root || document).querySelector(sel);
  const $$ = (sel, root) => Array.from((root || document).querySelectorAll(sel));

  function initUserMenu() {
    const btn = $('#user-menu-button');
    const menu = $('#user-menu');
    if (!btn || !menu) return;
    btn.addEventListener('click', (e) => {
      e.stopPropagation();
      menu.classList.toggle('hidden');
    });
    document.addEventListener('click', (e) => {
      if (!menu.classList.contains('hidden') &&
          !menu.contains(e.target) && !btn.contains(e.target)) {
        menu.classList.add('hidden');
      }
    });
  }

  function initFlashes() {
    $$('.flash button').forEach((btn) => {
      btn.addEventListener('click', () => btn.closest('.flash').remove());
    });
    setTimeout(() => {
      $$('.flash').forEach((flash) => {
        flash.classList.add('is-leaving');
        setTimeout(() => flash.remove(), 300);
      });
    }, 5000);
  }

  function initModals() {
    // Generic modal: trigger has [data-modal-open="#id"], close has [data-modal-close]
    $$('[data-modal-open]').forEach((trigger) => {
      trigger.addEventListener('click', (e) => {
        e.preventDefault();
        const target = $(trigger.dataset.modalOpen);
        if (target) target.classList.remove('hidden');
      });
    });
    $$('[data-modal-close]').forEach((el) => {
      el.addEventListener('click', () => {
        const modal = el.closest('.modal-backdrop');
        if (modal) modal.classList.add('hidden');
      });
    });
    $$('.modal-backdrop').forEach((bd) => {
      bd.addEventListener('click', (e) => {
        if (e.target === bd) bd.classList.add('hidden');
      });
    });
    document.addEventListener('keydown', (e) => {
      if (e.key === 'Escape') {
        $$('.modal-backdrop:not(.hidden)').forEach((bd) => bd.classList.add('hidden'));
      }
    });
  }

  function initSocket() {
    if (typeof io === 'undefined') return null;
    if (window.dynadash_current_user_id == null) return null;

    const socket = io();
    socket.on('connect', () => {
      socket.emit('join', { user_id: window.dynadash_current_user_id });
    });
    socket.on('progress_update', (d) => {
      const bar = $('#progress-bar');
      const label = $('#progress-label');
      if (bar) bar.style.width = (d.percent || 0) + '%';
      if (label) label.textContent = d.message || '';
      if (typeof window.dynadashOnProgress === 'function') window.dynadashOnProgress(d);
    });
    socket.on('processing_complete', (d) => {
      const bar = $('#progress-bar');
      const label = $('#progress-label');
      if (bar) bar.style.width = '100%';
      if (label) label.textContent = 'Complete';
      if (d && d.redirect_url) {
        setTimeout(() => { window.location.href = d.redirect_url; }, 800);
      }
    });
    socket.on('processing_error', (d) => {
      const label = $('#progress-label');
      if (label) label.textContent = 'Error: ' + (d.message || 'Unknown');
      const errBox = $('#error-message-modal');
      if (errBox) {
        errBox.textContent = 'Error: ' + (d.message || 'Unknown');
        errBox.classList.remove('hidden');
      }
    });
    window.dynadashSocket = socket;
    return socket;
  }

  document.addEventListener('DOMContentLoaded', () => {
    initUserMenu();
    initFlashes();
    initModals();
    initSocket();
  });
})();
