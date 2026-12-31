# Bartendro collection

The default database contains 120 recipes and 24 featured choices. The reference set is the [IBA collection](https://iba-world.com/cocktails/all-cocktails/) plus the remaining entries from [Drinks International 2026](https://drinksint.com/the-bestselling-classic-cocktails-at-the-worlds-best-bars-2026/) and nine everyday orders. Recipe links identify references. The measures are Bartendro adaptations.

## Serving a drink

Each ingredient tuple in recipes.json holds a bottle name, quantity, unit and stage. Only the pump stage can use a dispenser. Before and after refer to the two written instructions. The method includes additional garnishes and solids. A Bellini is entirely manual. Alcohol estimates use the catalog strengths before ice or dilution. Check actual bottle labels when stocking the machine.

The standard pour override is zero so a single base spirit keeps its stated quantity. Untallied splashes and top-ups have house measurements. Dashes use the existing 0.92 ml estimate. A barspoon is generally 5 ml. Egg preparations call for pasteurized products. The Sazerac rinse is discarded. The Zombie's grapefruit and cinnamon mixture is split into two lines. Check manual amounts and garnishes when resizing a drink.

## Installing

Fresh provisioning copies the default SQLite file. It never resets an existing database. The optional catalog/photos directory is local to this installation and excluded from Git. The provisioner imports the pack only on first install. Copy the photo directory from the collection archive when using another checkout. Keep the photo index with the files and review rights before redistribution.

For a one-time conversion, run the following with a separate, backed-up 83-recipe database already migrated to schema 0001.

    python3 ui/catalog/install.py original.db proposed.db

The converter creates a new database, replaces menu sections and recipes, retains historical pour snapshots and preserves bottle IDs. It disables the legacy 44 ml override, fixes legacy 30% generic gin and tequila estimates, and adds product parents. Review the copy before restoring it. It does not upload photos or change a running machine. Never ship a robot backup as the default database.

The frontend reads the featured sections, aliases and reference links from recipes.json. Rebuild it after edits. Run the catalog test to detect drift between the recipe data and the shipped database.
