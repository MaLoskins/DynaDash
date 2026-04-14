// Profile: confirm account deletion via modal.
(function () {
  'use strict';

  document.addEventListener('DOMContentLoaded', () => {
    const modal = document.getElementById('delete-account-modal');
    const openBtn = document.getElementById('open-delete-account');
    const cancel = document.getElementById('cancel-delete-account');
    const confirm = document.getElementById('confirm-delete-account');
    const form = document.getElementById('delete-account-form');

    if (openBtn) openBtn.addEventListener('click', () => modal.classList.remove('hidden'));
    if (cancel) cancel.addEventListener('click', () => modal.classList.add('hidden'));
    if (confirm && form) {
      confirm.addEventListener('click', () => {
        confirm.disabled = true;
        confirm.textContent = 'Deleting...';
        form.submit();
      });
    }
  });
})();
