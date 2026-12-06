import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";

import { useApi } from "./apiContext";
import { ApiError } from "./client";
import type { components } from "./schema";

export type Health = components["schemas"]["HealthOut"];
export type SecretStatus = components["schemas"]["SecretStatusOut"];
export type SecretName = SecretStatus["name"];
export type RiotKey = components["schemas"]["RiotKeyOut"];
export type RiotKeyState = RiotKey["state"];
export type Recorder = components["schemas"]["RecorderOut"];
export type Recording = components["schemas"]["RecordingOut"];
export type Replay = components["schemas"]["ReplayOut"];
export type ReplaySpeed = components["schemas"]["ReplaySpeed"];
export type Check = components["schemas"]["CheckOut"];
export type CheckStatus = Check["status"];
export type Route = components["schemas"]["RouteOut"];
export type Runtime = components["schemas"]["RuntimeOut"];

export const queryKeys = {
  health: ["health"] as const,
  secrets: ["secrets"] as const,
  riotKey: ["riot-key"] as const,
  recorder: ["recorder"] as const,
  recordings: ["recordings"] as const,
  replay: ["replay"] as const,
  checks: ["system", "checks"] as const,
  runtime: ["system", "runtime"] as const,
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
    onSuccess: () =>
      Promise.all([
        queryClient.invalidateQueries({ queryKey: queryKeys.secrets }),
        queryClient.invalidateQueries({ queryKey: queryKeys.riotKey }),
      ]),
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
    onSuccess: () =>
      Promise.all([
        queryClient.invalidateQueries({ queryKey: queryKeys.secrets }),
        queryClient.invalidateQueries({ queryKey: queryKeys.riotKey }),
      ]),
  });
}

/** What is known about the Riot API key: missing, unchecked, valid or rejected (never the key). */
export function useRiotKey() {
  const api = useApi();
  return useQuery({
    queryKey: queryKeys.riotKey,
    queryFn: async (): Promise<RiotKey> => {
      const { data, error, response } = await api.GET("/api/riot/key");
      if (data === undefined) throw new ApiError(response.status, detailOf(error, response.status));
      return data;
    },
    staleTime: 30_000,
    refetchInterval: 60_000,
  });
}

/** Ask Riot now whether the key works. */
export function useCheckRiotKey() {
  const api = useApi();
  const queryClient = useQueryClient();
  return useMutation({
    mutationFn: async (): Promise<RiotKey> => {
      const { data, error, response } = await api.POST("/api/riot/key/check");
      if (data === undefined) throw new ApiError(response.status, detailOf(error, response.status));
      return data;
    },
    onSuccess: (data) => {
      queryClient.setQueryData(queryKeys.riotKey, data);
    },
  });
}

/** Whether games are recorded, and the file being written. */
export function useRecorder() {
  const api = useApi();
  return useQuery({
    queryKey: queryKeys.recorder,
    queryFn: async (): Promise<Recorder> => {
      const { data, error, response } = await api.GET("/api/recorder");
      if (data === undefined) throw new ApiError(response.status, detailOf(error, response.status));
      return data;
    },
    refetchInterval: 5_000,
  });
}

/** Turn recording on or off. */
export function useSetRecorder() {
  const api = useApi();
  const queryClient = useQueryClient();
  return useMutation({
    mutationFn: async (enabled: boolean): Promise<Recorder> => {
      const { data, error, response } = await api.PUT("/api/recorder", { body: { enabled } });
      if (data === undefined) throw new ApiError(response.status, detailOf(error, response.status));
      return data;
    },
    onSuccess: (data) => {
      queryClient.setQueryData(queryKeys.recorder, data);
    },
  });
}

/** Recorded games, newest first. */
export function useRecordings() {
  const api = useApi();
  return useQuery({
    queryKey: queryKeys.recordings,
    queryFn: async (): Promise<Recording[]> => {
      const { data, error, response } = await api.GET("/api/recordings");
      if (data === undefined) throw new ApiError(response.status, detailOf(error, response.status));
      return data;
    },
    refetchInterval: 10_000,
  });
}

