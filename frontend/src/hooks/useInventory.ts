import { useEffect, useState, useCallback, useRef } from "react";
import { fetchAdvisor } from "@/api";
import type { AdvisorData } from "@/types";
import { useLiveRefresh } from "@/hooks/useLiveRefresh";

export function useInventory() {
  const [data, setData] = useState<AdvisorData>();
  const [error, setError] = useState(false);
  const version = useRef(0);
  const refresh = useCallback(() => {
    const id = ++version.current;
    fetchAdvisor()
      .then((v) => {
        if (id === version.current) {
          setData(v);
          setError(false);
        }
      })
      .catch(() => {
        if (id === version.current) setError(true);
      });
  }, []);
  useEffect(() => {
    refresh();
  }, [refresh]);
  useLiveRefresh(refresh);
  return { data, error, refresh };
}
