# Discogs API — Database

Reference for the Discogs Database API endpoints. Base URL: `https://api.discogs.com`

---

## Releases

### Get a Release
`GET /releases/{release_id}`

Returns data for a particular physical or digital release.

| Parameter | Type | Required | Description |
|-----------|------|----------|-------------|
| `release_id` | number | ✅ | The release ID (e.g. `249504`) |
| `curr_abbr` | string | ☐ | Currency for marketplace data. Options: `USD` `GBP` `EUR` `CAD` `AUD` `JPY` `CHF` `MXN` `BRL` `NZD` `SEK` `ZAR`. Defaults to authenticated user's currency. |

**Responses:** `200` success · `404` not found

---

### Get Release Rating by User
`GET /releases/{release_id}/rating/{username}`

Retrieves a specific user's rating for a release.

| Parameter | Type | Required | Description |
|-----------|------|----------|-------------|
| `release_id` | number | ✅ | The release ID |
| `username` | string | ✅ | The username whose rating you are fetching |

**Responses:** `200` success

---

### Update Release Rating by User
`PUT /releases/{release_id}/rating/{username}`

Updates a user's rating for a release. Authentication as that user required.

| Parameter | Type | Required | Description |
|-----------|------|----------|-------------|
| `release_id` | number | ✅ | The release ID |
| `username` | string | ✅ | The username |
| `rating` | int | ✅ | Rating value between `1` and `5` |

**Responses:** `200` success

---

### Delete Release Rating by User
`DELETE /releases/{release_id}/rating/{username}`

Deletes a user's rating for a release. Authentication as that user required.

| Parameter | Type | Required | Description |
|-----------|------|----------|-------------|
| `release_id` | number | ✅ | The release ID |
| `username` | string | ✅ | The username |

---

### Community Release Rating
`GET /releases/{release_id}/rating`

Retrieves the community-wide average rating and total rating count for a release.

| Parameter | Type | Required |
|-----------|------|----------|
| `release_id` | number | ✅ |

**Responses:** `200` success

---

### Release Stats
`GET /releases/{release_id}/stats`

Retrieves the total number of community "haves" (in collections) and "wants" (in wantlists) for a release.

| Parameter | Type | Required |
|-----------|------|----------|
| `release_id` | number | ✅ |

**Responses:** `200` success

---

## Masters

### Get a Master Release
`GET /masters/{master_id}`

A Master represents a set of similar releases grouped together. The "main release" is typically the earliest chronological version.

| Parameter | Type | Required |
|-----------|------|----------|
| `master_id` | number | ✅ (e.g. `1000`) |

**Responses:** `200` success · `404` not found

---

### Get Master Release Versions
`GET /masters/{master_id}/versions`

Returns all releases that are versions of this master. Supports [Pagination](https://www.discogs.com/developers/#page:home,header:home-pagination).

| Parameter | Type | Required | Description |
|-----------|------|----------|-------------|
| `master_id` | number | ✅ | The master ID |
| `page` | number | ☐ | Page number |
| `per_page` | number | ☐ | Items per page |
| `format` | string | ☐ | Filter by format (e.g. `Vinyl`) |
| `label` | string | ☐ | Filter by label name |
| `released` | string | ☐ | Filter by release year (e.g. `1992`) |
| `country` | string | ☐ | Filter by country (e.g. `Belgium`) |
| `sort` | string | ☐ | Sort by: `released` `title` `format` `label` `catno` `country` |
| `sort_order` | string | ☐ | `asc` or `desc` |

**Responses:** `200` success · `404` not found

---

## Artists

### Get an Artist
`GET /artists/{artist_id}`

Returns data for a person who contributed to a release in any capacity.

| Parameter | Type | Required |
|-----------|------|----------|
| `artist_id` | number | ✅ (e.g. `108713`) |

**Responses:** `200` success · `404` not found

---

### Get Artist Releases
`GET /artists/{artist_id}/releases`

Returns all releases and masters associated with an artist. Supports [Pagination](https://www.discogs.com/developers/#page:home,header:home-pagination).

| Parameter | Type | Required | Description |
|-----------|------|----------|-------------|
| `artist_id` | number | ✅ | The artist ID |
| `sort` | string | ☐ | Sort by: `year` `title` `format` |
| `sort_order` | string | ☐ | `asc` or `desc` |

**Responses:** `200` success · `404` not found

---

## Labels

### Get a Label
`GET /labels/{label_id}`

Returns data for a label, company, recording studio, location, or other entity involved with artists and releases.

| Parameter | Type | Required |
|-----------|------|----------|
| `label_id` | number | ✅ (e.g. `1`) |

**Responses:** `200` success · `404` not found

---

### Get All Label Releases
`GET /labels/{label_id}/releases`

Returns all releases associated with a label. Supports [Pagination](https://www.discogs.com/developers/#page:home,header:home-pagination).

| Parameter | Type | Required | Description |
|-----------|------|----------|-------------|
| `label_id` | number | ✅ | The label ID |
| `page` | number | ☐ | Page number |
| `per_page` | number | ☐ | Items per page |

**Responses:** `200` success · `404` not found

---

## Search

### Search the Database
`GET /database/search`

Issue a search query against the Discogs database. Authentication (as any user) is required. Supports [Pagination](https://www.discogs.com/developers/#page:home,header:home-pagination).

| Parameter | Type | Description |
|-----------|------|-------------|
| `q` | string | General search query (e.g. `nirvana`) |
| `type` | string | Limit results to: `release` `master` `artist` `label` |
| `title` | string | Search by combined "Artist - Release Title" field |
| `release_title` | string | Search release titles only |
| `credit` | string | Search release credits |
| `artist` | string | Search artist names |
| `anv` | string | Search artist name variations (ANV) |
| `label` | string | Search label names |
| `genre` | string | Search genres (e.g. `jazz`, `funk`, `reggae`) |
| `style` | string | Search styles (e.g. `soul`, `dub`, `bossa nova`) |
| `country` | string | Search by release country |
| `year` | string | Search by release year |
| `format` | string | Search by format (e.g. `album`, `vinyl`) |
| `catno` | string | Search by catalog number |
| `barcode` | string | Search by barcode |
| `track` | string | Search by track title |
| `submitter` | string | Search by submitter username |
| `contributor` | string | Search by contributor username |

**Responses:** `200` success · `500` server error

### Example searches for this collection

```
# Find all Blue Note vinyl jazz releases
GET /database/search?label=blue+note&format=vinyl&genre=jazz&type=release

# Find a specific artist
GET /database/search?artist=john+coltrane&type=artist

# Find reggae releases from Jamaica
GET /database/search?genre=reggae&country=jamaica&format=vinyl&type=release

# Find all releases on Fania label
GET /database/search?label=fania&type=release
```

---

*Authentication note: The Search endpoint requires authentication. All other Database endpoints are publicly accessible. See [Authentication docs](https://www.discogs.com/developers/#page:authentication).*
