import logging
import os
from logging.handlers import RotatingFileHandler

from flask import Flask, current_app as _current_app, redirect, request, url_for
from flask_caching import Cache
from flask_limiter import Limiter
from flask_limiter.util import get_remote_address
from flask_login import LoginManager, current_user
from flask_migrate import Migrate
from flask_socketio import SocketIO
from flask_wtf.csrf import CSRFProtect, generate_csrf

from config import config
from .models import User, db
from .services import claude_service


login_manager = LoginManager()
login_manager.login_view = 'auth.login'
login_manager.login_message = 'Please log in to access this page.'

socketio = SocketIO()
csrf = CSRFProtect()
migrate = Migrate()
limiter = Limiter(key_func=get_remote_address, default_limits=['200 per day', '50 per hour'])
cache = Cache()


@login_manager.user_loader
def _load_user(user_id):
    return User.query.get(int(user_id))


def create_app(config_name='default'):
    app = Flask(__name__)
    app.config.from_object(config[config_name])

    db.init_app(app)
    login_manager.init_app(app)
    socketio.init_app(app, async_mode=app.config.get('SOCKETIO_ASYNC_MODE', 'threading'),
                      cors_allowed_origins=app.config.get('CORS_ALLOWED_ORIGINS', '*'))
    csrf.init_app(app)
    migrate.init_app(app, db)
    limiter.init_app(app)
    cache.init_app(app)
    claude_service.init_app(app)

    _configure_logging(app, config_name)
    _configure_uploads(app)
    _register_blueprints(app)

    from .errors import register_error_handlers
    register_error_handlers(app)
    from .cli import register_commands
    register_commands(app)
    from . import socket_events  # noqa: F401

    @app.before_request
    def _log_request():
        if not request.path.startswith('/static/'):
            app.logger.info('%s %s user=%s', request.method, request.path,
                            getattr(current_user, 'id', 'anon'))

    @app.route('/')
    def _index():
        return redirect(url_for('visual.index' if current_user.is_authenticated else 'visual.welcome'))

    @app.context_processor
    def _inject():
        return dict(csrf_token=generate_csrf, current_app=_current_app)

    return app


def _configure_logging(app, config_name):
    app.logger.handlers.clear()
    app.logger.propagate = False
    if app.debug or app.testing:
        app.logger.addHandler(logging.StreamHandler())
        app.logger.setLevel(logging.DEBUG)
        return
    logs_dir = os.path.join(os.path.dirname(app.root_path), 'logs')
    os.makedirs(logs_dir, exist_ok=True)
    handler = RotatingFileHandler(os.path.join(logs_dir, 'dynadash.log'),
                                  maxBytes=10 * 1024 * 1024, backupCount=5)
    handler.setFormatter(logging.Formatter(
        '%(asctime)s %(levelname)s: %(message)s [in %(pathname)s:%(lineno)d]'))
    handler.setLevel(logging.INFO)
    app.logger.addHandler(handler)
    app.logger.setLevel(logging.INFO)
    app.logger.info('DynaDash starting (%s)', config_name)


def _configure_uploads(app):
    folder = app.config.get('UPLOAD_FOLDER', 'uploads')
    if not os.path.isabs(folder):
        folder = os.path.join(app.instance_path, folder)
    os.makedirs(folder, exist_ok=True)
    app.config['UPLOAD_FOLDER'] = folder


def _register_blueprints(app):
    from .blueprints.auth import auth as auth_bp
    from .blueprints.data import data as data_bp
    from .blueprints.visual import visual as visual_bp
    app.register_blueprint(auth_bp)
    app.register_blueprint(data_bp)
    app.register_blueprint(visual_bp)
