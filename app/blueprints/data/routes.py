import os

from flask import (flash, jsonify, redirect, render_template, request, send_file, url_for)
from flask_login import current_user, login_required
from sqlalchemy.orm import joinedload

from ... import cache
from ...models import Dataset, Share, User, db
from ...services.data_processor import DataProcessor
from ...utils import dataset_access_required, user_cache_key
from . import data
from .forms import ShareDatasetForm, UploadDatasetForm

processor = DataProcessor()


@data.route('/')
@login_required
def index():
    own = (Dataset.query.filter_by(user_id=current_user.id)
           .order_by(Dataset.uploaded_at.desc()).all())

    shared = (db.session.query(Dataset)
              .join(Share, Share.object_id == Dataset.id)
              .options(joinedload(Dataset.owner))
              .filter(Share.target_id == current_user.id, Share.object_type == 'dataset')
              .order_by(Dataset.uploaded_at.desc()).all())

    shared_ids = {d.id for d in shared}
    public = (Dataset.query
              .options(joinedload(Dataset.owner))
              .filter(Dataset.is_public.is_(True), Dataset.user_id != current_user.id)
              .filter(~Dataset.id.in_(shared_ids) if shared_ids else True)
              .order_by(Dataset.uploaded_at.desc()).all())

    return render_template('data/index.html', title='My Datasets',
                           user_datasets=own, shared_datasets=shared, public_datasets=public)


@data.route('/upload', methods=['GET', 'POST'])
@login_required
def upload():
    form = UploadDatasetForm()
    if form.validate_on_submit():
        try:
            ds = processor.process(form.file.data, current_user.id,
                                   form.is_public.data, current_user.id)
            flash('Dataset uploaded successfully.', 'success')
            return redirect(url_for('data.view', id=ds.id))
        except Exception as exc:
            flash(f'Upload failed: {exc}', 'danger')
    return render_template('data/upload.html', title='Upload Dataset', form=form)


@data.route('/view/<int:id>')
@login_required
@dataset_access_required()
def view(id, dataset):
    try:
        preview = processor.get_preview(dataset.id)
    except Exception as exc:
        preview = f'<div class="alert alert-danger">Could not load preview: {exc}</div>'
    visualisations = dataset.visualisations.order_by(db.desc('created_at')).all()
    return render_template('data/view.html', title=dataset.original_filename,
                           dataset=dataset, preview=preview, visualisations=visualisations)


@data.route('/share/<int:id>', methods=['GET', 'POST'])
@login_required
@dataset_access_required(owner_only=True)
def share(id, dataset):
    form = ShareDatasetForm()
    already = {s.target_id for s in Share.query.filter_by(
        owner_id=current_user.id, object_type='dataset', object_id=dataset.id).all()}
    options = (User.query.filter(User.id != current_user.id, ~User.id.in_(already) if already else True)
               .order_by(User.name).all())
    form.user_id.choices = [(u.id, f"{u.name} ({u.email})") for u in options]

    if form.validate_on_submit():
        s = Share(owner_id=current_user.id, target_id=form.user_id.data,
                  object_type='dataset', object_id=dataset.id)
        db.session.add(s)
        try:
            db.session.commit()
            flash('Dataset shared.', 'success')
        except Exception:
            db.session.rollback()
            flash('Already shared with that user.', 'warning')
        return redirect(url_for('data.share', id=id))

    shared_with = (User.query.join(Share, Share.target_id == User.id)
                   .filter(Share.owner_id == current_user.id,
                           Share.object_type == 'dataset', Share.object_id == dataset.id).all())
    return render_template('data/share.html', title=f'Share: {dataset.original_filename}',
                           dataset=dataset, form=form, shared_with=shared_with)


@data.route('/unshare/<int:id>/<int:user_id>', methods=['POST'])
@login_required
@dataset_access_required(owner_only=True)
def unshare(id, user_id, dataset):
    Share.query.filter_by(owner_id=current_user.id, target_id=user_id,
                          object_type='dataset', object_id=dataset.id).delete()
    db.session.commit()
    flash('Access removed.', 'success')
    return redirect(url_for('data.share', id=id))


@data.route('/toggle-public/<int:id>', methods=['POST'])
@login_required
@dataset_access_required(owner_only=True)
def toggle_public(id, dataset):
    dataset.is_public = not dataset.is_public
    db.session.commit()
    flash(f"Dataset is now {'public' if dataset.is_public else 'private'}.", 'success')
    return redirect(url_for('data.share', id=id))


@data.route('/delete/<int:id>', methods=['POST'])
@login_required
@dataset_access_required(owner_only=True)
def delete(id, dataset):
    try:
        processor.delete_dataset(dataset.id)
        flash('Dataset deleted.', 'success')
    except Exception as exc:
        flash(f'Delete failed: {exc}', 'danger')
    return redirect(url_for('data.index'))


@data.route('/download/<int:id>')
@login_required
@dataset_access_required()
def download(id, dataset):
    if not os.path.exists(dataset.file_path):
        flash('Dataset file not found.', 'danger')
        return redirect(url_for('data.view', id=dataset.id))
    mime = 'text/csv' if dataset.file_type == 'csv' else 'application/json'
    return send_file(dataset.file_path, as_attachment=True,
                     download_name=dataset.original_filename, mimetype=mime)


# ---------- API ----------

def _dataset_dict(ds, with_owner=False):
    d = {
        'id': ds.id,
        'filename': ds.original_filename,
        'file_type': ds.file_type,
        'n_rows': ds.n_rows,
        'n_columns': ds.n_columns,
        'is_public': ds.is_public,
        'uploaded_at': ds.uploaded_at.isoformat(),
    }
    if with_owner:
        d['owner'] = ds.owner.name if ds.owner else None
    return d


@data.route('/api/v1/datasets')
@login_required
@cache.cached(timeout=60, key_prefix=user_cache_key('api:datasets'))
def api_get_datasets():
    rows = (Dataset.query.filter_by(user_id=current_user.id)
            .order_by(Dataset.uploaded_at.desc()).all())
    return jsonify(datasets=[_dataset_dict(d) for d in rows])


@data.route('/api/v1/shared-datasets')
@login_required
@cache.cached(timeout=60, key_prefix=user_cache_key('api:shared-datasets'))
def api_get_shared_datasets():
    rows = (db.session.query(Dataset)
            .join(Share, Share.object_id == Dataset.id)
            .options(joinedload(Dataset.owner))
            .filter(Share.target_id == current_user.id, Share.object_type == 'dataset')
            .order_by(Dataset.uploaded_at.desc()).all())
    return jsonify(datasets=[_dataset_dict(d, with_owner=True) for d in rows])


@data.route('/api/v1/upload', methods=['POST'])
@login_required
def api_upload():
    f = request.files.get('file')
    if not f or not f.filename:
        return jsonify(error='No file provided'), 400
    is_public = request.form.get('is_public', 'false').lower() == 'true'
    try:
        ds = processor.process(f, current_user.id, is_public, current_user.id)
        return jsonify(success=True, dataset_id=ds.id)
    except Exception as exc:
        return jsonify(error=str(exc)), 400


@data.route('/api/v1/datasets/<int:id>')
@login_required
@dataset_access_required(api=True)
def api_get_dataset(id, dataset):
    try:
        preview_html = processor.get_preview(dataset.id)
    except Exception as exc:
        preview_html = f'<div class="alert alert-danger">{exc}</div>'
    return jsonify(**_dataset_dict(dataset, with_owner=True), preview_html=preview_html)
