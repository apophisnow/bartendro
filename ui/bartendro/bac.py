# -*- coding: utf-8 -*-
"""A guess at how drunk somebody is.

This is entertainment. It is on a drinks robot, it is shown next to a button
that pours more, and it is wrong in ways nobody standing at a bar can correct
for. Everything below is arranged so that it is wrong in a stated direction
rather than an unknown one, and so that the number is never the thing a person
uses to decide whether to drive.

The model is Widmark's, which is the one every online calculator uses:

    BAC% = A / (W * r) * 100 - beta * t

`A` is grams of ethanol drunk, `W` grams of body mass, `r` the fraction of the
body that behaves like water for this purpose, `beta` the rate the liver works
at and `t` hours. It dates from 1932 and it assumes the drink is in the
bloodstream the instant it is swallowed, which is the single largest error
here: a real curve takes thirty to ninety minutes to peak, so the first drink
of the evening reads high and a fast round reads very high.

What it also cannot know: whether anybody actually drank what the machine
poured, what they ate, what they drank elsewhere, what they are on, how their
liver is, or whether they handed the glass to a friend. The machine knows what
left the bottles and whose glass was under the nozzle. That is all.

Two deliberate choices about the arithmetic:

  * Elimination is applied to the running total in time order, not to each
    drink separately. Burning off is something a body does at a rate, not
    something each drink does on its own -- ten drinks spread over five hours
    are not ten drinks that have each individually expired.

  * The total is floored at zero as it goes, so an evening that started at six
    and resumed at midnight does not carry a negative balance into the second
    half and read sober through the first three.
"""

#: Grams in a millilitre of ethanol.
ETHANOL_G_PER_ML = 0.789

#: Percentage points of BAC burned off per hour. Real figures run from about
#: 0.012 to 0.020 and vary by person, by sex and by how habituated somebody
#: is; 0.015 is the middle of that and the number every published calculator
#: uses, which matters more than precision for a figure being compared against
#: whatever the person next to them looked up on their phone.
BURN_PER_HOUR = 0.015

#: Widmark's r. The fraction of body mass that ethanol distributes into,
#: which is essentially the body-water fraction and differs between the sexes
#: by enough to matter at this crudity. These are his original averages.
R_MALE = 0.68
R_FEMALE = 0.55

#: Somebody who has not said. Stated here rather than buried at a call site,
#: because every screen showing a number from an assumed build has to say so.
DEFAULT_SEX = 'male'
DEFAULT_WEIGHT_LB = 140.0

G_PER_LB = 453.59237

#: Ethanol in one US standard drink. What "you have had about four" counts in.
STD_DRINK_G = 14.0

#: How far back a pour can matter. At 0.015/hour the model burns off a BAC of
#: 0.36 in a day, which is roughly twice the highest figure anybody has
#: survived -- so nothing older than this can still be contributing, and not
#: reading it is one less query on a machine with an SD card for a disk.
LOOKBACK_HOURS = 24


def widmark_r(sex):
    """The distribution fraction for a stated sex, or the default's."""
    if sex == 'female':
        return R_FEMALE
    if sex == 'male':
        return R_MALE
    return R_FEMALE if DEFAULT_SEX == 'female' else R_MALE


def ethanol_g(ml, abv):
    """Grams of ethanol in `ml` millilitres at `abv` percent."""
    if not ml or not abv:
        return 0.0
    return float(ml) * (float(abv) / 100.0) * ETHANOL_G_PER_ML


def estimate(drinks, weight_lb=0, sex='', now=0):
    """Blood alcohol now, from what somebody has been poured.

    `drinks` is an iterable of (unix_time, grams_of_ethanol) in any order.
    `weight_lb` of 0 and a blank `sex` mean they did not say, and the default
    build is used -- which the result reports, because a number worked out
    from an assumed body is a different claim from one worked out from theirs.

    Returns a dict rather than a model so that this module stays arithmetic
    and can be tested without a database or an app context.
    """

    assumed_weight = not weight_lb or weight_lb <= 0
    assumed_sex = sex not in ('male', 'female')
    weight = DEFAULT_WEIGHT_LB if assumed_weight else float(weight_lb)
    r = widmark_r(DEFAULT_SEX if assumed_sex else sex)

    # Grams of body mass. Widmark's formula wants the whole body, not the
    # water in it -- r is what turns one into the other.
    body_g = weight * G_PER_LB

    ordered = sorted((t, g) for t, g in drinks if g > 0)
    ordered = [(t, g) for t, g in ordered
               if now - t <= LOOKBACK_HOURS * 3600]

    bac = 0.0
    total_g = 0.0
    last = ordered[0][0] if ordered else now

    for when, grams in ordered:
        # Burn off whatever the body got through between the previous drink
        # and this one, before adding this one on top.
        bac = max(0.0, bac - BURN_PER_HOUR * (when - last) / 3600.0)
        last = when
        bac += grams / (body_g * r) * 100.0
        total_g += grams

    # And from the last drink until now.
    bac = max(0.0, bac - BURN_PER_HOUR * (now - last) / 3600.0)

    # Hours until it reaches zero, for somebody who stops here. Not a promise
    # about driving: it is the same model, with the same errors, run forwards.
    sober_in = bac / BURN_PER_HOUR if bac > 0 else 0.0

    return {
        'bac': round(bac, 4),
        'drinks': round(total_g / STD_DRINK_G, 2),
        'ethanol_g': round(total_g, 2),
        'sober_in_hours': round(sober_in, 2),
        'assumed_weight': assumed_weight,
        'assumed_sex': assumed_sex,
        'weight_lb': round(weight, 1),
        'sex': DEFAULT_SEX if assumed_sex else sex,
    }
