"use client";

import { useMutation, useQueryClient } from "@tanstack/react-query";

import { api, ensureOk } from "@/lib/api";

export function FollowButton({ skinId, followed }: { skinId: number; followed: boolean }) {
  const queryClient = useQueryClient();
  const toggle = useMutation({
    mutationFn: async () => {
      const params = { params: { path: { skin_id: skinId } } };
      ensureOk(followed ? await api.DELETE("/suivis/{skin_id}", params) : await api.PUT("/suivis/{skin_id}", params));
    },
    onSuccess: () => queryClient.invalidateQueries(),
  });

  return (
    <button
      type="button"
      onClick={() => toggle.mutate()}
      disabled={toggle.isPending}
      title={toggle.error ? toggle.error.message : undefined}
      className={`shrink-0 rounded-md px-3 py-1 text-sm disabled:opacity-50 ${
        followed ? "border border-border text-muted hover:text-foreground" : "bg-accent text-white"
      }`}
    >
      {followed ? "Ne plus suivre" : "Suivre"}
    </button>
  );
}
