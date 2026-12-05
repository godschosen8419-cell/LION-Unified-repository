# BERGAN application authentication

All routes under `/api/*` require a bearer token. The root, `/health`, and API documentation routes remain public for Render health checks and developer discovery; they do not expose operational data.

## Configure Render

1. Open the [BERGAN Render service](https://dashboard.render.com/web/srv-dc82m1t9el5s739ksjs0).
2. Open **Environment**.
3. Add `BERGAN_API_TOKEN` with a cryptographically random value of at least 32 characters (use 32 random bytes / 64 hexadecimal characters).
4. Save changes and allow Render to redeploy.
5. Never paste the token into chat, GitHub, source code, Android BuildConfig, or a public issue.

If the variable is absent or shorter than 32 characters, BERGAN fails closed: API requests return 503. Requests with a missing or incorrect bearer token return 401. The health route remains available.

## Android client

The native Kotlin client must send:

```http
Authorization: Bearer <token>
```

Do not hardcode the token in the APK or commit it. For this single-owner first rollout, enter it once through a protected setup flow and store it using Android Keystore-backed encrypted storage. Do not log it. If the token is rotated, update Render and the app's protected local setting together.

## Important limitation

This is a shared application bearer credential suitable as a first private-use gate. It is not per-device identity, user login, or proof of device integrity. Before multi-user distribution, replace it with per-device enrollment/rotation and revocation (or a proper identity provider). Keep Render network access private where supported; application authentication is still required even when network restrictions are enabled.
