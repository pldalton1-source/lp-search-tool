# Discogs API — User Collection

Reference for managing a user's Discogs collection. Base URL: `https://api.discogs.com`

---

## Overview

Collections are organized into **folders**. Every user has two permanent folders:

| ID | Name | Notes |
|----|------|-------|
| `0` | All | Cannot have releases added directly; read-only aggregate view |
| `1` | Uncategorized | Default folder for new additions |

Because a user can own multiple copies of the same release, each copy in a folder has its own **instance ID**, with its own notes, grading, and custom fields.

---

## Folders

### List Collection Folders
`GET /users/{username}/collection/folders`

Returns all folders in a user's collection. If the collection is private, authentication as the owner is required. Unauthenticated requests on a public collection return only folder `0`.

| Parameter | Type | Required |
|-----------|------|----------|
| `username` | string | ✅ |

**Responses:** `200` success

---

### Create a Folder
`POST /users/{username}/collection/folders`

Create a new folder. Authentication as collection owner required.

| Parameter | Type | Required | Description |
|-----------|------|----------|-------------|
| `username` | string | ✅ | |
| `name` | string | ☐ | Name for the new folder (e.g. `My favorites`) |

**Responses:** `201` created

---

### Get a Folder
`GET /users/{username}/collection/folders/{folder_id}`

Retrieve metadata about a specific folder. Authentication as owner required for any folder other than `0`.

| Parameter | Type | Required |
|-----------|------|----------|
| `username` | string | ✅ |
| `folder_id` | number | ✅ |

**Responses:** `200` success

---

### Edit a Folder
`POST /users/{username}/collection/folders/{folder_id}`

Edit a folder's name. Folders `0` and `1` cannot be renamed. Authentication as owner required.

| Parameter | Type | Required |
|-----------|------|----------|
| `username` | string | ✅ |
| `folder_id` | number | ✅ |

**Responses:** `200` success

---

### Delete a Folder
`DELETE /users/{username}/collection/folders/{folder_id}`

Delete a folder. **The folder must be empty before it can be deleted.** Authentication as owner required.

| Parameter | Type | Required |
|-----------|------|----------|
| `username` | string | ✅ |
| `folder_id` | number | ✅ |

**Responses:** `204` success (no content)

---

## Collection Items

### Get Collection Items by Release
`GET /users/{username}/collection/releases/{release_id}`

View all folders containing a specific release, including instance details. `release_id` must be non-zero. Authentication required if collection is private.

| Parameter | Type | Required |
|-----------|------|----------|
| `username` | string | ✅ |
| `release_id` | number | ✅ |

**Responses:** `200` success

---

### Get Collection Items by Folder
`GET /users/{username}/collection/folders/{folder_id}/releases`

Returns items in a folder. Supports [Pagination](https://www.discogs.com/developers/#page:home,header:home-pagination). Returns basic release info suitable for list display — make a separate call to `/releases/{release_id}` for full details.

Authentication required if `folder_id` is not `0` or if collection is private. Unauthenticated requests hide private notes fields.

| Parameter | Type | Required | Description |
|-----------|------|----------|-------------|
| `username` | string | ✅ | |
| `folder_id` | number | ✅ | |
| `sort` | string | ☐ | Sort by: `label` `artist` `title` `catno` `format` `rating` `added` `year` |
| `sort_order` | string | ☐ | `asc` or `desc` |

**Responses:** `200` success

---

### Add Release to Folder
`POST /users/{username}/collection/folders/{folder_id}/releases/{release_id}`

Add a release to a folder. `folder_id` must be non-zero — use `1` for Uncategorized. Authentication as owner required.

| Parameter | Type | Required |
|-----------|------|----------|
| `username` | string | ✅ |
| `folder_id` | number | ✅ |
| `release_id` | number | ✅ |

**Responses:** `201` created

---

### Change Rating or Move Instance
`POST /users/{username}/collection/folders/{folder_id}/releases/{release_id}/instances/{instance_id}`

Change the rating on a release instance and/or move it to another folder.

Note: this endpoint takes two potential `folder_id` values — one in the URL (the current folder, required) and one optionally in the request body (the destination folder to move the instance to).

| Parameter | Type | Required | Description |
|-----------|------|----------|-------------|
| `username` | string | ✅ | |
| `folder_id` (URL) | number | ✅ | The folder the instance currently lives in |
| `release_id` | number | ✅ | |
| `instance_id` | number | ✅ | |
| `folder_id` (body) | number | ☐ | Destination folder if moving the instance |
| `rating` | number | ☐ | New rating (1–5) |

**Responses:** `204` success (no content)

---

### Delete Instance from Folder
`DELETE /users/{username}/collection/folders/{folder_id}/releases/{release_id}/instances/{instance_id}`

Remove an instance of a release from a folder. To move it to Uncategorized instead of deleting it, use the `POST` method above. Authentication as owner required.

| Parameter | Type | Required |
|-----------|------|----------|
| `username` | string | ✅ |
| `folder_id` | number | ✅ |
| `release_id` | number | ✅ |
| `instance_id` | number | ✅ |

**Responses:** `204` success · `403` forbidden

---

## Custom Notes Fields

### List Custom Fields
`GET /users/{username}/collection/fields`

Returns all user-defined notes fields available on every release in the collection. Authentication required if collection is private. Unauthenticated requests see only fields marked `public: true`.

| Parameter | Type | Required |
|-----------|------|----------|
| `username` | string | ✅ |

**Responses:** `200` success

---

### Edit a Field Value on an Instance
`POST /users/{username}/collection/folders/{folder_id}/releases/{release_id}/instances/{instance_id}/fields/{field_id}`

Change the value of a custom notes field on a specific instance. If the field type is `dropdown`, the value must match one of the field's predefined options.

| Parameter | Type | Required | Description |
|-----------|------|----------|-------------|
| `username` | string | ✅ | |
| `folder_id` | number | ✅ | |
| `release_id` | number | ✅ | |
| `instance_id` | number | ✅ | |
| `field_id` | number | ✅ | |
| `value` | string | ✅ | New field value. Must match a dropdown option if field type is `dropdown`. |

**Responses:** `204` success (no content)

---

## Collection Value

### Get Collection Value
`GET /users/{username}/collection/value`

Returns the **minimum**, **median**, and **maximum** estimated value of a user's entire collection based on current Marketplace data. Authentication as owner required.

| Parameter | Type | Required |
|-----------|------|----------|
| `username` | string | ✅ |

**Responses:** `200` success

---

## Quick Reference

| Task | Endpoint | Auth |
|------|----------|------|
| List all folders | `GET /users/{u}/collection/folders` | Owner only (if private) |
| Browse a folder's contents | `GET /users/{u}/collection/folders/{id}/releases` | Owner only (if private or non-0 folder) |
| Add a release | `POST /users/{u}/collection/folders/{id}/releases/{rid}` | ✅ Required |
| Move/rate an instance | `POST …/instances/{iid}` | ✅ Required |
| Delete an instance | `DELETE …/instances/{iid}` | ✅ Required |
| Get collection value | `GET /users/{u}/collection/value` | ✅ Required |
