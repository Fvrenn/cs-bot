"use client";

import { useMutation, useQueryClient } from "@tanstack/react-query";
import Link from "next/link";
import { useRouter } from "next/navigation";
import { useState } from "react";

import { ErrorBox } from "@/components/ui";
import { api, unwrap } from "@/lib/api";

export function AuthForm({ mode }: { mode: "connexion" | "inscription" }) {
  const router = useRouter();
  const queryClient = useQueryClient();
  const [email, setEmail] = useState("");
  const [password, setPassword] = useState("");
  const isLogin = mode === "connexion";

  const submit = useMutation({
    mutationFn: async () => {
      const body = { email, password };
      return unwrap(
        isLogin ? await api.POST("/auth/login", { body }) : await api.POST("/auth/register", { body }),
      );
    },
    onSuccess: (me) => {
      queryClient.clear();
      router.push(isLogin || me.steam_id ? "/" : "/profil");
    },
  });

  return (
    <div className="mx-auto mt-10 max-w-sm">
      <h1 className="mb-6 text-2xl font-semibold">{isLogin ? "Connexion" : "Créer un compte"}</h1>
      <form
        className="space-y-4"
        onSubmit={(event) => {
          event.preventDefault();
          submit.mutate();
        }}
      >
        <label className="block">
          <span className="text-sm text-muted">Email</span>
          <input
            type="email"
            required
            autoComplete="email"
            value={email}
            onChange={(e) => setEmail(e.target.value)}
            className="mt-1 w-full rounded-lg border border-border bg-surface px-3 py-2"
          />
        </label>
        <label className="block">
          <span className="text-sm text-muted">Mot de passe {isLogin ? "" : "(8 caractères minimum)"}</span>
          <input
            type="password"
            required
            minLength={8}
            autoComplete={isLogin ? "current-password" : "new-password"}
            value={password}
            onChange={(e) => setPassword(e.target.value)}
            className="mt-1 w-full rounded-lg border border-border bg-surface px-3 py-2"
          />
        </label>
        {submit.isError && <ErrorBox error={submit.error} />}
        <button
          type="submit"
          disabled={submit.isPending}
          className="w-full rounded-lg bg-accent px-3 py-2 font-medium text-white disabled:opacity-60"
        >
          {submit.isPending ? "…" : isLogin ? "Se connecter" : "Créer mon compte"}
        </button>
      </form>
      <p className="mt-6 text-center text-sm text-muted">
        {isLogin ? (
          <>Pas encore de compte ? <Link href="/inscription" className="text-accent">Créer un compte</Link></>
        ) : (
          <>Déjà un compte ? <Link href="/connexion" className="text-accent">Se connecter</Link></>
        )}
      </p>
    </div>
  );
}
