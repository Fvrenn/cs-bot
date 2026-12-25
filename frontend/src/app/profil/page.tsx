"use client";

import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import Link from "next/link";
import { useState } from "react";

import { Card, ErrorBox, Loading } from "@/components/ui";
import { api, ensureOk, unwrap } from "@/lib/api";
import { formatAgo } from "@/lib/format";

export default function ProfilPage() {
  const queryClient = useQueryClient();
  const me = useQuery({ queryKey: ["me"], queryFn: async () => unwrap(await api.GET("/me")) });
  const [steam, setSteam] = useState("");

  const save = useMutation({
    mutationFn: async () => unwrap(await api.PUT("/me/steam", { body: { steam } })),
    onSettled: () => queryClient.invalidateQueries(),
  });

  if (me.isPending) return <Loading />;
  if (me.isError) return <ErrorBox error={me.error} />;

  return (
    <div className="mx-auto max-w-xl space-y-6">
      <h1 className="text-2xl font-semibold">Profil</h1>
      <Card title="Compte">
        <p>{me.data.email}</p>
      </Card>
      <Card title="Inventaire Steam">
        {me.data.steam_id ? (
          <p className="mb-4 text-sm">
            Steam ID : <span className="font-mono">{me.data.steam_id}</span> · dernier import{" "}
            {formatAgo(me.data.inventory_synced_at)}
          </p>
        ) : (
          <p className="mb-4 text-sm text-muted">
            Colle ton SteamID64 ou l&apos;URL de ton profil Steam. Ton inventaire doit être public.
          </p>
        )}
        <form
          className="flex flex-col gap-2 sm:flex-row"
          onSubmit={(event) => {
            event.preventDefault();
            save.mutate();
          }}
        >
          <input
            value={steam}
            onChange={(e) => setSteam(e.target.value)}
            placeholder="https://steamcommunity.com/id/… ou 7656119…"
            required
            className="flex-1 rounded-lg border border-border bg-background px-3 py-2 text-sm"
          />
          <button
            type="submit"
            disabled={save.isPending}
            className="rounded-lg bg-accent px-4 py-2 text-sm font-medium text-white disabled:opacity-60"
          >
            {save.isPending ? "Import…" : me.data.steam_id ? "Changer" : "Importer"}
          </button>
        </form>
        {save.isError && <div className="mt-3"><ErrorBox error={save.error} /></div>}
        {save.isSuccess && (
          <p className="mt-3 text-sm text-up">
            {save.data.sync.total} objets importés.{" "}
            <Link href="/inventaire" className="underline">Voir mon inventaire</Link>
          </p>
        )}
      </Card>
      <DiscordCard configured={me.data.discord_configured} />
      <PalierCard palier={me.data.palier_pct} />
    </div>
  );
}

function PalierCard({ palier }: { palier: number | null }) {
  const queryClient = useQueryClient();
  const [value, setValue] = useState(String(palier ?? 10));
  const save = useMutation({
    mutationFn: async (palier_pct: number | null) => unwrap(await api.PUT("/me/palier", { body: { palier_pct } })),
    onSuccess: (me) => {
      setValue(String(me.palier_pct ?? 10));
      return queryClient.invalidateQueries({ queryKey: ["me"] });
    },
  });
  const parsed = Number(value.replace(",", "."));
  const valid = Number.isFinite(parsed) && parsed >= 1 && parsed <= 100;

  return (
    <Card title="Mouvements de prix">
      <p className="mb-4 text-sm text-muted">
        Sans rien régler skin par skin : dès que le cours d&apos;un skin que tu possèdes ou suis s&apos;écarte
        d&apos;un palier depuis le dernier message, tu le vois sur le dashboard et tu reçois un message
        Discord. Avec 10 % : +10 %, encore +10 %, puis -10 %… un message à chaque fois.
      </p>
      <p className="mb-3 text-sm">
        {palier === null ? (
          <span className="text-muted">Mouvements coupés.</span>
        ) : (
          <>Palier actuel : <span className="font-medium">{palier.toLocaleString("fr-FR")} %</span></>
        )}
      </p>
      <form
        className="flex flex-wrap items-center gap-2"
        onSubmit={(event) => {
          event.preventDefault();
          if (valid) save.mutate(parsed);
        }}
      >
        <input
          value={value}
          onChange={(e) => setValue(e.target.value)}
          inputMode="decimal"
          aria-label="Palier en pourcentage"
          className="w-20 rounded-lg border border-border bg-background px-3 py-2 text-sm"
        />
        <span className="text-sm text-muted">%</span>
        <button
          type="submit"
          disabled={save.isPending || !valid}
          className="rounded-lg bg-accent px-4 py-2 text-sm font-medium text-white disabled:opacity-60"
        >
          {palier === null ? "Activer" : "Enregistrer"}
        </button>
        {palier !== null && (
          <button
            type="button"
            onClick={() => save.mutate(null)}
            disabled={save.isPending}
            className="text-sm text-muted hover:text-down"
          >
            Couper
          </button>
        )}
      </form>
      {!valid && <p className="mt-2 text-xs text-down">Entre un pourcentage entre 1 et 100.</p>}
      {save.isError && <div className="mt-3"><ErrorBox error={save.error} /></div>}
      <p className="mt-3 text-xs text-muted">
        Sur le cours Skinport (médiane des ventes sur 7 jours), pour les skins à plus de 0,50 €. Les messages
        partent par le webhook Discord ci-dessus.
      </p>
    </Card>
  );
}

