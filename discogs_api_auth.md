# Discogs API — Authentication

Base URL: `https://api.discogs.com`  
**All requests must be made over HTTPS.**

---

## Authentication Methods at a Glance

| Credentials in Request | Rate Limit | Image URLs | Authenticated as User |
|------------------------|------------|------------|-----------------------|
| None | 🐢 Low (25 req/min) | ❌ | ❌ |
| Consumer key + secret | 🐰 High (60 req/min) | ✅ | ❌ |
| OAuth 1.0a access token + secret | 🐰 High | ✅ | ✅ Any user |
| Personal access token | 🐰 High | ✅ | ✅ Token holder only |

**Key takeaways:**
- Key/secret alone gets you image URLs and higher rate limits, but does **not** identify you as a user — no access to orders, private inventory, private collections.
- A **personal access token** or **OAuth** is required for any user-specific resources.

---

## Option 1 — Discogs Auth (Simpler, Recommended for Personal Use)

Best if you're not building a multi-user app. Send credentials via query string or Authorization header.

### Via Query String

```bash
# Key + secret
curl "https://api.discogs.com/database/search?q=Nirvana&key=foo123&secret=bar456"

# Personal access token
curl "https://api.discogs.com/database/search?q=Nirvana&token=abcxyz123456"
```

### Via Authorization Header (preferred)

```bash
# Key + secret
curl "https://api.discogs.com/database/search?q=Nirvana" \
  -H "Authorization: Discogs key=foo123, secret=bar456"

# Personal access token
curl "https://api.discogs.com/database/search?q=Nirvana" \
  -H "Authorization: Discogs token=abcxyz123456"
```

**Get your personal access token:** [discogs.com/settings/developers](https://www.discogs.com/settings/developers)

---

## Option 2 — OAuth 1.0a (For Multi-User Apps)

OAuth allows users to grant your app access to their Discogs data without sharing their password. Use an OAuth library to simplify the flow — generating these headers manually is error-prone.

**Register your app:** [discogs.com/settings/developers](https://www.discogs.com/settings/developers) (one registration per app; never share your consumer secret).

---

### Step 1 — Obtain Consumer Key & Secret

Register your application at the developer settings page to receive a `consumer_key` and `consumer_secret`.

---

### Step 2 — Request a Request Token

```
GET https://api.discogs.com/oauth/request_token
```

**Required headers:**

```
Content-Type: application/x-www-form-urlencoded
User-Agent: YourAppName/1.0
Authorization: OAuth oauth_consumer_key="your_consumer_key",
               oauth_nonce="random_string_or_timestamp",
               oauth_signature="your_consumer_secret&",
               oauth_signature_method="PLAINTEXT",
               oauth_timestamp="current_timestamp",
               oauth_callback="your_callback_url"
```

**Signature method note:** Use `PLAINTEXT` (set `oauth_signature` to `your_consumer_secret&`). Simpler and equally secure over HTTPS vs. HMAC-SHA1.

**Successful response returns:**
- `oauth_token` — the request token
- `oauth_token_secret` — the request token secret
- `oauth_callback_confirmed` — confirmation flag

**Responses:** `200` success · `400` invalid OAuth request

---

### Step 3 — Redirect User to Authorize

```
https://discogs.com/oauth/authorize?oauth_token=<oauth_token_from_step_2>
```

The user is shown an authorization page. If they approve, they receive a **verifier key**. If your app has a callback URL registered, the user is redirected there and you can capture the verifier automatically.

---

### Step 4 — Exchange for Access Token

```
POST https://api.discogs.com/oauth/access_token
```

**Required headers:**

```
Content-Type: application/x-www-form-urlencoded
User-Agent: YourAppName/1.0
Authorization: OAuth oauth_consumer_key="your_consumer_key",
               oauth_nonce="random_string_or_timestamp",
               oauth_token="oauth_token_from_step_2",
               oauth_signature="your_consumer_secret&",
               oauth_signature_method="PLAINTEXT",
               oauth_timestamp="current_timestamp",
               oauth_verifier="users_verifier"
```

⚠️ **The request token and verifier expire after 15 minutes.** If expired, restart from Step 2.

**Successful response returns:**
- `oauth_token` — the access token (store this)
- `oauth_token_secret` — the access token secret (store this)

**These tokens do not expire** unless the user revokes access. Store them in persistent storage — you'll attach them to every subsequent authenticated request.

**Responses:** `200` success · `400` bad request / expired verifier

---

### Step 5 — Make Authenticated Requests

Attach `oauth_token` and `oauth_token_secret` to every request that requires authentication.

**Verify your setup with the identity endpoint:**

```bash
GET https://api.discogs.com/oauth/identity
```

A successful response returns information about the currently authenticated user.

---

## OAuth Endpoints Summary

| Endpoint | Method | Purpose |
|----------|--------|---------|
| `/oauth/request_token` | GET | Generate a request token (Step 2) |
| `/oauth/access_token` | POST | Exchange verifier for access token (Step 4) |
| `/oauth/identity` | GET | Verify authentication / get current user info |

---

## Quick Reference — Which Auth Do I Need?

| Task | Auth Required |
|------|--------------|
| Search database, browse releases/artists/labels | Key + secret (or token) |
| Fetch image URLs | Key + secret (or token) |
| View marketplace stats, community ratings | Key + secret (or token) |
| View/edit your own orders, wantlist, collection | Personal token or OAuth |
| View private inventory fields | Personal token or OAuth |
| Post/edit listings | Personal token or OAuth |
| Rate a release | Personal token or OAuth |
