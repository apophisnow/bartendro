# -*- coding: utf-8 -*-
"""Where this machine sends mail from, and a button that proves it.

Its own endpoints rather than three more fields on /ws/options, for the reason
the network page is its own endpoint: there is a password in here, and a
password on the settings model is a secret handed to the browser on every
settings load. This one reports whether a password is set and never what it
is, which is what a form actually needs.

The test message is the point of the page as much as the settings are. Mail
configuration is four fields that are each individually plausible and wrong
together, and the failure mode without a test is a bar that finds out three
weeks later that it never got the notice about the gin.
"""

from flask import request
from spectree import Response as Spec
from werkzeug.exceptions import BadRequest

from bartendro import app, db, mail
from bartendro.auth import admin_required
from bartendro.model.option import Option
from bartendro.schema import EmailSave, EmailSettings, EmailTest, Outcome
from bartendro.spec import api


def _set(key, value):
    """Write one option to the table and to the copy the process is reading.

    The same two-step every other settings writer does: the table is what
    survives a restart and `app.options` is what the running process reads, and
    writing one without the other is a setting that takes effect next boot.
    """
    row = Option.query.filter_by(key=key).first()
    if row:
        row.value = value
    else:
        db.session.add(Option(key, value))
    in_memory = getattr(app, 'options', None)
    if in_memory is not None:
        setattr(in_memory, key, value)


def _current():
    options = getattr(app, 'options', None)
    return EmailSettings(
        host=str(getattr(options, 'smtp_host', '') or ''),
        port=int(getattr(options, 'smtp_port', 587) or 587),
        security=(str(getattr(options, 'smtp_security', '') or '')
                  if str(getattr(options, 'smtp_security', '')) in mail.SECURITIES
                  else 'starttls'),
        username=str(getattr(options, 'smtp_username', '') or ''),
        # Whether, never what.
        password_set=bool(str(getattr(options, 'smtp_password', '') or '')),
        sender=str(getattr(options, 'smtp_from', '') or ''),
        notify=str(getattr(options, 'smtp_notify', '') or ''),
        configured=mail.configured(),
    )


@app.route('/ws/email')
@admin_required
@api.validate(resp=Spec(HTTP_200=EmailSettings))
def ws_email_get():
    """What the machine has been told about sending mail."""
    return _current()


@app.route('/ws/email', methods=['POST'])
@admin_required
@api.validate(json=EmailSave, resp=Spec(HTTP_200=EmailSettings))
def ws_email_save():
    """Write it. Blank password means untouched, `clear_password` means gone."""
    body = request.context.json
    sent = body.model_fields_set

    if 'port' in sent and not (0 < body.port < 65536):
        raise BadRequest("A port is between 1 and 65535")

    for field, key in (('host', 'smtp_host'), ('security', 'smtp_security'),
                       ('username', 'smtp_username'), ('sender', 'smtp_from'),
                       ('notify', 'smtp_notify')):
        if field in sent:
            _set(key, (getattr(body, field) or '').strip())
    if 'port' in sent:
        _set('smtp_port', body.port)

    if body.clear_password:
        _set('smtp_password', '')
    elif body.password:
        _set('smtp_password', body.password)

    db.session.commit()
    return _current()


@app.route('/ws/email/test', methods=['POST'])
@admin_required
@api.validate(json=EmailTest, resp=Spec(HTTP_200=Outcome))
def ws_email_test():
    """Send a message that proves the settings work, and say what happened.

    An Outcome rather than a refusal, because every way this fails is something
    the operator has to read and act on -- a wrong port, a provider refusing the
    password, a from-address the server will not accept on their behalf. A 500
    with a stack trace in the log is the machine keeping that to itself.
    """
    to = (request.context.json.to or '').strip() or mail.notice_address()
    if not to:
        return Outcome(ok=False,
                       message="Say where to send it, or set an address for "
                               "notices above.")

    try:
        mail.send(to, "%s says hello" % mail.build('', '', '')['From'],
                  "This is the test message from your Bartendro.\n\n"
                  "If you are reading it, the machine can send mail: notices "
                  "about the bar will reach this address, and a guest who "
                  "gave one can be sent what they had.\n")
    except mail.NotConfigured as err:
        return Outcome(ok=False, message=str(err))
    except Exception as err:                                # noqa: BLE001
        # Broad on purpose. smtplib raises a dozen different things and one
        # OSError for "there is no such host", and the operator wants the
        # sentence rather than the class.
        return Outcome(ok=False, message="%s" % err)

    return Outcome(ok=True, message="Sent to %s" % to)
