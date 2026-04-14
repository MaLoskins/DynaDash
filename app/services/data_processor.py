"""Dataset ingestion: validate, persist, lightly clean, record."""
import json
import os
import uuid

import pandas as pd
from flask import current_app
from werkzeug.utils import secure_filename

from ..models import Dataset, db

SUPPORTED = ('csv', 'json')
PREVIEW_ROWS = 10


def _progress(room, pct, msg):
    if not room:
        return
    from .. import socketio
    socketio.emit('progress_update', {'percent': pct, 'message': msg}, room=room)


def _emit(event, payload, room):
    if not room:
        return
    from .. import socketio
    socketio.emit(event, payload, room=room)


def _ensure_within_upload_dir(path):
    upload_dir = os.path.realpath(current_app.config['UPLOAD_FOLDER'])
    if not os.path.realpath(path).startswith(upload_dir + os.sep):
        raise ValueError("Invalid file path")


def _read_any(path, ext):
    if ext == 'csv':
        return pd.read_csv(path, encoding_errors='replace', low_memory=False)
    # json
    with open(path, 'r', encoding='utf-8', errors='replace') as f:
        data = json.load(f)
    if isinstance(data, list):
        return pd.DataFrame(data)
    if isinstance(data, dict):
        # Pick the first list-of-dicts value, else treat dict as single row.
        for v in data.values():
            if isinstance(v, list) and v and isinstance(v[0], dict):
                return pd.DataFrame(v)
        return pd.DataFrame([data])
    raise ValueError("JSON must be an object or list of objects")


def _clean(df):
    """Minimal, conservative cleaning: fill NaN with sensible defaults. No schema changes."""
    for col in df.columns:
        s = df[col]
        if s.isna().all():
            continue
        if pd.api.types.is_numeric_dtype(s):
            df[col] = s.fillna(s.median())
        else:
            mode = s.mode()
            df[col] = s.fillna(mode.iloc[0] if not mode.empty else '')
    return df


class DataProcessor:
    """Service for processing and cleaning uploaded datasets."""

    def process(self, file, user_id, is_public=False, socket_id=None):
        filename = secure_filename(file.filename or '')
        if '.' not in filename:
            raise ValueError("File has no extension")
        ext = filename.rsplit('.', 1)[1].lower()
        if ext not in SUPPORTED:
            raise ValueError(f"Unsupported file type: {ext}. Supported: {', '.join(SUPPORTED)}")

        room = f"user_{socket_id}" if socket_id else None
        unique = f"{uuid.uuid4().hex}.{ext}"
        path = os.path.join(current_app.config['UPLOAD_FOLDER'], unique)
        _ensure_within_upload_dir(path)

        try:
            _progress(room, 10, 'Saving file...')
            file.save(path)

            if os.path.getsize(path) == 0:
                raise ValueError("Uploaded file is empty")

            _progress(room, 30, 'Parsing...')
            df = _read_any(path, ext)
            if df.empty:
                raise ValueError("Dataset contains no rows")

            _progress(room, 60, 'Cleaning...')
            df = _clean(df)

            _progress(room, 80, 'Persisting...')
            if ext == 'csv':
                df.to_csv(path, index=False)
            else:
                df.to_json(path, orient='records')

            dataset = Dataset(
                user_id=user_id,
                filename=unique,
                original_filename=filename,
                file_path=path,
                file_type=ext,
                n_rows=len(df),
                n_columns=len(df.columns),
                is_public=is_public,
            )
            db.session.add(dataset)
            db.session.commit()

            _progress(room, 100, 'Complete')
            _emit('processing_complete', {}, room)
            return dataset

        except Exception as exc:
            if os.path.exists(path):
                try:
                    os.remove(path)
                except OSError:
                    pass
            _emit('processing_error', {'message': str(exc)}, room)
            raise

    def get_preview(self, dataset_id, max_rows=PREVIEW_ROWS):
        dataset = Dataset.query.get_or_404(dataset_id)
        if not os.path.exists(dataset.file_path):
            raise FileNotFoundError("Dataset file missing")
        if dataset.file_type == 'csv':
            df = pd.read_csv(dataset.file_path, nrows=max_rows, encoding_errors='replace')
        else:
            df = pd.read_json(dataset.file_path).head(max_rows)
        return df.to_html(classes='preview-table', index=False, border=0)

    def delete_dataset(self, dataset_id):
        dataset = Dataset.query.get_or_404(dataset_id)
        # Remove file (best effort)
        if dataset.file_path and os.path.exists(dataset.file_path):
            try:
                os.remove(dataset.file_path)
            except OSError as exc:
                current_app.logger.warning("Failed to remove %s: %s", dataset.file_path, exc)

        # Clean any share rows that reference this dataset or its visualisations.
        from ..models import Share
        vis_ids = [v.id for v in dataset.visualisations]
        if vis_ids:
            Share.query.filter(Share.object_type == 'visualisation',
                               Share.object_id.in_(vis_ids)).delete(synchronize_session=False)
        Share.query.filter_by(object_type='dataset', object_id=dataset.id).delete(synchronize_session=False)

        db.session.delete(dataset)  # cascades to visualisations
        db.session.commit()
