"use client";

import { useMutation, useQueryClient } from "@tanstack/react-query";
import Link from "next/link";
import { useState } from "react";

import { ErrorBox, SkinIcon } from "@/components/ui";
import { api, ensureOk, type Schemas, unwrap } from "@/lib/api";
import { formatAgo, formatDateTime, formatEuros, parseEuros } from "@/lib/format";

const SENS_LABELS: Record<Schemas["Sens"], string> = {
  au_dessus: "au-dessus de",
  en_dessous: "en dessous de",
};
const SERIE_LABELS: Record<Schemas["SerieAlerte"], string> = {
  cours: "cours (ventes)",
  annonce_skinport: "annonce Skinport",
};

export function AlertForm({ skinId }: { skinId: number }) {
  const queryClient = useQueryClient();
  const [sens, setSens] = useState<Schemas["Sens"]>("au_dessus");
  const [serie, setSerie] = useState<Schemas["SerieAlerte"]>("cours");
  const [seuil, setSeuil] = useState("");
  const cents = parseEuros(seuil);
  const invalid = cents === null || Number.isNaN(cents) || cents <= 0;

  const create = useMutation({
    mutationFn: async (seuilCents: number) =>
      unwrap(await api.POST("/alertes", { body: { skin_id: skinId, sens, serie, seuil_cents: seuilCents } })),
    onSuccess: () => {
      setSeuil("");
      return queryClient.invalidateQueries();
    },
  });

  return (
    <form
      className="flex flex-wrap items-center gap-2 text-sm"
      onSubmit={(event) => {
        event.preventDefault();
        if (!invalid && cents !== null) create.mutate(cents);
      }}
    >
      <span>Préviens-moi quand le</span>
      <select
        value={serie}
        onChange={(e) => setSerie(e.target.value as Schemas["SerieAlerte"])}
        className="rounded-md border border-border bg-surface px-2 py-1"
      >
        <option value="cours">cours (ventes)</option>
        <option value="annonce_skinport">prix de l&apos;annonce Skinport</option>
      </select>
      <span>passe</span>
      <select
        value={sens}
        onChange={(e) => setSens(e.target.value as Schemas["Sens"])}
        className="rounded-md border border-border bg-surface px-2 py-1"
      >
        <option value="au_dessus">au-dessus de</option>
        <option value="en_dessous">en dessous de</option>
      </select>
      <input
        inputMode="decimal"
        placeholder="Seuil €"
        value={seuil}
        onChange={(e) => setSeuil(e.target.value)}
        aria-invalid={seuil !== "" && invalid}
        className="tabular w-28 rounded-md border border-border bg-surface px-2 py-1 aria-invalid:border-down"
      />
      <button
        type="submit"
        disabled={invalid || create.isPending}
        className="rounded-md bg-accent px-3 py-1 text-white disabled:opacity-50"
      >
        Créer l&apos;alerte
      </button>
      {create.isError && <ErrorBox error={create.error} />}
    </form>
  );
}

export function AlertList({ alertes, showSkin = false }: { alertes: Schemas["AlerteOut"][]; showSkin?: boolean }) {
  if (alertes.length === 0) return <p className="text-sm text-muted">Aucune alerte.</p>;
  return (
    <ul className="divide-y divide-border">
      {alertes.map((alerte) => (
        <AlertRow key={alerte.id} alerte={alerte} showSkin={showSkin} />
      ))}
    </ul>
  );
}

function AlertRow({ alerte, showSkin }: { alerte: Schemas["AlerteOut"]; showSkin: boolean }) {
  const queryClient = useQueryClient();
  const refresh = () => queryClient.invalidateQueries();
  const remove = useMutation({
    mutationFn: async () =>
      ensureOk(await api.DELETE("/alertes/{alerte_id}", { params: { path: { alerte_id: alerte.id } } })),
    onSuccess: refresh,
  });
  const rearm = useMutation({
    mutationFn: async () =>
      unwrap(await api.POST("/alertes/{alerte_id}/rearmer", { params: { path: { alerte_id: alerte.id } } })),
    onSuccess: refresh,
  });
  const error = remove.error ?? rearm.error;

  return (
    <li className="flex flex-wrap items-center gap-3 py-2 text-sm">
      {showSkin && (
        <>
          <SkinIcon url={alerte.icon_url} name={alerte.name} size={32} />
          <Link href={`/skins/${alerte.skin_id}`} className="min-w-0 flex-1 basis-48 truncate hover:text-accent">
            {alerte.name}
          </Link>
        </>
      )}
      <span className={showSkin ? "" : "flex-1"}>
        {SERIE_LABELS[alerte.serie]} {SENS_LABELS[alerte.sens]}{" "}
        <span className="tabular font-medium">{formatEuros(alerte.seuil_cents)}</span>
      </span>
      <span className="tabular text-muted" title={formatDateTime(alerte.prix_actuel_at)}>
        actuel {formatEuros(alerte.prix_actuel_cents)}
      </span>
      {alerte.declenchee_at ? (
        <span
          className="rounded bg-accent/15 px-1.5 py-0.5 text-xs text-accent"
          title={`à ${formatEuros(alerte.prix_declenchement_cents)} le ${formatDateTime(alerte.declenchee_at)}`}
        >
          déclenchée {formatAgo(alerte.declenchee_at)}
          {alerte.notifiee ? " · Discord ✓" : ""}
        </span>
      ) : (
        <span className="rounded bg-border px-1.5 py-0.5 text-xs text-muted">en attente</span>
      )}
      {alerte.declenchee_at && (
        <button
          type="button"
          onClick={() => rearm.mutate()}
          disabled={rearm.isPending}
          className="text-muted hover:text-foreground"
          title="Remettre en attente sans attendre que le prix revienne de l'autre côté du seuil"
        >
          Réarmer
        </button>
      )}
      <button
        type="button"
        onClick={() => remove.mutate()}
        disabled={remove.isPending}
        className="text-muted hover:text-down"
      >
        Supprimer
      </button>
      {error && <ErrorBox error={error} />}
    </li>
  );
}
