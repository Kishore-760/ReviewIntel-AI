# Authorized review collection

Creating an analysis saves its scope; it does not fetch reviews automatically. Open the saved analysis and choose **Collect reviews**. Collection runs in the API background process, and the page refreshes source status while it runs. Sources without usable IDs, credentials, permissions, or matching reviews are reported separately. A failed source does not create sample reviews or prevent the others from being reported.

The browser never receives provider credentials. Add credentials only to the backend service's private environment in Render (or the backend `.env` for local development). Do not commit credentials or paste them into chat. Per-analysis source IDs are stored with that analysis and are not API credentials.

## Supported sources

| Source | Access used | Per-analysis identifier | Important limitations |
|---|---|---|---|
| Google Play | Official Android Publisher `reviews.list` API with a Google service account authorized for the app in Play Console | Package name, for example `com.example.app` | Returns at most the newest 100 available reviews in this request. Google restricts access to apps the account can manage. |
| Apple App Store | App Store Connect API customer reviews endpoint, authenticated with an App Store Connect API key | Numeric App Store app ID | Requires an API key with access to the app and the appropriate App Store Connect role. At most 100 records are retained per run. |
| Reddit | Reddit OAuth API search using an authorized user's refresh token | None; search uses the company/product name | Imports matching public submission title/body text, not star ratings. App approval, OAuth scopes, and Reddit's API policy/limits apply. |
| YouTube | YouTube Data API search and comment-thread endpoints | Up to five video IDs or a channel ID (both optional when the API key is configured) | Imports actual public top-level comments, not star ratings. Name search may return videos that mention the subject rather than official product-review videos. Comments may be disabled or inaccessible. |
| Trustpilot | Trustpilot Business Unit Reviews API | Trustpilot business unit ID | Requires eligible Trustpilot API access. Availability and quotas depend on the Trustpilot account and API plan. |
| Authorized review provider | Operator-configured HTTPS JSON API | Provider-specific entity ID | Requires an existing provider contract and the response format below; ReviewIntel does not scrape review websites. |
| CSV upload | User-supplied file | None | Available without provider credentials. CSV validation, date filtering, attribution, and duplicate handling are described in [the backend README](../backend/README.md). |

Collection currently requests a bounded recent sample (up to 100 saved reviews per source per run). Where a provider returns only its newest page, choosing an older analysis period does not make the provider return older pages; dates are filtered locally and the result may be empty or incomplete. Ratings are saved only if the source supplies a rating. Reddit posts and YouTube comments do not receive fabricated ratings.

## Backend environment variables

Set these only for the API service. All values are optional until that source is selected.

| Variable | Required for |
|---|---|
| `GOOGLE_PLAY_SERVICE_ACCOUNT_JSON` | Google Play; paste the service-account JSON in the private Render environment. |
| `GOOGLE_PLAY_PACKAGE_NAME` | Optional Google Play default package name; a package name entered in the analysis takes precedence. |
| `APPLE_ISSUER_ID`, `APPLE_KEY_ID`, `APPLE_PRIVATE_KEY` | App Store Connect. `APPLE_PRIVATE_KEY` is the `.p8` private key; literal `\n` sequences are converted to newlines. |
| `REDDIT_CLIENT_ID`, `REDDIT_CLIENT_SECRET`, `REDDIT_REFRESH_TOKEN` | Reddit OAuth. The refresh token must belong to a user who authorized the registered app for read access. |
| `REDDIT_USER_AGENT` | Reddit request identification; use a descriptive application/version/contact string that follows Reddit's API rules. |
| `YOUTUBE_API_KEY` | YouTube Data API v3. Restrict the key to the YouTube Data API in Google Cloud. |
| `TRUSTPILOT_API_KEY` | Trustpilot, if the account has API access. |
| `TRUSTPILOT_API_BASE_URL` | Optional Trustpilot API base URL; defaults to `https://api.trustpilot.com/v1`. |
| `REVIEW_PROVIDER_BASE_URL`, `REVIEW_PROVIDER_API_KEY` | The operator's authorized review provider. The URL must use HTTPS. |

The analysis form accepts source-specific identifiers when the corresponding source is selected:

- Google Play package name (can instead be set as a server default).
- Numeric Apple App Store app ID (can instead be set as a server default using `APPLE_APP_ID`).
- Up to five YouTube video IDs, or a YouTube channel ID. If neither is entered, the API searches by the analysis subject name.
- Trustpilot business unit ID.
- Authorized provider entity ID.

App IDs and provider credentials are different: enter only public source IDs in the analysis form; keep private keys, refresh tokens, and API keys in the API service environment.

## Authorized-provider response contract

For a provider other than the built-in sources, `REVIEW_PROVIDER_BASE_URL` is the HTTPS API base URL. ReviewIntel requests `GET {base_url}/reviews` with query parameters `entity_id`, `query`, `limit` (100), and optional ISO `since`/`until` dates. It sends `Authorization: Bearer {REVIEW_PROVIDER_API_KEY}` and does not follow redirects.

The JSON response must contain a `reviews` array. Each entry can contain:

```json
{
  "id": "provider-review-id",
  "text": "The review text returned by the authorized provider",
  "rating": 4,
  "date": "2026-03-01T10:00:00Z",
  "product_version": "2.1",
  "url": "https://provider.example/reviews/provider-review-id"
}
```

Only records with non-empty `text` are stored. Ratings outside 1–5 or non-numeric ratings are omitted. ReviewIntel does not infer a rating or rewrite the supplied review text. Ensure your provider agreement permits this use and retention.

## Collection statuses and data handling

- `collecting`: source request is in progress.
- `collected`: one or more reviews are stored; the count is source-scoped.
- `no_reviews`: the provider returned no reviews matching the requested date period.
- `not_configured`: a credential, permission, or source ID is missing or invalid.
- `unavailable`: the provider denied access or returned an HTTP error.
- `failed`: a response could not be processed; inspect API logs and provider configuration.

Each saved record retains source attribution, source review ID when available, the provider's text, rating/date/version when supplied, source URL when available, and `collected` provenance. Duplicate reviews are skipped using a source-scoped external ID or normalized-text fingerprint. Provider response text and credential values are not included in error messages.

Collection is currently an in-process background task with a 15-second per-request timeout and bounded result counts; it is not durable across service restarts. On the free Render plan the SQLite database is temporary, so stored reviews can disappear after a restart or redeploy. Do not rely on this demo for important or sensitive review data.

## Official API references

- [Google Android Publisher reviews.list](https://developers.google.com/android-publisher/api-ref/rest/v3/reviews/list)
- [App Store Connect customer reviews](https://developer.apple.com/documentation/appstoreconnectapi/get-v1-apps-_id_-customerreviews)
- [App Store Connect JWT token generation](https://developer.apple.com/documentation/appstoreconnectapi/generating-tokens-for-api-requests)
- [Reddit API documentation](https://www.reddit.com/dev/api/)
- [YouTube commentThreads.list](https://developers.google.com/youtube/data/reference/rest/v3/commentThreads/list)
- [YouTube search.list](https://developers.google.com/youtube/data/reference/rest/v3/search/list)
- [Trustpilot developer portal](https://developers.trustpilot.com/)