/** Write an anonymized copy of a recording. */
export function useAnonymizeRecording() {
  const api = useApi();
  const queryClient = useQueryClient();
  return useMutation({
    mutationFn: async (fileName: string): Promise<Recording> => {
      const { data, error, response } = await api.POST("/api/recordings/{file_name}/anonymize", {
        params: { path: { file_name: fileName } },
      });
      if (data === undefined) throw new ApiError(response.status, detailOf(error, response.status));
      return data;
    },
    onSuccess: () => queryClient.invalidateQueries({ queryKey: queryKeys.recordings }),
  });
}

/** Delete a recording file. */
export function useDeleteRecording() {
  const api = useApi();
  const queryClient = useQueryClient();
  return useMutation({
    mutationFn: async (fileName: string): Promise<void> => {
      const { error, response } = await api.DELETE("/api/recordings/{file_name}", {
        params: { path: { file_name: fileName } },
      });
      if (!response.ok) throw new ApiError(response.status, detailOf(error, response.status));
    },
    onSuccess: () => queryClient.invalidateQueries({ queryKey: queryKeys.recordings }),
  });
}

/** The running replay; polled every second while one runs. */
export function useReplay() {
  const api = useApi();
  return useQuery({
    queryKey: queryKeys.replay,
    queryFn: async (): Promise<Replay> => {
      const { data, error, response } = await api.GET("/api/replay");
      if (data === undefined) throw new ApiError(response.status, detailOf(error, response.status));
      return data;
    },
    refetchInterval: (query) => (query.state.data?.active === true ? 1_000 : 10_000),
  });
}

/** Start replaying a recording. */
export function useStartReplay() {
  const api = useApi();
  const queryClient = useQueryClient();
  return useMutation({
    mutationFn: async (body: { file_name: string; speed: ReplaySpeed }): Promise<Replay> => {
      const { data, error, response } = await api.POST("/api/replay", { body });
      if (data === undefined) throw new ApiError(response.status, detailOf(error, response.status));
      return data;
    },
    onSuccess: (data) => {
      queryClient.setQueryData(queryKeys.replay, data);
    },
  });
}

/** Stop the replay and go back to the real game. */
export function useStopReplay() {
  const api = useApi();
  const queryClient = useQueryClient();
  return useMutation({
    mutationFn: async (): Promise<Replay> => {
      const { data, error, response } = await api.DELETE("/api/replay");
      if (data === undefined) throw new ApiError(response.status, detailOf(error, response.status));
      return data;
    },
    onSuccess: (data) => {
      queryClient.setQueryData(queryKeys.replay, data);
    },
  });
}

/** The doctor's checks: run when first asked for, then only on request (they reach out). */
export function useChecks() {
  const api = useApi();
  return useQuery({
    queryKey: queryKeys.checks,
    queryFn: async (): Promise<Check[]> => {
      const { data, error, response } = await api.POST("/api/system/checks");
      if (data === undefined) throw new ApiError(response.status, detailOf(error, response.status));
      return data;
    },
    staleTime: Infinity,
    refetchOnWindowFocus: false,
  });
}

/** Try every route to the game. */
export function useProbe() {
  const api = useApi();
  return useMutation({
    mutationFn: async (): Promise<Route[]> => {
      const { data, error, response } = await api.POST("/api/system/probe");
      if (data === undefined) throw new ApiError(response.status, detailOf(error, response.status));
      return data;
    },
  });
}

/** Poll statistics, CPU, memory, database size; refreshed every 5 seconds. */
export function useRuntime() {
  const api = useApi();
  return useQuery({
    queryKey: queryKeys.runtime,
    queryFn: async (): Promise<Runtime> => {
      const { data, error, response } = await api.GET("/api/system/runtime");
      if (data === undefined) throw new ApiError(response.status, detailOf(error, response.status));
      return data;
    },
    refetchInterval: 5_000,
  });
}
