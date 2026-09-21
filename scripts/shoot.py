#!/usr/bin/env python3
"""Photograph a page of the running app.

    ./scripts/dev.sh &                       # both halves, see that script
    uv run scripts/shoot.py /admin/dispensers

Writes a PNG and prints where it went. `--text` prints what the page says as
well, which is what a check in a terminal actually reads, and `--click` opens
something first:

    uv run scripts/shoot.py /admin/dispensers --click "Dispenser 1"

Why it exists: a screen is the one thing about this app that cannot be checked
by reasoning about the code that produces it. Every layout mistake worth
catching -- a control in the wrong card, a row that draws for a vessel nobody
has described, a button that says "Fill it up" over a bottle with no size --
type-checks, builds, lints and passes the tests.

**It uses the Chrome already on the machine** (`channel="chrome"`), so there is
no `playwright install` step and no 150 MB browser download. On a machine with
no Chrome, install one or pass --channel msedge.

Logging in is part of it, because every page worth photographing is behind a
login. Give it a name and password that already exist, or let it make an
admin on a throwaway copy of the database -- never on the real one:

    cp ui/bartendro.db /tmp/shot.db
    uv run scripts/shoot.py --make-admin --db /tmp/shot.db /admin/dispensers

and start dev.sh against that same copy:

    BARTENDRO_DATABASE_URI=sqlite:////tmp/shot.db ./scripts/dev.sh
"""
import argparse
import os
import sys
from pathlib import Path

REPO = Path(__file__).resolve().parent.parent


def make_admin(db_path, name, password):
    """Give a throwaway database an administrator you know the password to.

    Refuses anything that looks like a real one. The point of this script is to
    look at a copy of the machine's data, and a copy is the only safe thing to
    be resetting passwords on.
    """
    real = (REPO / 'ui' / 'bartendro.db').resolve()
    if Path(db_path).resolve() == real:
        sys.exit("Refusing to touch %s. Copy it somewhere first." % real)

    os.environ['BARTENDRO_SOFTWARE_ONLY'] = '1'
    os.environ['BARTENDRO_DATABASE_URI'] = 'sqlite:///%s' % Path(db_path).resolve()
    sys.path.insert(0, str(REPO / 'ui'))

    from bartendro import app, db  # noqa: E402 -- after the env above
    from bartendro.model.user import User, ROLE_ADMIN  # noqa: E402

    with app.app_context():
        who = db.session.query(User).filter_by(name=name).first()
        if who is None:
            who = User(name, ROLE_ADMIN, 0)
            db.session.add(who)
        who.role = ROLE_ADMIN
        who.set_password(password)
        db.session.commit()
        print("admin: %s" % who.name)


def shoot(args):
    from playwright.sync_api import sync_playwright

    out = Path(args.out or ('/tmp/%s.png' % args.path.strip('/').replace('/', '-') or 'page'))

    with sync_playwright() as p:
        browser = p.chromium.launch(channel=args.channel, headless=not args.headed)
        page = browser.new_page(
            viewport={'width': args.width, 'height': args.height},
            # Twice the pixels, so text in the image is legible rather than
            # something to squint at and guess.
            device_scale_factor=2,
        )
        # Set before the first paint, so the page comes up in the theme asked
        # for rather than flipping to it a moment later -- a screenshot taken
        # during that is a photograph of the wrong one. The key is
        # ThemeContext's; "system" is what an unset browser resolves to, and
        # headless Chrome's system is light.
        if args.theme != 'system':
            page.add_init_script(
                "try { localStorage.setItem('barbot-theme', %r) } catch (e) {}"
                % args.theme)

        page.goto(args.base + args.path, wait_until='networkidle')
        page.wait_for_timeout(1200)

        # The router sends anything behind a login to /login, so the form
        # showing up *is* the signal to fill it in. A page that did not need
        # one is already where it was asked to go.
        if page.query_selector('input[type="password"]'):
            page.fill('input[type="text"]', args.user)
            page.fill('input[type="password"]', args.password)
            page.click('button[type="submit"]')
            page.wait_for_timeout(2000)
            page.goto(args.base + args.path, wait_until='networkidle')

        # Settling time rather than a selector to wait for: every page here
        # fills itself from a fetch on mount, several do a second one, and a
        # screenshot taken mid-flight is a photograph of a spinner.
        page.wait_for_timeout(args.settle)

        # Half of what is worth looking at is behind a click: a card that
        # expands, a dialog, a tab. Given as text -- `--click "Dispenser 1"` --
        # because that is what a person would aim at, and a CSS path into
        # generated class names is a thing to maintain.
        for label in args.click:
            page.get_by_text(label, exact=False).first.click()
            page.wait_for_timeout(600)

        if args.text:
            print(page.inner_text('body'))
        page.screenshot(path=str(out), full_page=args.full)
        browser.close()

    print("wrote %s" % out)


def main():
    ap = argparse.ArgumentParser(description=__doc__,
                                 formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument('path', nargs='?', default='/admin/dispensers',
                    help="page to photograph, e.g. /admin/dispensers")
    ap.add_argument('--base', default='http://localhost:5173',
                    help="where dev.sh put the UI (default: %(default)s)")
    ap.add_argument('--out', help="PNG to write (default: /tmp/<path>.png)")
    ap.add_argument('--user', default='Karl')
    ap.add_argument('--password', default='letmein123')
    ap.add_argument('--make-admin', action='store_true',
                    help="first, give --db an admin with that name and password")
    ap.add_argument('--db', help="the throwaway database --make-admin writes to")
    ap.add_argument('--width', type=int, default=1000)
    ap.add_argument('--height', type=int, default=1200)
    ap.add_argument('--click', action='append', default=[], metavar='TEXT',
                    help="click something with this text first; repeatable")
    ap.add_argument('--theme', default='system', choices=('system', 'light', 'dark'),
                    help="which theme to photograph it in")
    ap.add_argument('--full', action='store_true', help="the whole scrolling page")
    ap.add_argument('--text', action='store_true', help="also print what it says")
    ap.add_argument('--settle', type=int, default=2500,
                    help="ms to wait for the page to finish fetching")
    ap.add_argument('--channel', default='chrome',
                    help="browser already on this machine (default: %(default)s)")
    ap.add_argument('--headed', action='store_true', help="watch it happen")
    args = ap.parse_args()

    if args.make_admin:
        if not args.db:
            sys.exit("--make-admin needs --db pointing at a copy")
        make_admin(args.db, args.user, args.password)

    shoot(args)


if __name__ == '__main__':
    main()
