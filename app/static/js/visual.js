// Dashboard view page: fullscreen + confirms. Unshare uses the generic modal in common.js.
(function () {
  'use strict';

  document.addEventListener('DOMContentLoaded', () => {
    const fsBtn = document.getElementById('fullscreen-btn');
    const fsContainer = document.getElementById('fullscreen-container');
    const fsClose = document.getElementById('exit-fullscreen-btn');

    if (fsBtn && fsContainer) {
      fsBtn.addEventListener('click', () => {
        fsContainer.classList.add('active');
        document.body.style.overflow = 'hidden';
      });
    }
    if (fsClose && fsContainer) {
      const close = () => {
        fsContainer.classList.remove('active');
        document.body.style.overflow = '';
      };
      fsClose.addEventListener('click', close);
      document.addEventListener('keydown', (e) => {
        if (e.key === 'Escape' && fsContainer.classList.contains('active')) close();
      });
    }

    // Generic confirm for delete forms.
    document.querySelectorAll('form[data-confirm]').forEach((form) => {
      form.addEventListener('submit', (e) => {
        if (!confirm(form.dataset.confirm)) e.preventDefault();
      });
    });
  });
})();
