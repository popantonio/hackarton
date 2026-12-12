# AI, Please! web

The Angular app for the fan-facing pages of AI, Please! See the repository [README](../README.md#run-the-frontend) to run it with the backend.

| Route | Page |
| --- | --- |
| `/c/:slug` | Public campaign page: the offer, expected price, progress, deadline and outcome, plus the free reservation form |
| `/verify?token=` | Opened from the verification email. The fan confirms their reservation with a button. |
| `/dev/inbox` | Development only: verification emails the backend captured locally |

```sh
npm start                    # dev server on http://localhost:4200, proxies /api to port 8000
npm test -- --watch=false    # unit tests (Vitest)
npm run build                # production build in dist/
```
