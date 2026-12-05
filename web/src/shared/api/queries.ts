import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";

import { useApi } from "./apiContext";
import { ApiError } from "./client";
import type { components } from "./schema";

export type Health = components["schemas"]["HealthOut"];
export type SecretStatus = components["schemas"]["SecretStatusOut"];
export type SecretName = SecretStatus["name"];

export const queryKeys = {
  health: ["health"] as const,
  secrets: ["secrets"] as const,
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

/** Message the API gave for a failed request (it never contains a submitted secret). */
function detailOf(error: unknown, status: number): string {
  if (typeof error === "object" && error !== null && "detail" in error) {
    const { detail } = error;
    if (typeof detail === "string") return detail;
  }
  return `request failed with HTTP ${status}`;
}

/** Masked status of every secret (never the values). */
export function useSecrets() {
  const api = useApi();
  return useQuery({
    queryKey: queryKeys.secrets,
    queryFn: async (): Promise<SecretStatus[]> => {
      const { data, error, response } = await api.GET("/api/secrets");
      if (data === undefined) throw new ApiError(response.status, detailOf(error, response.status));
      return data;
    },
  });
}

/** Store or replace a secret; the response is its masked status. */
export function useSetSecret() {
  const api = useApi();
  const queryClient = useQueryClient();
  return useMutation({
    mutationFn: async ({ name, value }: { name: SecretName; value: string }) => {
      const { data, error, response } = await api.PUT("/api/secrets/{name}", {
        params: { path: { name } },
        body: { value },
      });
      if (data === undefined) throw new ApiError(response.status, detailOf(error, response.status));
      return data;
    },
    onSuccess: () => queryClient.invalidateQueries({ queryKey: queryKeys.secrets }),
  });
}

/** Remove a stored secret. */
export function useDeleteSecret() {
  const api = useApi();
  const queryClient = useQueryClient();
  return useMutation({
    mutationFn: async (name: SecretName) => {
      const { data, error, response } = await api.DELETE("/api/secrets/{name}", {
        params: { path: { name } },
      });
      if (data === undefined) throw new ApiError(response.status, detailOf(error, response.status));
      return data;
    },
    onSuccess: () => queryClient.invalidateQueries({ queryKey: queryKeys.secrets }),
  });
}
