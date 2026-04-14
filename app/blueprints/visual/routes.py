import anthropic
from flask import (current_app, flash, jsonify, redirect, render_template, request, url_for)
from flask_login import current_user, login_required
from markupsafe import Markup
from sqlalchemy.orm import joinedload

from ... import cache, socketio
from ...models import Dataset, Share, User, Visualisation, db
from ...services import claude_service
from ...utils import (dataset_access_required, dataset_records_json,
                      user_cache_key, visualisation_access_required)
from . import visual
from .forms import GenerateVisualisationForm, ShareVisualisationForm


# Progress milestones sent while Claude works.
_PROGRESS_TICKS = [
    (15, 'Profiling columns...'),
    (25, 'Sampling data...'),
    (35, 'Asking Claude...'),
    (45, 'Designing layout...'),
    (55, 'Generating charts...'),
    (65, 'Wiring interactivity...'),
    (75, 'Almost there...'),
    (85, 'Finalizing dashboard...'),
]


def _run_generation(app, room, dataset_id, user_id, title, description):
    """Background task: run Claude with heartbeat progress, then persist + redirect."""
    done = {'flag': False}

    def tick():
        for pct, msg in _PROGRESS_TICKS:
            socketio.sleep(6)
            if done['flag']:
                return
            socketio.emit('progress_update', {'percent': pct, 'message': msg}, room=room)

    socketio.start_background_task(tick)

    with app.app_context():
        try:
            html = claude_service.generate_dashboard(dataset_id, title, description)
            socketio.emit('progress_update', {'percent': 90, 'message': 'Saving dashboard...'}, room=room)

            vis = Visualisation(dataset_id=dataset_id, title=title, description=description, spec=html)
            db.session.add(vis)
            db.session.commit()

            done['flag'] = True
            socketio.emit('progress_update', {'percent': 100, 'message': 'Complete!'}, room=room)
            socketio.emit('processing_complete',
                          {'redirect_url': f'/visual/view/{vis.id}'}, room=room)
        except anthropic.APIError as exc:
            done['flag'] = True
            current_app.logger.error('Claude API error: %s', exc, exc_info=True)
            socketio.emit('processing_error', {'message': f'Claude API error: {exc}'}, room=room)
        except Exception as exc:
            done['flag'] = True
            current_app.logger.error('Generation failed: %s', exc, exc_info=True)
            socketio.emit('processing_error', {'message': str(exc)}, room=room)


@visual.route('/welcome')
def welcome():
    if current_user.is_authenticated:
        return redirect(url_for('visual.index'))
    return render_template('visual/welcome.html', title='Welcome')


@visual.route('/index')
@login_required
def index():
    page = request.args.get('page', 1, type=int)
    per_page = current_app.config.get('ITEMS_PER_PAGE', 6)

    user_visualisations = (Visualisation.query.join(Dataset)
                           .options(joinedload(Visualisation.dataset))
                           .filter(Dataset.user_id == current_user.id)
                           .order_by(Visualisation.created_at.desc())
                           .paginate(page=page, per_page=per_page, error_out=False))

    shared_rows = (db.session.query(Visualisation, User.name.label('owner_name'))
                   .join(Dataset, Visualisation.dataset_id == Dataset.id)
                   .join(User, Dataset.user_id == User.id)
                   .join(Share, Share.object_id == Visualisation.id)
                   .filter(Share.target_id == current_user.id,
                           Share.object_type == 'visualisation')
                   .order_by(Visualisation.created_at.desc()).all())

    shared_visualisations = [{
        'id': v.id, 'title': v.title, 'description': v.description,
        'created_at': v.created_at,
        'dataset_filename': v.dataset.original_filename,
        'owner_name': owner,
    } for v, owner in shared_rows]

    return render_template('visual/index.html', title='My Dashboards',
                           user_visualisations=user_visualisations,
                           shared_visualisations=shared_visualisations)


@visual.route('/generate/<int:dataset_id>', methods=['GET', 'POST'])
@login_required
@dataset_access_required(owner_only=True)
def generate(dataset_id, dataset):
    form = GenerateVisualisationForm()
    if form.validate_on_submit():
        room = f"user_{current_user.id}"
        socketio.emit('progress_update',
                      {'percent': 5, 'message': 'Starting generation...'}, room=room)
        socketio.start_background_task(
            _run_generation,
            current_app._get_current_object(),
            room, dataset.id, current_user.id,
            form.title.data, form.description.data,
        )
        return render_template('visual/generate.html', title='Generate Dashboard',
                               dataset=dataset, form=form, in_progress=True)

    return render_template('visual/generate.html', title='Generate Dashboard',
                           dataset=dataset, form=form, in_progress=False)


