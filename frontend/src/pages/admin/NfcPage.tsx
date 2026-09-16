import { SwitchRow, SaveStatus } from "@/components/OptionRows";
import { useLiveOptions } from "@/hooks/useLiveOptions";
import { useDisplayOptions } from "@/context/DisplayOptionsContext";
import { Card, CardContent, CardHeader, CardTitle } from "@/components/ui/card";

/**
 * What a tag can mean to this bar.
 *
 * Two kinds of tag and the same reader: one in the base of a glass, one on a
 * wrist. What the machine does with a number it has never seen before follows
 * from these switches and nothing else -- with one kind on it assumes that
 * kind, and with both on it has to ask, because only the person holding the
 * thing knows which they are holding.
 */
export default function NfcPage() {
  const { options, loading, saving, savedAt, commit } = useLiveOptions();
  // The welcome screen reads these through the display options, which are
  // fetched once. Without this the menu goes on asking the old question.
  const { reload: reloadDisplay } = useDisplayOptions();

  const set = async (key: "nfc_enabled" | "nfc_glasses" | "nfc_wristbands", on: boolean) => {
    await commit(key, on);
    await reloadDisplay();
  };

  if (loading || !options) {
    return (
      <div className="flex justify-center pt-12">
        <div className="h-8 w-8 animate-spin rounded-full border-4 border-primary border-t-transparent" />
      </div>
    );
  }

  return (
    <div className="mx-auto max-w-2xl space-y-6 p-4">
      <h1 className="text-2xl font-bold">Tags</h1>

      <Card>
        <CardContent className="space-y-4">
          <SwitchRow
            label="Read NFC tags"
            hint="Off for a machine with no reader, or a bar that would rather people just pressed the buttons. The reader is opened when the server starts, so turning this on takes a restart."
            checked={options.nfc_enabled}
            onChange={(v) => void set("nfc_enabled", v)}
          />
        </CardContent>
      </Card>

      <Card>
        <CardHeader>
          <CardTitle className="text-lg">What a tag can be</CardTitle>
        </CardHeader>
        <CardContent className="space-y-4">
          <SwitchRow
            label="Glasses"
            hint="A tag in the base of a glass. Tapping one says which glass it is, and who is drinking out of it."
            checked={options.nfc_glasses}
            onChange={(v) => void set("nfc_glasses", v)}
          />
          <SwitchRow
            label="Wristbands"
            hint="A tag on a wrist. It says who somebody is and nothing about what they are drinking out of — a guest taps one instead of typing their name again, and staff tap one and then a PIN."
            checked={options.nfc_wristbands}
            onChange={(v) => void set("nfc_wristbands", v)}
          />
          {options.nfc_glasses && options.nfc_wristbands && (
            <p className="text-xs text-muted-foreground">
              With both on, a tag the machine has not seen makes the welcome screen ask which it is.
              Turn one off and it stops asking.
            </p>
          )}
          {!options.nfc_glasses && !options.nfc_wristbands && (
            <p className="text-xs text-muted-foreground">
              Nothing can be entered by tapping it. Tags the machine already knows still work.
            </p>
          )}
        </CardContent>
      </Card>

      <SaveStatus saving={saving} savedAt={savedAt} />
    </div>
  );
}
