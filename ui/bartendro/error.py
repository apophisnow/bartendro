# -*- coding: utf-8 -*-
import logging

log = logging.getLogger('bartendro')


class BartendroError(Exception):
    """Something the machine cannot do, said in a sentence.

    Every one of these ends up in front of somebody: the endpoints hand them
    to werkzeug as the description of a 400, a 500 or a 503, and the browser
    puts that in a toast. So what `str()` returns is user-facing text, not a
    debugging aid.

    It used to return `repr(self.err)`, in five identical copies of this class.
    On a string that adds quotes, which werkzeug then escapes, which is how
    "Bartendro is unable to pour drinks right now. Sorry." reached the bar as
    `&#39;Bartendro is unable to pour drinks right now. Sorry.&#39;` -- every
    refusal the machine made, for as long as there have been refusals.

    One base class rather than five copies, because five copies is how the
    same mistake stayed in all of them.
    """

    def __init__(self, err):
        super().__init__(err)
        self.err = err

    def __str__(self):
        return str(self.err)


class BartendroBusyError(BartendroError):
    """Something else has the machine. Answered as a 503."""


class BartendroBrokenError(BartendroError):
    """The machine is in a state it cannot pour from. Answered as a 500."""


class BartendroCantPourError(BartendroError):
    """This particular drink cannot be made right now. Answered as a 400."""


class BartendroCurrentSenseError(BartendroError):
    """A pump drew more current than it should have."""


class BartendroLiquidLevelReadError(BartendroError):
    """A sensor would not say how full a bottle is."""


class I2CIOError(Exception):
    pass


class SerialIOError(Exception):
    pass
