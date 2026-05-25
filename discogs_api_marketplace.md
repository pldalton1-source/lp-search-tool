# Discogs API — Marketplace

Reference for the Discogs Marketplace API endpoints. Base URL: `https://api.discogs.com`

---

## Inventory

### Get Seller Inventory
`GET /users/{username}/inventory`

Returns listings in a user's inventory. Supports [Pagination](https://www.discogs.com/developers/#page:home,header:home-pagination).

- Unauthenticated: only `For Sale` items visible.
- Authenticated as owner: adds `weight`, `format_quantity`, `external_id`, `location`, `quantity` fields. Also includes `in_cart` boolean per listing. Note: NearMint users see `quantity: 1` for all items regardless of actual count.

| Parameter | Type | Required | Description |
|-----------|------|----------|-------------|
| `username` | string | ✅ | The seller's Discogs username |
| `status` | string | ☐ | Filter by status (e.g. `for sale`) |
| `sort` | string | ☐ | Sort by: `listed` `price` `item` `artist` `label` `catno` `audio` `status`* `location`* |
| `sort_order` | string | ☐ | `asc` or `desc` |

*Authenticated as owner only.

**Responses:** `200` success · `404` not found · `422` unprocessable

---

## Listings

### Get a Listing
`GET /marketplace/listings/{listing_id}`

View data associated with a single listing. Authenticated owners see additional fields (`weight`, `format_quantity`, `external_id`, `location`, `quantity`). Authenticated users see `in_cart`.

| Parameter | Type | Required | Description |
|-----------|------|----------|-------------|
| `listing_id` | number | ✅ | The listing ID (e.g. `172723812`) |
| `curr_abbr` | string | ☐ | Currency: `USD` `GBP` `EUR` `CAD` `AUD` `JPY` `CHF` `MXN` `BRL` `NZD` `SEK` `ZAR` |

**Responses:** `200` success · `404` not found

---

### Edit a Listing
`POST /marketplace/listings/{listing_id}`

Edit data associated with a listing. Authentication as listing owner required. Only editable if status is `For Sale`, `Draft`, or `Expired` — otherwise must delete. To re-list a Sold item, create a new listing.

| Parameter | Type | Required | Description |
|-----------|------|----------|-------------|
| `listing_id` | number | ✅ | The listing ID |
| `release_id` | number | ✅ | The release ID |
| `condition` | string | ✅ | `Mint (M)` `Near Mint (NM or M-)` `Very Good Plus (VG+)` `Very Good (VG)` `Good Plus (G+)` `Good (G)` `Fair (F)` `Poor (P)` |
| `sleeve_condition` | string | ☐ | Same options as condition, plus `Generic` `Not Graded` `No Cover` |
| `price` | number | ✅ | Price in seller's currency |
| `comments` | string | ☐ | Public remarks displayed to buyers |
| `allow_offers` | boolean | ☐ | Allow buyer offers. Default: `false` |
| `status` | string | ✅ | `For Sale` or `Draft` |
| `external_id` | string | ☐ | Private seller reference ("Private Comments" on site) |
| `location` | string | ☐ | Physical storage location (private, seller-only) |
| `weight` | number | ☐ | Weight in grams for shipping calc. Use `auto` to estimate. |
| `format_quantity` | number | ☐ | "Counts As" value for shipping calc. Use `auto` to estimate. |

**Responses:** `204` success (no content)

---

### Delete a Listing
`DELETE /marketplace/listings/{listing_id}`

Permanently remove a listing. Authentication as listing owner required.

| Parameter | Type | Required | Description |
|-----------|------|----------|-------------|
| `listing_id` | number | ✅ | The listing ID |

**Responses:** `204` success (no content)

---

### Create a New Listing
`POST /marketplace/listings`

Create a Marketplace listing. Authentication required — listing added to authenticated user's inventory.

| Parameter | Type | Required | Description |
|-----------|------|----------|-------------|
| `release_id` | number | ✅ | The release ID |
| `condition` | string | ✅ | Record condition (see Edit Listing for options) |
| `sleeve_condition` | string | ☐ | Sleeve condition (see Edit Listing for options) |
| `price` | number | ✅ | Price in seller's currency |
| `comments` | string | ☐ | Public remarks |
| `allow_offers` | boolean | ☐ | Default: `false` |
| `status` | string | ✅ | `For Sale` or `Draft`. Default: `For Sale` |
| `external_id` | string | ☐ | Private seller reference |
| `location` | string | ☐ | Storage location (private) |
| `weight` | number | ☐ | Grams, or `auto` |
| `format_quantity` | number | ☐ | Shipping count, or `auto` |

**Responses:** `201` created · `403` forbidden

---

## Orders

### Get an Order
`GET /marketplace/orders/{order_id}`

View data for a single order. Authentication as seller required.

| Parameter | Type | Required |
|-----------|------|----------|
| `order_id` | number | ✅ (e.g. `1-1`) |

