import { useState, useEffect, useCallback } from "react";
import { toast } from "sonner";
import type { SystemOptions } from "@/types";
import { fetchOptions, saveOptions } from "@/api";

/**
 * The options table, saved as you change it.
 *
 * Every write sends only the keys that changed. The server updates what it
 * receives and leaves the rest alone, so two pages editing different settings
 * cannot overwrite each other -- which matters most for the wifi settings,
 * owned by the Network page and easy to clobber from here.
 */
export function useLiveOptions() {
  const [options, setOptions] = useState<SystemOptions | null>(null);
  const [loading, setLoading] = useState(true);
  const [saving, setSaving] = useState(false);
  const [savedAt, setSavedAt] = useState(0);

  /**
   * Read the whole set again.
   *
   * For settings this page does not write itself: uploading a background
   * changes background_image on the server, and without this the card goes on
   * showing the picture that was there before.
   */
  const reload = useCallback(async () => {
    try {
      setOptions(await fetchOptions());
    } catch (err) {
      toast.error((err as Error).message);
    }
  }, []);

  useEffect(() => {
    fetchOptions()
      .then(setOptions)
      .catch((err) => toast.error((err as Error).message))
      .finally(() => setLoading(false));
  }, []);

  /** Write one setting straight through. */
  const commit = useCallback(
    async <K extends keyof SystemOptions>(key: K, value: SystemOptions[K]) => {
      setOptions((prev) => (prev ? { ...prev, [key]: value } : prev));
      setSaving(true);
      try {
        await saveOptions({ [key]: value } as Partial<SystemOptions>);
        setSavedAt(Date.now());
      } catch (err) {
        toast.error((err as Error).message);
        // Put the control back where the machine actually is.
        fetchOptions()
          .then(setOptions)
          .catch(() => undefined);
      } finally {
        setSaving(false);
      }
    },
    []
  );

  /** Local edit only, for fields that commit on blur rather than per keystroke. */
  const update = useCallback(<K extends keyof SystemOptions>(key: K, value: SystemOptions[K]) => {
    setOptions((prev) => (prev ? { ...prev, [key]: value } : prev));
  }, []);

  /** Save several keys at once, for fields held back until deliberately saved. */
  const commitMany = useCallback(async (patch: Partial<SystemOptions>) => {
    setSaving(true);
    try {
      await saveOptions(patch);
      setSavedAt(Date.now());
      return true;
    } catch (err) {
      toast.error((err as Error).message);
      return false;
    } finally {
      setSaving(false);
    }
  }, []);

  return { options, setOptions, loading, saving, savedAt, commit, update, commitMany, reload };
}
