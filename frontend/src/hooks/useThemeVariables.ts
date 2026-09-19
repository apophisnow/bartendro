import { useEffect } from "react";
import { useDisplayOptions } from "@/context/DisplayOptionsContext";
import { themeVariables } from "@/lib/theme";

/**
 * Put the bar's appearance settings on the document, where CSS can read them.
 *
 * On the root element rather than on a wrapper, because that is where the
 * theme tokens are declared and an override has to sit alongside what it is
 * overriding. It also means anything rendered outside the layout's tree --
 * a toast, a modal -- is themed by the same values without being told.
 *
 * Mounted once, at the layout. Two copies would not conflict, since they would
 * be writing identical values, but the settings screen changing a number
 * should repaint the machine once rather than once per listener.
 */
export function useThemeVariables() {
  const { options } = useDisplayOptions();

  useEffect(() => {
    const root = document.documentElement;
    for (const [name, value] of Object.entries(themeVariables(options))) {
      // An empty value is "take this one off again", not "set it to nothing".
      // Setting an empty string leaves the property declared and empty, which
      // is not the same as absent: the stylesheet's own value only comes back
      // once the inline one is gone. An operator who picks a colour and then
      // clears it would otherwise be left with whatever an empty `--primary`
      // renders as, which is nothing at all.
      if (value) root.style.setProperty(name, value);
      else root.style.removeProperty(name);
    }
    // Deliberately not cleaned up on unmount. The stylesheet declares a
    // working default for every one of these, so it would only matter if the
    // layout unmounted -- which is the whole app going away.
  }, [options]);
}
