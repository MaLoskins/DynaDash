"""Shared utilities: access decorators, dataset loading, dashboard HTML sanitizer."""
import json
import os
from functools import wraps

import pandas as pd
from flask import current_app, flash, redirect, url_for
from flask_login import current_user

from .models import Dataset, Share, Visualisation


# ---------- Access control ----------

def _user_can_access_dataset(dataset):
    if dataset.user_id == current_user.id or dataset.is_public:
        return True
    return Share.query.filter_by(
        object_type='dataset', object_id=dataset.id, target_id=current_user.id
    ).first() is not None


def _user_can_access_visualisation(visualisation):
    dataset = visualisation.dataset
    if dataset.user_id == current_user.id or dataset.is_public:
        return True
    return Share.query.filter_by(
        object_type='visualisation', object_id=visualisation.id, target_id=current_user.id
    ).first() is not None


def dataset_access_required(owner_only=False, api=False):
    """Ensure current_user has access to Dataset(id). Injects `dataset` into kwargs."""
    def decorator(fn):
        @wraps(fn)
        def wrapper(*args, **kwargs):
            ds_id = kwargs.get('id') or kwargs.get('dataset_id')
            dataset = Dataset.query.get_or_404(ds_id)
            ok = (dataset.user_id == current_user.id) if owner_only else _user_can_access_dataset(dataset)
            if not ok:
                if api:
                    from flask import jsonify
                    return jsonify(error='Permission denied'), 403
                flash('You do not have permission to perform this action.', 'danger')
                return redirect(url_for('data.index'))
            kwargs['dataset'] = dataset
            return fn(*args, **kwargs)
        return wrapper
    return decorator


def visualisation_access_required(owner_only=False, api=False):
    def decorator(fn):
        @wraps(fn)
        def wrapper(*args, **kwargs):
            vis_id = kwargs.get('id')
            visualisation = Visualisation.query.get_or_404(vis_id)
            if owner_only:
                ok = visualisation.dataset.user_id == current_user.id
            else:
                ok = _user_can_access_visualisation(visualisation)
            if not ok:
                if api:
                    from flask import jsonify
                    return jsonify(error='Permission denied'), 403
                flash('You do not have permission to perform this action.', 'danger')
                return redirect(url_for('visual.index'))
            kwargs['visualisation'] = visualisation
            return fn(*args, **kwargs)
        return wrapper
    return decorator


def user_cache_key(prefix):
    """Factory for per-user cache keys — prevents cross-user cache leakage."""
    def _key():
        uid = getattr(current_user, 'id', 'anon')
        from flask import request
        return f"{prefix}:u{uid}:{request.full_path}"
    return _key


# ---------- Dataset loading ----------

def load_dataframe(dataset):
    """Load a dataset into a pandas DataFrame with safe defaults."""
    path = dataset.file_path
    if not path or not os.path.exists(path):
        raise FileNotFoundError(f"Dataset file missing: {path}")
    ftype = (dataset.file_type or '').lower()
    if ftype == 'csv':
        return pd.read_csv(path, encoding_errors='replace', low_memory=False)
    if ftype == 'json':
        return pd.read_json(path)
    raise ValueError(f"Unsupported file type: {ftype}")


def dataset_records_json(dataset):
    """Return dataset rows as a JSON string suitable for window.dynadashData."""
    try:
        df = load_dataframe(dataset)
        return json.dumps(df.to_dict(orient='records'), default=str)
    except Exception as exc:  # pragma: no cover - best-effort
        current_app.logger.warning("Could not serialize dataset %s: %s", dataset.id, exc)
        return "[]"


# ---------- Dashboard HTML sanitizer (single source of truth) ----------

_RESPONSIVE_CSS = """<style>
  html,body{margin:0;padding:0;width:100%;height:100%;box-sizing:border-box;overflow-x:hidden}
  *,*:before,*:after{box-sizing:inherit}
  canvas,svg,img,table{max-width:100%}
</style>"""

_CSP = (
    '<meta http-equiv="Content-Security-Policy" '
    'content="default-src \'self\'; '
    "script-src 'self' 'unsafe-inline' https://cdn.jsdelivr.net https://d3js.org https://cdnjs.cloudflare.com; "
    "style-src 'self' 'unsafe-inline' https://cdn.jsdelivr.net https://cdnjs.cloudflare.com https://fonts.googleapis.com; "
    "font-src 'self' https://fonts.gstatic.com https://cdnjs.cloudflare.com data:; "
    "img-src 'self' data: blob:; connect-src 'self';\">"
)

_BOOT_SCRIPT = """<script>
  window.addEventListener('error', function(e){ console.error('Dashboard error:', e.message, e.filename, e.lineno); });
  document.addEventListener('DOMContentLoaded', function(){
    if (!window.dynadashData) { console.warn('window.dynadashData not set'); }
  });
</script>"""


def sanitize_dashboard_html(html):
    """Normalize a Claude-generated HTML doc: ensure doctype/head/body, inject CSP, viewport,
    responsive CSS, and a minimal error hook. Idempotent."""
    if not html or not html.strip():
        return ("<!DOCTYPE html><html><head><meta charset='UTF-8'><title>Dashboard</title></head>"
                "<body><p style='padding:2rem;text-align:center;font-family:sans-serif'>"
                "No dashboard content available.</p></body></html>")

    # Strip markdown fences if Claude wrapped the HTML
    s = html.strip()
    if s.startswith('```'):
        s = s.split('\n', 1)[1] if '\n' in s else s[3:]
        if s.rstrip().endswith('```'):
            s = s.rstrip()[:-3]
    s = s.strip()

    lower = s.lower()
    if not lower.startswith('<!doctype'):
        s = '<!DOCTYPE html>\n' + s
    if '<html' not in s.lower():
        s = s.replace('<!DOCTYPE html>', "<!DOCTYPE html>\n<html lang='en'>", 1)
        if '</html>' not in s.lower():
            s += '\n</html>'
    if '<head' not in s.lower():
        s = s.replace('<html', '<html', 1)  # no-op to anchor
        s = s.replace("<html lang='en'>", "<html lang='en'>\n<head><meta charset='UTF-8'><title>Dashboard</title></head>", 1)
    if '<body' not in s.lower():
        s = s.replace('</head>', '</head>\n<body>', 1)
        if '</body>' not in s.lower():
            s = s.replace('</html>', '</body>\n</html>', 1)

    head_end = s.lower().find('</head>')
    head_inject = []
    if '<meta charset' not in s[:head_end].lower():
        head_inject.append('<meta charset="UTF-8">')
    if '<meta name="viewport"' not in s[:head_end].lower():
        head_inject.append('<meta name="viewport" content="width=device-width, initial-scale=1.0">')
    if 'Content-Security-Policy' not in s[:head_end]:
        head_inject.append(_CSP)
    head_inject.append(_RESPONSIVE_CSS)

    if head_end != -1:
        s = s[:head_end] + '\n' + '\n'.join(head_inject) + '\n' + s[head_end:]

    body_end = s.lower().rfind('</body>')
    if body_end != -1 and "window.addEventListener('error'" not in s:
        s = s[:body_end] + _BOOT_SCRIPT + s[body_end:]

    return s
