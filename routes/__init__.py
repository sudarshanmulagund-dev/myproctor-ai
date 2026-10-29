from functools import wraps

from flask import redirect, session, url_for

from models import ADMIN_SESSION_KEY, STUDENT_SESSION_KEY, ORGANIZATION_SESSION_KEY


def login_required(f):
    @wraps(f)
    def wrapper(*args, **kwargs):
        if STUDENT_SESSION_KEY not in session:
            return redirect(url_for("auth.student_login"))
        return f(*args, **kwargs)
    return wrapper


def admin_required(f):
    @wraps(f)
    def wrapper(*args, **kwargs):
        if ADMIN_SESSION_KEY not in session:
            return redirect(url_for("auth.admin_login"))
        return f(*args, **kwargs)
    return wrapper


def organization_required(f):
    @wraps(f)
    def wrapper(*args, **kwargs):
        if ORGANIZATION_SESSION_KEY not in session:
            return redirect(url_for("auth.organization_login"))
        return f(*args, **kwargs)
    return wrapper


def current_student_id():
    return session.get(STUDENT_SESSION_KEY)


def current_admin_id():
    return session.get(ADMIN_SESSION_KEY)


def current_organization_id():
    return session.get(ORGANIZATION_SESSION_KEY)