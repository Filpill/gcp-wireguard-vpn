# SSO portal: sign-in setup

The config portal (Cloud Run behind Identity-Aware Proxy) uses Google sign-in. Because the GCP
project isn't in a Google Cloud organisation, IAP can't use a Google-managed OAuth client. You have to
create your own OAuth client once and give Terraform its ID and secret.

Until this is done, the portal URL returns `Empty Google Account OAuth client ID(s)/secret(s)` and
nobody can sign in. Nothing is exposed in the meantime.

## How the pieces fit

| Piece | Where | Managed by |
|---|---|---|
| OAuth consent screen (branding + audience) | Cloud Console → Google Auth Platform | You (manual, once) |
| OAuth client ID | `terraform/terraform.tfvars` → `iap_oauth_client_id` | You |
| OAuth client secret | Secret Manager: `wg-portal-oauth-client-secret` | Terraform creates the secret, you add the value |
| IAP OAuth settings on the portal | `google_iap_settings.portal` | Terraform |
| Who may sign in | `owner` emails in `terraform/clients.json` | Terraform (`roles/iap.httpsResourceAccessor`) |

## Prerequisites

- Owner (or equivalent) on project `experiment-476518`.
- `gcloud` logged in to that project.
- The main stack applied at least once, so the portal and the empty secret
  `wg-portal-oauth-client-secret` exist. Leave `iap_oauth_client_id` unset for that first apply.

## 1. Configure the consent screen

1. Open **Branding**: <https://console.cloud.google.com/auth/branding?project=experiment-476518>
   (if prompted, click **Get started**).
2. Set an **App name** (e.g. `VPN portal`) and a **User support email**, then save.
3. Open **Audience**: <https://console.cloud.google.com/auth/audience?project=experiment-476518>
   and make sure **User type** is **External**.
4. Choose who can get through Google's sign-in screen:
   - **Publish app** (recommended): anyone with a Google account can complete sign-in, but IAP still
     only lets in the `owner` emails from `clients.json`. The portal only asks for basic profile/email
     scopes, so Google doesn't require app verification.
   - **Stay in Testing**: add every user under **Test users** (max 100). Anyone not on the list is
     blocked by Google before reaching IAP, so you have to maintain this list as well as `clients.json`.

## 2. Create the OAuth client

1. Open **Clients → Create client**:
   <https://console.cloud.google.com/auth/clients/create?project=experiment-476518>
2. **Application type:** Web application. **Name:** `wg-portal-iap`.
3. Click **Create**, then copy the **Client ID** and **Client secret** (`GOCSPX-...`).
4. Open the client again and under **Authorised redirect URIs** add:

   ```
   https://iap.googleapis.com/v1/oauth/clientIds/<CLIENT_ID>:handleRedirect
   ```

   with `<CLIENT_ID>` replaced by the full client ID, then save.

## 3. Store the client secret

Add the secret as a version of `wg-portal-oauth-client-secret`. This reads it from the terminal without
echoing, so it stays out of your shell history:

```bash
read -rs SECRET && printf %s "$SECRET" | gcloud secrets versions add wg-portal-oauth-client-secret \
  --project experiment-476518 --data-file=- && unset SECRET
```

Paste the secret and press Enter. Or, in the Console: **Secret Manager → wg-portal-oauth-client-secret
→ New version**.

## 4. Set the client ID and apply

```bash
cp terraform/terraform.tfvars.example terraform/terraform.tfvars   # if you don't have one yet
# set iap_oauth_client_id = "<CLIENT_ID>" in terraform/terraform.tfvars
terraform -chdir=terraform apply
```

Terraform reads the latest secret version and configures IAP on the portal. Applying with
`iap_oauth_client_id` set but no secret version fails, so do step 3 first.

## 5. Verify

```bash
terraform -chdir=terraform output portal_url
```

- Open the URL in a private window. You should be sent to Google sign-in.
- Sign in as an `owner` from `clients.json`. You should see only that person's devices.
- Sign in as any other account. IAP should show "You don't have access".

## Rotating the client secret

1. Under the OAuth client in the Console, add a new secret.
2. Add it as a new secret version (step 3).
3. Run `terraform -chdir=terraform apply`.
4. Delete the old secret on the OAuth client. Optionally disable the old Secret Manager version:
   `gcloud secrets versions list wg-portal-oauth-client-secret --project experiment-476518`.

## Security notes

- Terraform has no write-only option for this field, so the secret is also stored in Terraform state.
  The state bucket is private and versioned. Treat read access to it as access to the secret.
- The portal verifies the IAP-signed JWT itself. A request that skips IAP or forges the
  `x-goog-authenticated-user-email` header gets a 401.
- `@gmail.com` and `@googlemail.com` addresses are treated as the same account.

## Troubleshooting

| Symptom | Cause / fix |
|---|---|
| `Empty Google Account OAuth client ID(s)/secret(s)` | `iap_oauth_client_id` not set, or not applied yet. |
| `Error 400: redirect_uri_mismatch` | Redirect URI missing or wrong on the OAuth client (step 2.4). |
| `Access blocked: … has not completed the Google verification process` | App is in Testing and the user isn't a test user. Add them, or publish the app. |
| IAP "You don't have access" for a real owner | Their email in `clients.json` doesn't match the Google account they signed in with, or apply hasn't run since they were added. IAM changes can take a few minutes. |
| Portal says "No devices are registered to …" | Signed in with a different account than the `owner` email. |
| Device shows "Config not generated yet" | The VM hasn't uploaded it. Re-run `terraform -chdir=terraform apply`, or check `sudo journalctl -u google-startup-scripts` on the VM. |
| Apply fails reading `wg-portal-oauth-client-secret` | The secret has no version yet. Do step 3. |
