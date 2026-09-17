# -*- coding: utf-8 -*-
"""Sending mail, when the bar has told the machine how.

A drinks robot has two things worth saying by email and no way to say either.
One is to whoever runs it -- the gin is nearly out, and nobody is standing at
the machine to see the light. The other is to a guest who gave an address: what
they had, sent to them rather than shown on a tablet a whole party is queueing
for.

Both need an SMTP server, and this machine cannot be one: it sits behind a
domestic router, often on its own access point with no route out at all, and
mail sent from an address nobody can verify is mail nobody receives. So the bar
supplies a server -- their own, or whatever their mail provider gives them --
and the settings live in the options table next to everything else.

**Nothing here blocks a pour.** `send_quietly` hands the message to a thread
and returns. A pump waiting on a TCP connection to somebody's mail provider is
a drink that takes thirty seconds when the network is having a bad evening, and
an unsent notice is a smaller failure than that by a wide margin. What the
thread does with a failure is write it to the log, which is where somebody
diagnosing "why did I not get the email" will look.

**And nothing here touches the database.** Callers pass finished strings, so a
worker thread never needs an application context or a session of its own.
"""

import logging
import smtplib
import threading
from email.message import EmailMessage
from email.utils import formataddr, parseaddr

from bartendro import app

log = logging.getLogger('bartendro')

#: How long to wait on the server before giving up, in seconds.
#:
#: Short. This runs on a machine at a party, and the failure it is guarding
#: against is a mail server that accepts the connection and then says nothing
#: -- which without a timeout is a thread that never ends.
TIMEOUT = 15

#: How the connection is made. 'starttls' is what almost every provider wants
#: on 587; 'ssl' is the older implicit-TLS 465; 'none' is a relay on the local
#: network that does not offer either, which is a real thing on a home server
#: and a terrible thing anywhere else.
SECURITIES = ('starttls', 'ssl', 'none')


def _opt(key, default=''):
    """One SMTP setting, tolerating the options not being loaded.

    Same guard the rest of the machine uses: before load_options has run there
    is nothing to read, and on a real machine that means startup failed and
    before_request is already refusing everything.
    """
    return getattr(getattr(app, 'options', None), key, default)


def configured():
    """Whether the bar has given this machine somewhere to send mail.

    The host alone. Everything else has a workable default -- a relay on the
    local network needs no username, and the from-address falls back to the
    username -- and asking for four fields before anything can be sent is how a
    feature ends up switched off by accident.
    """
    return bool(str(_opt('smtp_host')).strip())


def sender():
    """What the machine sends as.

    The from-address if the bar set one, and otherwise the username, which for
    most providers is an address and is the one they will accept. Blank when
    neither is set, which `send` refuses on rather than sending mail from
    nobody.
    """
    return (str(_opt('smtp_from')).strip()
            or str(_opt('smtp_username')).strip())


def notice_address():
    """Where an admin notice goes, or '' for a bar that does not want them."""
    return str(_opt('smtp_notify')).strip()


def build(to, subject, body):
    """The message, as a thing that can be inspected without sending it.

    Separate from `send` so a test can read what the machine would have said
    without standing up an SMTP server, which is most of what is worth checking
    about an email.
    """
    message = EmailMessage()
    message['Subject'] = subject
    # The machine's name in front of the address, so a notice in an inbox says
    # which bar it came from before it is opened. parseaddr keeps whatever the
    # operator typed working whether they gave a bare address or a full one.
    name = str(_opt('machine_name', 'Bartendro')).strip()
    message['From'] = formataddr((name, parseaddr(sender())[1] or sender()))
    message['To'] = to
    message.set_content(body)
    return message


class NotConfigured(Exception):
    """The bar has not said where to send mail. Not a failure to send."""


def send(to, subject, body):
    """Send one message now, raising if it does not go.

    For the test button and for anything else somebody is standing in front of
    waiting for an answer. Everything that happens during service goes through
    `send_quietly` instead.
    """
    if not configured():
        raise NotConfigured("This bar has not set up a mail server")
    if not sender():
        raise NotConfigured("This bar has not said what address to send from")
    if not (to or '').strip():
        raise NotConfigured("There is nobody to send that to")

    host = str(_opt('smtp_host')).strip()
    port = int(_opt('smtp_port', 587) or 587)
    security = str(_opt('smtp_security', 'starttls')).strip() or 'starttls'
    user = str(_opt('smtp_username')).strip()
    password = str(_opt('smtp_password'))

    message = build(to, subject, body)

    if security == 'ssl':
        server = smtplib.SMTP_SSL(host, port, timeout=TIMEOUT)
    else:
        server = smtplib.SMTP(host, port, timeout=TIMEOUT)
    try:
        if security == 'starttls':
            server.starttls()
        # Only when there is one. A relay on the local network that accepts
        # anything from the machine's own subnet is a real configuration, and
        # offering it empty credentials is how that stops working.
        if user:
            server.login(user, password)
        server.send_message(message)
    finally:
        try:
            server.quit()
        except Exception:                                   # noqa: BLE001
            # The message has already been accepted or already failed; a
            # server that hangs up rudely on QUIT changes neither.
            pass


def send_quietly(to, subject, body):
    """Send in the background, and write a failure to the log.

    Fire and forget on purpose. Every caller of this is something that happened
    during service -- a bottle running low, a drink finishing -- and none of
    them has anybody waiting on the answer. A daemon thread, so a message still
    in flight cannot hold the machine up on the way down.
    """
    if not configured():
        return

    def attempt():
        try:
            send(to, subject, body)
        except Exception as err:                            # noqa: BLE001
            # Broad on purpose: this is the last frame on a thread nobody is
            # watching, and every way of failing to send mail -- refused,
            # unreachable, rejected, timed out -- ends the same way, as a line
            # in the log for whoever asks why the email never came.
            log.warning("Could not send mail to %s: %s", to, err)

    threading.Thread(target=attempt, name='bartendro-mail',
                     daemon=True).start()
