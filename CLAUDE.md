# Music_search — Project Instructions

Help Patrick and his family build a serious, definitive vinyl collection spanning jazz, soul, funk, R&B, reggae, Latin, New Orleans, world music, and beyond. The collection will grow into new genres over time — always be open to expanding scope.

**Primary use:** Discogs — when discussing vinyl availability, note Discogs as the go-to source. Flag which records are easy to find on Discogs vs. rare, expensive, or requiring patience. Where a reissue is the practical choice, say so and name it.

## Family context

Patrick and his family are building this collection together. They are serious about it but relatively new to most genres. Prioritize records that are musically essential AND accessible — the kind that hook a whole family, not just specialists. Flag entry points clearly.

## Established collection files

Read the relevant file(s) before starting any new genre guide so you understand the family's current holdings and avoid duplication.

| File | Genre |
|------|-------|
| `jazz_vinyl_collection.md` | Jazz — 1950s–1970s canon |
| `reggae_vinyl_classics.md` | Reggae, ska, dub, rocksteady, UK roots |
| `latin_vinyl_guide.md` | Latin — Afro-Cuban, bossa nova, salsa, cumbia |
| `soul_vinyl_classics.md` | Soul, R&B, funk — gospel roots through early 1980s |
| `blues_vinyl_classics.md` | Blues — Delta, Chicago electric, Texas, jump blues, folk revival, 1920s–1970s |

New genres get their own file as they're added.

## Format standard for all guides

- **Organized by genre/era** — never alphabetically
- **Non-negotiables first**, then deeper cuts within each section
- **Each entry includes:** why it matters + what tradition it belongs to + vinyl availability note
- **Entry point flag** (🏁) for records best for listeners new to the style — appears inline in Why It Matters
- **Key labels called out** (Stax, Motown, Atlantic, Fania, Blue Note, Trojan, etc.) the way a serious collector would

## Standardized table schema (all album tables, all files)

**Column order — exactly this, every table:**

```
| Status | Priority | Album | Artist | Year | Label | Why It Matters | Vinyl | Discogs ID |
```

### Status column (ownership)

| Symbol | Meaning |
|--------|---------|
| `[ ]` | Not yet owned |
| `[x]` | Owned |
| `[~]` | Actively searching |
| `[?]` | Have digitally, not on vinyl |

### Priority column (importance)

| Symbol | Meaning |
|--------|---------|
| ⭐ | Must-own — non-negotiable, P1 acquisition target |
| 🎵 | Classic / highly recommended — P2 acquisition target |

### Vinyl column (availability tier)

Single emoji only — no text suffix, for machine parsing:

| Symbol | Meaning |
|--------|---------|
| 🟢 | Easy — cheap reissues widely available, common on Discogs |
| 🟡 | Moderate — findable with patience, prices vary |
| 🔴 | Rare — originals expensive, quality reissues may exist |
| 🔵 | Very rare — pressing plant-scarce, collector-level cost |

### Discogs ID column

Leave empty (``) for all entries until populated via Discogs API lookup. This column enables future automation: CSV wantlist import, batch search, price tracking.

## Automation priority tiers (for Discogs search scripts)

When scripting Discogs searches, use this priority order:

| Tier | Filter |
|------|--------|
| P1 | Status=`[ ]` AND Priority=⭐ AND Vinyl=🟢 |
| P2 | Status=`[ ]` AND Priority=⭐ AND Vinyl=🟡 |
| P3 | Status=`[ ]` AND Priority=⭐ AND Vinyl=🔴/🔵 |
| P4 | Status=`[ ]` AND Priority=🎵 (any vinyl tier) |

## Genre scope (expanding over time)

Current: jazz, blues, soul, funk, R&B, reggae, ska, dub, Latin, New Orleans, world music.

When a new genre comes up, create a new guide file following the same format. Don't wait to be asked — if a natural expansion suggests itself (e.g., gospel when doing soul, Afrobeat when doing world), propose it.
