"use client";

import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import Link from "next/link";
import { useState } from "react";

import { Card, ErrorBox, Loading } from "@/components/ui";
import { api, unwrap } from "@/lib/api";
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
    </div>
  );
}
