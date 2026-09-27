# -*- coding: utf-8 -*-
"""Who may do what.

Three roles, and the difference between them is what they may do rather than
what they are:

  admin   runs the bar -- recipes, ingredients, dispensers, options, network,
          the database, and the people
  staff   works the bar -- pours, cleans, tests pumps, calibrates, reads
          reports
  guest   drinks at the bar, and is authenticated without being authorised.
          Being known is the whole point: the machine can log what this person
          poured and show them their own evening. Nothing else follows.

An anonymous browser gets exactly what a guest gets, so the customer-facing
screen needs no login and a guest swiping a glass gains no access -- only a
name on their pours.

Refusals are two different codes, because they want two different answers from
the caller: 401 means log in, 403 means you are logged in and this is not
yours. Answering 403 with a login prompt sends someone round a loop that
cannot help them.
"""

from functools import wraps

from flask import current_app
from flask_login import current_user
from werkzeug.exceptions import Forbidden, Unauthorized

from bartendro import db, login_manager
from bartendro.model.user import User, ROLE_ADMIN, ROLE_STAFF  # noqa: F401 -- re-exported


@login_manager.user_loader
def load_user(user_id):
    """The user a session cookie names, or None.

    None is the important half: it is what makes a forged or stale cookie
    resolve to nobody instead of to an authenticated user of that name. What
    was here built a user out of whatever name the cookie carried and checked
    it against nothing, so the cookie was not evidence of a password -- it was
    the credential.
    """
    try:
        return db.session.get(User, int(user_id))
    except (TypeError, ValueError):
        return None


def authenticate(name, password):
    """The user those credentials belong to, or None.

    An unknown name and a wrong password answer the same way on purpose: which
    of the two it was is not the asker's business.
    """
    user = (db.session.query(User)
            .filter(db.func.lower(User.name) == (name or '').strip().lower())
            .first())
    if user is None or not user.check_password(password or ''):
        return None
    return user


@login_manager.unauthorized_handler
def unauthorized():
    """What a request that needed a login and did not have one gets back.

    Flask-Login's default is to redirect to a login page. There is no longer
    one to redirect to -- logging in is POST /ws/session, and the frontend
    already looks for this status code.
    """
    raise Unauthorized("Log in first")


def _requires(allowed, description):
    def decorator(view):
        @wraps(view)
        def wrapper(*args, **kwargs):
            # The same escape hatch flask_login's own login_required honours,
            # so a test suite turns off every check with one setting rather
            # than two that can drift apart.
            if current_app.config.get('LOGIN_DISABLED'):
                return view(*args, **kwargs)
            if not current_user.is_authenticated:
                raise Unauthorized("Log in first")
            if not allowed(current_user):
                raise Forbidden("This needs %s" % description)
            return view(*args, **kwargs)
        return wrapper
    return decorator


#: Changes how the bar is set up: its options, its catalogue, its recipes, its
#: people. Not what is standing on it -- that used to be here, on the strength
#: of being a write to the dispenser row, and it meant a bartender could run a
#: pump by hand but not say what was in it. Putting a bottle on a machine is
#: working the bar.
admin_required = _requires(lambda user: user.is_admin, "an administrator")

#: Works the bar: pours, stocks, fills, cleans. An admin can do anything staff
#: can.
staff_required = _requires(lambda user: user.is_staff, "a staff login")


def acting_as_admin():
    """Whether this request may grant access rather than merely use it.

    For the few places where the question is a branch inside a view rather than
    a decorator on it: a staff endpoint whose body carries one field only an
    administrator may set. Honours the same LOGIN_DISABLED escape hatch the
    decorators do, so a test suite still turns off every check with one
    setting rather than with one setting and an exception.
    """
    if current_app.config.get('LOGIN_DISABLED'):
        return True
    return bool(getattr(current_user, 'is_admin', False))


def device_required(control=False):
    """This has to come from one of the bar's own screens, or from staff.

    A second axis from the three roles above, and a narrower one. Those ask who
    is making the request; this asks which screen it came from, because the
    tablet on the counter runs logged out all night and "logged out" is
    therefore not something the machine has ever been able to refuse.

    `control=True` means the tablet rather than the television: pouring, and
    the stream of every tag the reader sees. A display device is a dashboard on
    a wall and has no business with either.

    Staff and admins pass regardless, and so does everybody when the bar has
    not turned pairing on. See pairing.py for both arguments.
    """
    def decorator(view):
        @wraps(view)
        def wrapper(*args, **kwargs):
            # Imported here rather than at the top: pairing.py reads the
            # options off `app`, and importing it at module scope would put it
            # in the import cycle this module sits at the bottom of.
            from bartendro import pairing

            if current_app.config.get('LOGIN_DISABLED'):
                return view(*args, **kwargs)
            if not pairing.enforced():
                return view(*args, **kwargs)
            # A password outranks a cookie. Somebody who typed one is not
            # anonymous, which is the only thing pairing is about.
            if current_user.is_authenticated and current_user.is_staff:
                return view(*args, **kwargs)

            device = pairing.this_device()
            if device is None:
                raise Forbidden("This screen has not been paired with the bar")
            if control and not device.is_control:
                raise Forbidden("This screen is a %s, not a control" % device.role)
            return view(*args, **kwargs)
        return wrapper
    return decorator


def scanner_required(view):
    """Staff, or a phone the bar paired as a scanner.

    For putting a tag on the scan stream. A scanner's cookie is the credential
    here whether or not the bar is asking screens to pair: pairing enforced is
    about what an *anonymous* screen may do, and a scanner is not anonymous --
    an administrator made the code it redeemed. Nobody has to log in on the
    phone in a bartender's pocket, which is the point of pairing it.

    What it posts is always said to be staff's (see scanner.SOURCE_STAFF), so
    the counter tablet is never sent it. That is what makes this safe to hand a
    phone: it can offer any number it likes to the glassware page, and none of
    them logs anybody in.
    """
    @wraps(view)
    def wrapper(*args, **kwargs):
        from bartendro import pairing

        if current_app.config.get('LOGIN_DISABLED'):
            return view(*args, **kwargs)
        if current_user.is_authenticated and current_user.is_staff:
            return view(*args, **kwargs)
        device = pairing.this_device()
        if device is not None and device.is_scanner:
            return view(*args, **kwargs)
        if not current_user.is_authenticated:
            raise Unauthorized("Log in first")
        raise Forbidden("This needs a staff login or a paired scanner")
    return wrapper
