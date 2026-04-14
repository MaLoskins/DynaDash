from flask import current_app, request
from flask_login import current_user
from flask_socketio import join_room

from . import socketio


@socketio.on('connect')
def _connect():
    if current_user.is_authenticated:
        current_app.logger.debug('Socket connected sid=%s user=%s', request.sid, current_user.id)


@socketio.on('disconnect')
def _disconnect():
    current_app.logger.debug('Socket disconnected sid=%s', request.sid)


@socketio.on('join')
def _join(data):
    if not current_user.is_authenticated:
        return
    user_id = (data or {}).get('user_id')
    if user_id and str(user_id) == str(current_user.id):
        join_room(f"user_{current_user.id}")