function DiscordCard({ configured }: { configured: boolean }) {
  const queryClient = useQueryClient();
  const [url, setUrl] = useState("");
  const refresh = () => queryClient.invalidateQueries({ queryKey: ["me"] });

  const save = useMutation({
    mutationFn: async () => unwrap(await api.PUT("/me/discord", { body: { url } })),
    onSuccess: () => {
      setUrl("");
      return refresh();
    },
  });
  const test = useMutation({ mutationFn: async () => ensureOk(await api.POST("/me/discord/test")) });
  const remove = useMutation({
    mutationFn: async () => unwrap(await api.DELETE("/me/discord")),
    onSuccess: refresh,
  });
  const error = save.error ?? test.error ?? remove.error;

  return (
    <Card title="Alertes Discord">
      {configured ? (
        <div className="mb-4 flex flex-wrap items-center gap-3 text-sm">
          <span className="text-up">Webhook enregistré.</span>
          <button
            type="button"
            onClick={() => test.mutate()}
            disabled={test.isPending}
            className="text-muted hover:text-foreground"
          >
            {test.isSuccess ? "Test envoyé ✓" : "Envoyer un test"}
          </button>
          <button
            type="button"
            onClick={() => remove.mutate()}
            disabled={remove.isPending}
            className="text-muted hover:text-down"
          >
            Retirer
          </button>
        </div>
      ) : (
        <ol className="mb-4 list-decimal space-y-1 pl-5 text-sm text-muted">
          <li>Dans Discord, ouvre les paramètres du salon qui recevra les alertes.</li>
          <li>Intégrations → Webhooks → Nouveau webhook → Copier l&apos;URL du webhook.</li>
          <li>Colle l&apos;URL ci-dessous : un message de test part tout de suite.</li>
        </ol>
      )}
      <form
        className="flex flex-col gap-2 sm:flex-row"
        onSubmit={(event) => {
          event.preventDefault();
          save.mutate();
        }}
      >
        <input
          type="url"
          value={url}
          onChange={(e) => setUrl(e.target.value)}
          placeholder="https://discord.com/api/webhooks/…"
          required
          autoComplete="off"
          className="flex-1 rounded-lg border border-border bg-background px-3 py-2 text-sm"
        />
        <button
          type="submit"
          disabled={save.isPending}
          className="rounded-lg bg-accent px-4 py-2 text-sm font-medium text-white disabled:opacity-60"
        >
          {save.isPending ? "Test…" : configured ? "Remplacer" : "Enregistrer"}
        </button>
      </form>
      {error && <div className="mt-3"><ErrorBox error={error} /></div>}
      <p className="mt-3 text-xs text-muted">
        L&apos;URL permet d&apos;écrire dans ton salon : elle n&apos;est plus jamais affichée une fois enregistrée.
      </p>
    </Card>
  );
}
