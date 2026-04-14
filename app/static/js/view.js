// Dataset view: delete confirmation + download.
(function () {
  'use strict';

  document.addEventListener('DOMContentLoaded', () => {
    const modal = document.getElementById('delete-modal');
    const open = document.getElementById('delete-btn');
    const cancel = document.getElementById('cancel-delete');

    if (open && modal) open.addEventListener('click', () => modal.classList.remove('hidden'));
    if (cancel && modal) cancel.addEventListener('click', () => modal.classList.add('hidden'));
    if (modal) {
      modal.addEventListener('click', (e) => {
        if (e.target === modal) modal.classList.add('hidden');
      });
    }

    const dl = document.getElementById('download-btn');
    if (dl && dl.dataset.downloadUrl) {
      dl.addEventListener('click', () => {
        window.location.href = dl.dataset.downloadUrl;
      });
    }
  });
})();
