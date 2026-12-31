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

## Product choices

A pump line names its required ingredient. The optional preferences map in recipes.json names a preferred product for each category. The installer stores those rules in the option table under recipe_choices_<drink id>. Repeated uses of the same ingredient share one rule because the pour endpoint groups quantities by ingredient.

The preferred bottle wins when loaded and approved. Otherwise the normal category, approved descendants and blends apply, followed by any individual bottles the operator explicitly allowed on that recipe. Exact mode requires the selected ingredient itself. Classification alone never authorizes a cut edge. The catalog's reviewed relationships are in normalize.py. Existing installations keep their own relationships and policies until explicitly updated.

Use Ingredients → Ingredient health to review related bottles and duplicates. A merge retires the source and redirects recipe lines. History retains the original database row. Detach stock, blends, children and preferences first. Confirm that both records describe the same product. The retained record keeps its price and photos.

Recipe fidelity in Optimize counts available drinks meeting all their product preferences. The guest menu flags an ingredient strength difference of at least five percentage points. The requested volume stays the same. Verify ABV against each bottle label, especially when a dispenser is assigned to a generic category.

See the [guest substitution review](guest-choices.md) for the order-specific alternatives, excluded families and approval rules.
