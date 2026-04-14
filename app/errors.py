from flask import jsonify, render_template, request

_MESSAGES = {
    400: ('Bad Request',          'The request could not be understood.'),
    401: ('Unauthorized',         'You must be signed in to view this page.'),
    403: ('Forbidden',            "You don't have permission to access this resource."),
    404: ('Not Found',            'The page you are looking for does not exist.'),
    405: ('Method Not Allowed',   'This action is not supported on this resource.'),
    429: ('Too Many Requests',    'You are being rate limited. Try again soon.'),
    500: ('Internal Server Error','Something went wrong on our end.'),
}


def _render(code, exc):
    title, message = _MESSAGES.get(code, ('Error', str(exc)))
    if request.path.startswith('/api/'):
        return jsonify(error=title, message=str(exc)), code
    return render_template('errors/error.html', code=code, title=title, message=message), code


def register_error_handlers(app):
    for code in _MESSAGES:
        app.register_error_handler(code, lambda e, c=code: _render(c, e))

    @app.errorhandler(Exception)
    def _unhandled(exc):
        app.logger.exception('Unhandled exception: %s', exc)
        return _render(500, exc)
