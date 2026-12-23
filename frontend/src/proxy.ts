import { type NextRequest, NextResponse } from "next/server";

// Lu à chaque requête : l'adresse interne de l'API n'est pas figée au build.
const API_URL = process.env.API_INTERNAL_URL ?? "http://localhost:8000";
const PUBLIC_PAGES = ["/connexion", "/inscription"];
const SESSION_COOKIE = "cs_session";

/** L'origine reste celle de l'API : un chemin comme « //autre.site » ne peut pas changer d'hôte. */
function apiUrl(path: string, search: string): URL {
  const url = new URL(API_URL);
  url.pathname = path;
  url.search = search;
  return url;
}

export function proxy(request: NextRequest) {
  const { pathname, search } = request.nextUrl;

  // Relais vers l'API : même origine pour le navigateur, donc ni CORS ni cookie tiers.
  if (pathname.startsWith("/api/")) {
    return NextResponse.rewrite(apiUrl(pathname.slice("/api".length), search));
  }

  // Vérification optimiste : l'API reste seule juge de la validité de la session.
  const hasSession = request.cookies.has(SESSION_COOKIE);
  if (!hasSession && !PUBLIC_PAGES.includes(pathname)) {
    return NextResponse.redirect(new URL("/connexion", request.url));
  }
  return NextResponse.next();
}

export const config = {
  matcher: ["/((?!_next/static|_next/image|favicon.ico|robots.txt).*)"],
};
