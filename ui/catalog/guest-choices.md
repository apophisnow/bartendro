# Guest substitution review

The audit covers 120 drinks, 427 ingredient lines and 118 distinct recipe ingredients. The guest list covers 36 lines in 31 drinks. Multiple replacements for one order are shown together and require a single decision. Declining cancels that order.

## Offer only with consent

Use the requested product, its approved descendants or its blend first. If those are unavailable, try any explicitly automatic alternatives and then the following exact bottles in order. No offer expands to other children of the proposed bottle. A pump labeled Whiskey must actually hold plain whiskey. An incorrectly labeled bottle cannot be detected by software.

| Recipe calls for | Offer in order | Affected recipes |
|---|---|---|
| Bourbon | Whiskey → Rye Whiskey | Old Fashioned, Whiskey Sour, Boulevardier, Mint Julep, Paper Plane |
| Rye Whiskey | Whiskey → Bourbon | Manhattan, New York Sour, Remember the Maine, Trinidad Sour, Vieux Carré |
| Blended Scotch | Scotch Whisky | Penicillin, Rusty Nail, Scotch Sour |
| Cognac | Brandy | Alexander, Between the Sheets, Champagne Cocktail, French Connection, Horse’s Neck, Sazerac, Sidecar, Stinger, Suffering Bastard, Vieux Carré |
| Citrus Vodka | Vodka | Cosmopolitan |
| Old Tom Gin | Gin | Casino, Tuxedo |
| Tawny Port | Port | Porto Flip |
| Aged Jamaican Rum | Aged Rum | Mai Tai, Don's Special Daiquiri, Planter’s Punch |
| Brown Crème de Cacao | Creme de Cacao → White Crème de Cacao | Alexander |
| White Crème de Cacao | Creme de Cacao → Brown Crème de Cacao | Grasshopper |
| Green Crème de Menthe | Creme de Menthe → White Crème de Menthe | Grasshopper |
| White Crème de Menthe | Creme de Menthe → Green Crème de Menthe | Stinger |
| Orange Curaçao | Orange Liqueur → Grand Marnier → Triple Sec → Cointreau | Mai Tai, Brandy Crusta |

The less interchangeable cases merit a taste check. Rye changes spice and sweetness, Old Tom is typically sweeter than plain gin, plain vodka drops the citrus flavor, and the colored liqueurs can change appearance. The designer's intended volume stays fixed. The operator can disable any individual proposal in Recipes. These are house preferences, not claims that the results equal the original specifications.

## Already covered

- Triple Sec accepts Cointreau. Cosmopolitan, Corpse Reviver #2, Long Island Iced Tea and Singapore Sling prefer it and retain their existing disclosed category fallback.
- Generic Whiskey, Brandy, Aged Rum, Coffee Liqueur, Raspberry Liqueur, Grenadine, Dry Vermouth and Tequila accept their approved products. The new rules do not reverse the entire tree.
- Only the explicitly listed direction applies. Citrus Vodka can fall back to plain Vodka with consent. A Vodka request cannot use Citrus Vodka, Vanilla Vodka or bacon-infused vodka.

## Other candidates reviewed and left off

| Family | Examples and rationale |
|---|---|
| Flavored and regional spirits | No flavored whiskey for Bourbon or Rye. No automatic Vanilla Vodka replacement for Porn Star Martini or Spicy Fifty. Irish Coffee and Tipperary keep Irish Whiskey. Islay Single Malt in Penicillin is a manual smoky float. |
| Brandy and fortified wine | Calvados, apricot, cherry and peach brandies, Pisco and Grappa retain their distinct bases. Keep the sherries in Bamboo and Sherry Cobbler separate. Sweet and dry vermouth remain distinct. |
| Rum | Dark ’n’ Stormy keeps Goslings. Jungle Bird keeps Blackstrap. Do not collapse the multi-rum builds in Zombie, IBA Tiki, Mai Tai or Three Dots and a Dash into a single generic rum. Illegal retains overproof rum. No light-to-dark or spiced substitutions. |
| Defining ingredients | Grand Margarita keeps Grand Marnier. Mezcal Margarita keeps Mezcal. No blanket swaps between tequila, mezcal, cachaça and aguardiente, between Campari and Aperol, or between green and yellow Chartreuse. Named amari, herbal liqueurs, bitters and other distinct flavors stay specific. |
| Manual sparkling wine | Consider dry sparkling wine by hand for Champagne in French 75, Champagne Cocktail, Old Cuban and Porn Star Martini, or Prosecco in Aperol Spritz, Mimosa, Bellini and Negroni Sbagliato. The automatic dispenser cannot verify a hand addition. |
| Manual mixers and garnishes | No automatic changes between ginger beer and ale, dairy and coconut products, egg whites and yolks, coffee and espresso, fresh fruit and syrups, or different bitters. Keep pantry checks intact. |
| Sugars, juices and modifiers | Demerara, honey, simple and flavored syrups can differ in concentration. Keep lime and lemon, passion fruit purée, syrup and liqueur, and other fruit products separate. No generic substitution based solely on similar wording. |

## Operating rules

In Recipes open the ingredient policy and choose **Do not offer**, **Ask guest each time** or **Allow automatically** for each alternative. Exact-only lines exclude all alternatives. An offer applies to one order. Reload after a stock change if the machine refuses an outdated choice. Guest-dependent recipes are excluded from surprise pours, automatic cut-off replacements and batch service.

The simulator includes conditional drinks in menu coverage and lists them under **Requires guest approval**. Recipe fidelity distinguishes those from drinks still available as originally specified.