**Responses:** `200` success · `401` unauthorized

---

### Edit an Order
`POST /marketplace/orders/{order_id}`

Edit order data. Authentication as seller required. Response includes `next_status` array of valid next statuses — use this to build status-change UI. Status changes auto-message the buyer: *"Seller changed status from X to Y."* For custom messages alongside status changes, use [Add Order Message](#add-order-message) instead.

Changing `shipping` invoices the buyer and sets status to `Invoice Sent` — cannot be set in the same request as a status change.

| Parameter | Type | Required | Description |
|-----------|------|----------|-------------|
| `order_id` | number | ✅ | The order ID |
| `status` | string | ☐ | Must be in `next_status` list. Options: `New Order` `Buyer Contacted` `Invoice Sent` `Payment Pending` `Payment Received` `In Progress` `Shipped` `Refund Sent` `Cancelled (Non-Paying Buyer)` `Cancelled (Item Unavailable)` `Cancelled (Per Buyer's Request)` |
| `shipping` | number | ☐ | Shipping amount — triggers invoice to buyer |
| `tracking` | object | ☐ | `{ number: string (required), carrier: string (optional) }`. Carriers: `UPS` `USPS` `DHL` `Deutsche Post` `La Poste` `Royal Mail` `PostNL` `DHL Germany` `Other` |

**Responses:** `200` success · `400` bad request · `403` forbidden

---

### List Orders
`GET /marketplace/orders`

Returns authenticated user's orders. Supports [Pagination](https://www.discogs.com/developers/#page:home,header:home-pagination).

| Parameter | Type | Description |
|-----------|------|-------------|
| `status` | string | Filter by status: `All` `New Order` `Buyer Contacted` `Invoice Sent` `Payment Pending` `Payment Received` `In Progress` `Shipped` `Merged` `Order Changed` `Refund Sent` `Cancelled` `Cancelled (Non-Paying Buyer)` `Cancelled (Item Unavailable)` `Cancelled (Per Buyer's Request)` `Cancelled (Refund Received)` |
| `created_after` | string | ISO 8601 timestamp |
| `created_before` | string | ISO 8601 timestamp |
| `archived` | boolean | `true` or `false`; omit for both |
| `sort` | string | `id` `buyer` `created` `status` `last_activity` |
| `sort_order` | string | `asc` or `desc` |

**Responses:** `200` success

---

### List Order Messages
`GET /marketplace/orders/{order_id}/messages`

Returns order messages, most recent first. Supports Pagination. Authentication as seller required.

| Parameter | Type | Required |
|-----------|------|----------|
| `order_id` | string | ✅ |

**Responses:** `200` success

---

### Add Order Message
`POST /marketplace/orders/{order_id}/messages`

Add a message to an order. Can simultaneously change order status — message will be prepended with status change notice. At least one of `message` or `status` must be present.

| Parameter | Type | Required | Description |
|-----------|------|----------|-------------|
| `order_id` | string | ✅ | The order ID |
| `message` | string | ☐ | Message text |
| `status` | string | ☐ | New order status |

**Responses:** `201` created · `403` forbidden

---

## Fees & Pricing

### Calculate Fee
`GET /marketplace/fee/{price}`

Calculate the Discogs Marketplace fee for a given price (USD).

| Parameter | Type | Description |
|-----------|------|-------------|
| `price` | number | Price to calculate fee from |

**Responses:** `200` success

---

### Calculate Fee with Currency
`GET /marketplace/fee/{price}/{currency}`

Same as above but with explicit currency.

| Parameter | Type | Description |
|-----------|------|-------------|
| `price` | number | Price to calculate fee from |
| `currency` | string | Default: `USD`. Options: `USD` `GBP` `EUR` `CAD` `AUD` `JPY` `CHF` `MXN` `BRL` `NZD` `SEK` `ZAR` |

**Responses:** `200` success

---

### Price Suggestions
`GET /marketplace/price_suggestions/{release_id}`

Retrieve suggested prices for a release. Returns empty object if none available. Authentication required (seller settings must be filled out). Prices in seller's currency.

| Parameter | Type | Required |
|-----------|------|----------|
| `release_id` | number | ✅ |

**Responses:** `200` success

---

### Release Statistics
`GET /marketplace/stats/{release_id}`

Marketplace stats for a release: items for sale, lowest price, blocked status.

- Unauthenticated: prices in USD (unless `curr_abbr` specified).
- Authenticated: prices in user's buyer currency (configurable in buyer settings).
- Releases with no listings or blocked releases return `null` for `lowest_price` and `num_for_sale`.

| Parameter | Type | Required | Description |
|-----------|------|----------|-------------|
| `release_id` | number | ✅ | The release ID |
| `curr_abbr` | string | ☐ | Currency override (see options above) |

**Responses:** `200` success

---

*Authentication note: Discogs uses OAuth. See [Authentication docs](https://www.discogs.com/developers/#page:authentication) for setup.*
