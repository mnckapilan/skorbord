# Skorbord web

Mobile-only React PWA for the Skorbord team game. Vite + React + TypeScript (strict), Tailwind v4,
shadcn/ui with [neobrutalism.dev](https://neobrutalism.dev) components (Base UI), React Router,
TanStack Query, `vite-plugin-pwa`.

## Commands

Requires Node >= 22 and pnpm.

| Command                             | What it does                                   |
| ----------------------------------- | ---------------------------------------------- |
| `pnpm install`                      | Install dependencies                           |
| `pnpm dev`                          | Dev server on http://localhost:5173            |
| `pnpm build`                        | Typecheck, then build to `dist/`               |
| `pnpm preview`                      | Serve the production build                     |
| `pnpm lint` / `pnpm format[:check]` | ESLint / Prettier                              |
| `pnpm typecheck`                    | `tsc -b`                                       |
| `pnpm test` / `pnpm test:watch`     | Vitest (jsdom, Testing Library)                |
| `pnpm gen:api`                      | Regenerate `src/lib/api-types.ts` (see below)  |
| `pnpm gen:icons`                    | Regenerate PWA icons in `public/` (uses sharp) |

## Backend proxy

`vite.config.ts` proxies `/api` and `/photos` to the FastAPI backend at `$API_URL` (default
`http://127.0.0.1:8000`), so the app always uses relative URLs. `make dev-web API_PORT=...` sets it. In production FastAPI serves `dist/` itself. The service worker
precaches the app shell only; `/api` and `/photos` are excluded from navigation fallback and are
never runtime-cached.

## Add a neobrutalism component

```sh
pnpm dlx shadcn@latest add https://neobrutalism.dev/r/<name>.json
```

Files land in `src/components/ui/`. Our vendored copies are tuned for mobile (3px borders, press
effect on `:active`, bigger button sizes) — re-check those after `--overwrite`. Note that
neobrutalism has no `sonner`; its toast is `toast` (`<Toaster>` + `toast.add(...)`).

## Regenerate API types

Preferred, with no server needed (from the repo root): `make api-types`. CI fails if the
committed file is stale. Or, with the backend running:

```sh
pnpm gen:api
# or against another server
OPENAPI_URL=https://example.com/openapi.json pnpm gen:api
```
