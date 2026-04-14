from flask import flash, jsonify, redirect, render_template, request, url_for
from flask_login import current_user, login_required, login_user, logout_user

from ...models import Dataset, Share, User, Visualisation, db
from . import auth
from .forms import ChangePasswordForm, LoginForm, RegistrationForm


@auth.route('/login', methods=['GET', 'POST'])
def login():
    if current_user.is_authenticated:
        return redirect(url_for('visual.index'))
    form = LoginForm()
    if form.validate_on_submit():
        user = User.query.filter_by(email=form.email.data).first()
        if user and user.verify_password(form.password.data):
            login_user(user, remember=form.remember_me.data)
            nxt = request.args.get('next')
            return redirect(nxt if nxt and nxt.startswith('/') else url_for('visual.index'))
        flash('Invalid email or password.', 'danger')
    return render_template('auth/login.html', title='Login', form=form)


@auth.route('/logout')
@login_required
def logout():
    logout_user()
    flash('You have been logged out.', 'success')
    return redirect(url_for('auth.login'))


@auth.route('/register', methods=['GET', 'POST'])
def register():
    if current_user.is_authenticated:
        return redirect(url_for('visual.index'))
    form = RegistrationForm()
    if form.validate_on_submit():
        user = User(name=form.name.data, email=form.email.data, password=form.password.data)
        db.session.add(user)
        db.session.commit()
        flash('Account created. Please log in.', 'success')
        return redirect(url_for('auth.login'))
    return render_template('auth/register.html', title='Register', form=form)


@auth.route('/profile')
@login_required
def profile():
    dataset_count = Dataset.query.filter_by(user_id=current_user.id).count()
    visual_count = (Visualisation.query.join(Dataset)
                    .filter(Dataset.user_id == current_user.id).count())
    return render_template('auth/profile.html', title='My Profile',
                           dataset_count=dataset_count, visual_count=visual_count)


@auth.route('/change-password', methods=['GET', 'POST'])
@login_required
def change_password():
    form = ChangePasswordForm()
    if form.validate_on_submit():
        if current_user.verify_password(form.current_password.data):
            current_user.password = form.new_password.data
            db.session.commit()
            flash('Password updated.', 'success')
            return redirect(url_for('auth.profile'))
        flash('Current password is incorrect.', 'danger')
    return render_template('auth/change_password.html', title='Change Password', form=form)


@auth.route('/delete-account', methods=['POST'])
@login_required
def delete_account():
    uid = current_user.id
    # Remove files for owned datasets
    import os
    for ds in Dataset.query.filter_by(user_id=uid).all():
        if ds.file_path and os.path.exists(ds.file_path):
            try:
                os.remove(ds.file_path)
            except OSError:
                pass
    # Shares where user is owner or target
    Share.query.filter((Share.owner_id == uid) | (Share.target_id == uid)).delete(synchronize_session=False)
    # User deletion cascades to datasets -> visualisations via FK.
    user = User.query.get(uid)
    db.session.delete(user)
    db.session.commit()
    logout_user()
    flash('Your account has been deleted.', 'info')
    return redirect(url_for('visual.welcome'))


# ---------- API ----------

@auth.route('/api/v1/login', methods=['POST'])
def api_login():
    data = request.get_json(silent=True) or {}
    email, password = data.get('email'), data.get('password')
    if not email or not password:
        return jsonify(error='Email and password are required'), 400
    user = User.query.filter_by(email=email).first()
    if not user or not user.verify_password(password):
        return jsonify(error='Invalid credentials'), 401
    login_user(user)
    return jsonify(success=True, user_id=user.id, name=user.name)


@auth.route('/api/v1/logout', methods=['POST'])
@login_required
def api_logout():
    logout_user()
    return jsonify(success=True)


@auth.route('/api/v1/register', methods=['POST'])
def api_register():
    data = request.get_json(silent=True) or {}
    name, email, password = data.get('name'), data.get('email'), data.get('password')
    if not (name and email and password):
        return jsonify(error='name, email, password required'), 400
    if User.query.filter_by(email=email).first():
        return jsonify(error='Email already registered'), 400
    user = User(name=name, email=email, password=password)
    db.session.add(user)
    db.session.commit()
    return jsonify(success=True, user_id=user.id)


@auth.route('/api/v1/user')
@login_required
def api_get_user():
    return jsonify(id=current_user.id, name=current_user.name, email=current_user.email)


@auth.route('/api/v1/users')
@login_required
def api_get_users():
    users = User.query.filter(User.id != current_user.id).order_by(User.name).all()
    return jsonify(users=[{'id': u.id, 'name': u.name, 'email': u.email} for u in users])
