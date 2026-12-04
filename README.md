# MONTER Key System v1

Standalone MONTER key panel with:
- 4-step link-gate page
- One-time session claim
- 24-hour generated MONTER keys
- Basic-auth admin endpoints
- Key verification endpoint
- SQLite persistence

## Important limitation
This project creates and verifies **MONTER keys only**. It does not integrate with Dracula and cannot make Dracula accept these keys. Dracula must be legitimately configured by its owner/developer to trust this API. Do not modify or bypass a third-party app's authentication protections.

## Deploy
1. Upload this folder to a Node.js host (Node 20+).
2. Copy `.env.example` to `.env`.
3. Set a strong `ADMIN_PASSWORD` and random `SESSION_SECRET`.
4. Set `BASE_URL` to your deployment URL.
5. Fill `GATE_URL_1` through `GATE_URL_4` with your legitimate link destinations.
6. Run `npm install` then `npm start`.
7. Open `/` for the public key page.

For a host with a persistent disk, keep `monter.sqlite` on that disk.

## Admin
The admin API uses HTTP Basic Authentication. Use your `ADMIN_USER` and `ADMIN_PASSWORD`.

- `GET /api/admin/keys` — list latest 300 keys
- `POST /api/admin/keys` JSON `{"note":"manual issue"}` — create a key
- `POST /api/admin/keys/:id/revoke` — revoke a key

Example:
```bash
curl -u admin:YOUR_PASSWORD https://your-domain/api/admin/keys
curl -u admin:YOUR_PASSWORD -H 'Content-Type: application/json' -d '{"note":"test"}' https://your-domain/api/admin/keys
```

## Verify a MONTER key
`POST /api/keys/verify` JSON:
```json
{"key":"MONTER-ABCD1234-1234ABCD"}
```
Response:
```json
{"valid":true,"expiresAt":1790000000000,"reason":"valid"}
```

## Link gate production note
The included gate records a user's return and button confirmation after opening each destination. This is only a basic demo and does **not** cryptographically prove completion of an external shortener task. For production, integrate the link provider's authorized signed callback/webhook before issuing keys. Never rely on a client-side click as proof of payment, task completion, or entitlement.
