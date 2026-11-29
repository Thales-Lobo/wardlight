import { useQuery } from "@tanstack/react-query";

import { useApi } from "./apiContext";
import { ApiError } from "./client";
import type { components } from "./schema";

export type Health = components["schemas"]["HealthOut"];

export const queryKeys = {
  health: ["health"] as const,
};

/** Backend liveness, version and runtime mode. */
export function useHealth() {
  const api = useApi();
  return useQuery({
    queryKey: queryKeys.health,
    queryFn: async (): Promise<Health> => {
      const { data, response } = await api.GET("/api/health");
      if (!response.ok || data === undefined) {
        throw new ApiError(response.status, `health check failed with HTTP ${response.status}`);
      }
      return data;
    },
    staleTime: 30_000,
  });
}
