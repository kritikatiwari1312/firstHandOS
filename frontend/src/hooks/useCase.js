import { useCallback, useEffect, useState } from "react";
import { api } from "../api";

export function useCase(user) {
  const [caseData, setCaseData] = useState(null);
  const [scenario, setScenario] = useState(null);
  const [error, setError] = useState(null);

  const refresh = useCallback(async () => {
    try {
      const [c, s] = await Promise.all([
        api("/api/case", { user }),
        api("/api/scenario", { user }),
      ]);
      setCaseData(c);
      setScenario(s);
      setError(null);
    } catch (e) {
      setError(e.message);
    }
  }, [user]);

  useEffect(() => {
    refresh();
    const es = new EventSource("/api/events");
    es.onmessage = () => refresh();
    return () => es.close();
  }, [refresh]);

  return { caseData, scenario, error, refresh, setCaseData };
}
