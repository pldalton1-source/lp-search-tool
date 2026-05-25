# Discogs API — Inventory Upload

Reference for bulk inventory management via CSV upload. Base URL: `https://api.discogs.com`

Authentication is required for all endpoints. Currency is pulled from your marketplace settings.

---

## CSV File Structure

All uploads must be a comma-separated CSV with lowercase field names in the first header row.

---

## Add Inventory
`POST /inventory/upload/add`

Upload a CSV to add new listings to your inventory. All listings will be marked **For Sale** immediately.

### Required Fields

| Field | Type | Description |
|-------|------|-------------|
| `release_id` | number | Discogs database Release ID |
| `price` | number | Listing price (in your marketplace currency) |
| `media_condition` | string | Must exactly match a valid condition (see below) |

### Optional Fields

| Field | Type | Description |
|-------|------|-------------|
| `sleeve_condition` | string | Must match a valid sleeve condition (see below) |
| `comments` | string | Public notes displayed to buyers |
| `accept_offer` | string | `Y` or `N` |
| `location` | string | Private free-text field for physical storage location |
| `external_id` | string | Private notes or IDs for your own reference |
| `weight` | integer | Weight in grams. Must be non-negative. |
| `format_quantity` | number | Number of items this listing counts as (for shipping) |

### Example CSV

```csv
release_id,price,media_condition,comments
123,1.50,Mint (M),Comments about this release for sale
456,2.50,Near Mint (NM or M-),More comments
7890,3.50,Good (G),Signed vinyl copy
```

**Responses:** `200` success · `401` unauthorized · `409` conflict · `415` unsupported media type · `422` unprocessable

---

## Change Inventory
`POST /inventory/upload/change`

Upload a CSV to update existing listings. All modified listings will be marked **For Sale** immediately.

### Required Fields

| Field | Type | Description |
|-------|------|-------------|
| `release_id` | number | Discogs database Release ID |

### Optional Fields (at least one required)

| Field | Type | Description |
|-------|------|-------------|
| `price` | number | Updated price |
| `media_condition` | string | Updated media condition |
| `sleeve_condition` | string | Updated sleeve condition |
| `comments` | string | Updated public notes |
| `accept_offer` | string | `Y` or `N` |
| `external_id` | string | Private notes or IDs |
| `location` | string | Private storage location |
| `weight` | integer | Weight in grams. Must be non-negative. |
| `format_quantity` | number | Shipping count |

### Example CSV

```csv
release_id,price,media_condition,comments
123,1.50,Mint (M),Comments about this release for sale
456,2.50,Near Mint (NM or M-),More comments
7890,3.50,Good (G),Signed vinyl copy
```

**Responses:** `200` success · `401` unauthorized · `409` conflict · `415` unsupported media type · `422` unprocessable

---

## Delete Inventory
`POST /inventory/upload/delete`

Upload a CSV of listing IDs to permanently remove from your inventory.

### Required Fields

| Field | Type | Description |
|-------|------|-------------|
| `listing_id` | number | The ID of the listing to delete |

### Example CSV

```csv
listing_id
12345678
98765432
31415926
```

**Responses:** `200` success · `401` unauthorized · `409` conflict · `415` unsupported media type · `422` unprocessable

---

## Get Recent Uploads
`GET /inventory/upload`

Returns a list of all recent inventory uploads. Supports [Pagination](https://www.discogs.com/developers/#page:home,header:home-pagination).

**Responses:** `200` success · `401` unauthorized

---

## Get an Upload
`GET /inventory/upload/{id}`

Get status details about a specific inventory upload.

| Parameter | Type | Required | Description |
|-----------|------|----------|-------------|
| `id` | number | ✅ | The upload ID |

**Responses:** `200` success · `304` not modified · `401` unauthorized · `404` not found

---

## Valid Conditions

### Media Condition (exact match required)

| Value |
|-------|
| `Mint (M)` |
| `Near Mint (NM or M-)` |
| `Very Good Plus (VG+)` |
| `Very Good (VG)` |
| `Good Plus (G+)` |
| `Good (G)` |
| `Fair (F)` |
| `Poor (P)` |

### Sleeve Condition (all of the above, plus)

| Value |
|-------|
| `Not Graded` |
| `Generic` |
| `No Cover` |

---

## Response Codes Reference

| Code | Meaning |
|------|---------|
| `200` | Upload accepted successfully |
| `401` | Authentication required |
| `409` | Conflict — another upload is already in progress |
| `415` | Unsupported media type — ensure file is a valid CSV |
| `422` | Unprocessable — check field names, required fields, and condition strings |
