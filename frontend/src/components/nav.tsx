"use client";

import { useQueryClient } from "@tanstack/react-query";
import Link from "next/link";
import { usePathname, useRouter } from "next/navigation";

import { api } from "@/lib/api";

const LINKS = [
  { href: "/", label: "Dashboard" },
  { href: "/inventaire", label: "Inventaire" },
  { href: "/marche", label: "Marché" },
  { href: "/suivis", label: "Suivis" },
  { href: "/alertes", label: "Alertes" },
  { href: "/etat", label: "État" },
  { href: "/profil", label: "Profil" },
];

export function Nav() {
  const pathname = usePathname();
  const router = useRouter();
  const queryClient = useQueryClient();

  if (pathname === "/connexion" || pathname === "/inscription") {
    return (
      <header className="border-b border-border bg-surface">
        <div className="mx-auto flex h-14 max-w-6xl items-center px-4 font-semibold sm:px-6">
          CS2 Skin Tracker
        </div>
      </header>
    );
  }

  async function logout() {
    await api.POST("/auth/logout");
    queryClient.clear();
    router.push("/connexion");
  }

  return (
    <header className="border-b border-border bg-surface">
      <nav className="mx-auto flex h-14 max-w-6xl items-center gap-1 overflow-x-auto px-4 sm:px-6">
        <span className="mr-4 shrink-0 font-semibold">CS2 Skin Tracker</span>
        {LINKS.map((link) => {
          const active = link.href === "/" ? pathname === "/" : pathname.startsWith(link.href);
          return (
            <Link
              key={link.href}
              href={link.href}
              className={`shrink-0 rounded-md px-3 py-1.5 text-sm ${
                active ? "bg-background font-medium" : "text-muted hover:text-foreground"
              }`}
            >
              {link.label}
            </Link>
          );
        })}
        <button
          type="button"
          onClick={logout}
          className="ml-auto shrink-0 rounded-md px-3 py-1.5 text-sm text-muted hover:text-foreground"
        >
          Déconnexion
        </button>
      </nav>
    </header>
  );
}