@visual.route('/view/<int:id>')
@login_required
@visualisation_access_required()
def view(id, visualisation):
    dataset = visualisation.dataset
    data_json = dataset_records_json(dataset) if visualisation.spec else "[]"
    spec = visualisation.spec or (
        '<html><body><div style="padding:2rem;text-align:center">'
        'No dashboard content available.</div></body></html>'
    )
    return render_template('visual/view.html', title=visualisation.title,
                           visualisation=visualisation,
                           dashboard_template_html=Markup(spec),
                           actual_dataset_json=data_json,
                           dataset=dataset)


@visual.route('/share/<int:id>', methods=['GET', 'POST'])
@login_required
@visualisation_access_required(owner_only=True)
def share(id, visualisation):
    form = ShareVisualisationForm()
    already = {s.target_id for s in Share.query.filter_by(
        owner_id=current_user.id, object_type='visualisation', object_id=id).all()}
    options = (User.query.filter(User.id != current_user.id,
                                 ~User.id.in_(already) if already else True)
               .order_by(User.name).all())
    form.user_id.choices = [(u.id, f"{u.name} ({u.email})") for u in options]

    if form.validate_on_submit():
        s = Share(owner_id=current_user.id, target_id=form.user_id.data,
                  object_type='visualisation', object_id=id)
        db.session.add(s)
        try:
            db.session.commit()
            flash('Dashboard shared.', 'success')
        except Exception:
            db.session.rollback()
            flash('Already shared with that user.', 'warning')
        return redirect(url_for('visual.share', id=id))

    shared_with = (User.query.join(Share, Share.target_id == User.id)
                   .filter(Share.owner_id == current_user.id,
                           Share.object_type == 'visualisation', Share.object_id == id).all())
    return render_template('visual/share.html', title=f'Share: {visualisation.title}',
                           visualisation=visualisation, dataset=visualisation.dataset,
                           form=form, shared_with=shared_with)


@visual.route('/unshare/<int:id>/<int:user_id>', methods=['POST'])
@login_required
@visualisation_access_required(owner_only=True)
def unshare(id, user_id, visualisation):
    Share.query.filter_by(owner_id=current_user.id, target_id=user_id,
                          object_type='visualisation', object_id=id).delete()
    db.session.commit()
    flash('Access removed.', 'success')
    return redirect(url_for('visual.share', id=id))


@visual.route('/delete/<int:id>', methods=['POST'])
@login_required
@visualisation_access_required(owner_only=True)
def delete(id, visualisation):
    Share.query.filter_by(object_type='visualisation', object_id=id).delete()
    db.session.delete(visualisation)
    db.session.commit()
    flash('Dashboard deleted.', 'success')
    return redirect(url_for('visual.index'))


# ---------- API ----------

@visual.route('/api/v1/visualisations')
@login_required
@cache.cached(timeout=60, key_prefix=user_cache_key('api:vis'))
def api_get_visualisations():
    rows = (Visualisation.query.join(Dataset)
            .options(joinedload(Visualisation.dataset))
            .filter(Dataset.user_id == current_user.id)
            .order_by(Visualisation.created_at.desc()).all())
    return jsonify(visualisations=[{
        'id': v.id, 'title': v.title, 'description': v.description,
        'dataset_name': v.dataset.original_filename,
        'created_at': v.created_at.isoformat(),
    } for v in rows])


@visual.route('/api/v1/shared-visualisations')
@login_required
@cache.cached(timeout=60, key_prefix=user_cache_key('api:shared-vis'))
def api_get_shared_visualisations():
    rows = (db.session.query(Visualisation, User.name.label('owner_name'))
            .join(Dataset, Visualisation.dataset_id == Dataset.id)
            .join(User, Dataset.user_id == User.id)
            .join(Share, Share.object_id == Visualisation.id)
            .filter(Share.target_id == current_user.id,
                    Share.object_type == 'visualisation')
            .order_by(Visualisation.created_at.desc()).all())
    return jsonify(visualisations=[{
        'id': v.id, 'title': v.title, 'description': v.description,
        'dataset_name': v.dataset.original_filename,
        'created_at': v.created_at.isoformat(),
        'owner_name': owner,
    } for v, owner in rows])


@visual.route('/api/v1/visualisations/<int:id>')
@login_required
@visualisation_access_required(api=True)
def api_get_visualisation(id, visualisation):
    return jsonify(
        id=visualisation.id,
        title=visualisation.title,
        description=visualisation.description,
        dashboard_template_spec=visualisation.spec,
        actual_dataset=dataset_records_json(visualisation.dataset),
        dataset_id=visualisation.dataset_id,
        dataset_filename=visualisation.dataset.original_filename,
        created_at=visualisation.created_at.isoformat(),
    )
