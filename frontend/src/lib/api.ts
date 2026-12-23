import createClient from "openapi-fetch";

import type { components, paths } from "./api-types";

export type Schemas = components["schemas"];

export const api = createClient<paths>({ baseUrl: "/api" });

const MESSAGES: Record<string, string> = {
  non_connecte: "Session expirée, reconnecte-toi.",
  identifiants_invalides: "Email ou mot de passe incorrect.",
  trop_de_tentatives: "Trop de tentatives ratées. Réessaie dans 15 minutes.",
  email_deja_utilise: "Un compte existe déjà avec cet email.",
  steam_id_invalide: "Steam ID ou URL de profil non reconnu.",
  steam_id_manquant: "Renseigne d'abord ton Steam ID dans ton profil.",
  inventaire_prive:
    "Ton inventaire Steam est privé. Dans Steam : Profil → Modifier le profil → Confidentialité → Inventaire : Public.",
  steam_indisponible: "Steam ne répond pas pour le moment, réessaie dans quelques minutes.",
  actualisation_trop_rapprochee: "Patiente une minute entre deux actualisations.",
  exemplaire_introuvable: "Exemplaire introuvable.",
  skin_introuvable: "Ce skin n'est ni dans ton inventaire ni dans tes suivis.",
  alerte_introuvable: "Alerte introuvable.",
  trop_d_alertes: "Tu as atteint le maximum de 200 alertes.",
  trop_de_suivis: "Tu as atteint le maximum de 200 suivis.",
  webhook_invalide:
    "Webhook refusé par Discord. Copie l'URL complète depuis Paramètres du salon → Intégrations → Webhooks.",
  webhook_manquant: "Aucun webhook Discord enregistré.",
  discord_indisponible: "Discord ne répond pas pour le moment, réessaie dans quelques minutes.",
};

export class ApiError extends Error {
  constructor(
    readonly status: number,
    readonly code: string,
  ) {
    super(MESSAGES[code] ?? "Une erreur est survenue.");
  }
}

function toApiError(result: { error?: unknown; response: Response }): ApiError {
  const detail = (result.error as { detail?: unknown } | undefined)?.detail;
  const code = typeof detail === "string" ? detail : "validation";
  return new ApiError(result.response.status, code);
}

/** Renvoie les données d'une réponse openapi-fetch, ou lève une ApiError lisible. */
export function unwrap<T>(result: { data?: T; error?: unknown; response: Response }): T {
  if (result.error !== undefined || result.data === undefined) throw toApiError(result);
  return result.data;
}

/** Pour une réponse sans contenu (204) : lève une ApiError lisible si la requête a échoué. */
export function ensureOk(result: { error?: unknown; response: Response }): void {
  if (!result.response.ok) throw toApiError(result);
}
