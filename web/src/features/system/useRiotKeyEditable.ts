import { useSecrets } from "../../shared/api/queries";

/** Whether the Riot API key can be pasted here (false when an environment variable sets it). */
export function useRiotKeyEditable(): boolean {
  const secrets = useSecrets();
  return secrets.data?.find((secret) => secret.name === "riot_api_key")?.editable ?? true;
}
