# Hackarton web

The Angular app for Hackarton's fan-facing pages. See the repository [README](../README.md#run-the-frontend) to run it with the backend.

| Route | Page |
| --- | --- |
| `/c/:slug` | Public campaign page: the offer, expected price, progress, deadline and outcome, plus the free reservation form |

```sh
npm start                    # dev server on http://localhost:4200, proxies /api to port 8000
npm test -- --watch=false    # unit tests (Vitest)
npm run build                # production build in dist/
```
