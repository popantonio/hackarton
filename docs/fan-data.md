# Fan uploads and synthetic audiences

From the repository root, use Python 3.11 or later. No third-party packages,
model credentials or database server are needed.

```sh
python -m fan_data demo --summary
python -m fan_data demo --seed 42
python -m unittest discover -s tests -v
```

The demo reads only the two bundled CSVs, generates a synthetic panel in
memory and prints JSON. Omit `--summary` to include all 2,000 personas.

## CSV contract

Export one message per row as comma-separated UTF-8 with a header. A UTF-8
byte order mark is fine. Use double quotes around fields with commas or
line breaks and double any quotes inside a quoted field.

| Column | Required | Values |
| --- | --- | --- |
| `source_type` | Yes | `comment` or `livestream_chat`. A file can mix both. |
| `text` | Yes | A nonblank fan message. |
| `timestamp` | No | An ISO 8601 date or date-time. Leave blank or omit the column if unknown. |
| `author_hash` | No | A pseudonymous author ID of exactly 64 lowercase hexadecimal characters (`0–9`, `a–f`). Leave the field empty or omit the column if unknown. |

```csv
source_type,text,timestamp
comment,"Great lineup, can we get a group discount?",2026-06-01T10:00:00Z
livestream_chat,"They just said ""encore""!",
```

Use the fictional [comments](../fan_data/samples/comments.csv) and
[livestream chat](../fan_data/samples/livestream_chat.csv) for the demo.
They contain 12 and 8 messages respectively. Neither export identifies fans.

For a fuller demo, use the synthetic
[Beach, Please!](../fan_data/samples/demo_beach_please.csv) (782 messages, 320
authors) and [Galaxia](../fan_data/samples/demo_galaxia.csv) (746 messages, 280
authors) files with the matching festival selected. Every message is invented
from templates in [generate_demo.py](../fan_data/samples/generate_demo.py), and
`author_hash` is a hash of a made-up author number. Authors write one to nine
messages in Romanian, English or both, so the panel has casual, repeat and
superfan authors, and price-sensitive and price-relaxed fans. The Galaxia file
mentions every lineup artist. The Beach, Please! file mentions only Travis Scott,
Lil Uzi Vert, Metro Boomin, Gunna and Azteca, most often first (weights
40/27/16/10/7). Run `python -m fan_data.samples.generate_demo` to rebuild them.
Do not present results from these files as real fan opinion.

The importer trims headers, source types and messages, accepts reordered
columns, and ignores additional named columns. A missing or unrecognized
timestamp becomes `null`. It normalizes Unicode and whitespace and removes
@handles, email addresses, web links and phone-like numbers before analysis
or storage. This is a heuristic. Avoid uploading names, addresses or other
personal information.

An upload returns `accepted`, `skipped` and an `errors` array with the starting
physical line number and reason for each skipped record. Unsupported sources,
blank or contact-only messages and extra fields are skipped. The importer
also skips rows with malformed author hashes, including values padded with
whitespace. Invalid UTF-8,
missing required headers, duplicate headers, broken quoting or zero usable rows
reject the file. A rejected file has no upload ID. When all rows are skipped,
the error includes the row report.

## Pilot controls

Use the local CLI on a trusted machine. The following PowerShell example uses
the fictional samples. For real data, run `grant` only after the organizer
confirms permission to use that specific upload for audience generation.

```powershell
$pilot = @('--database', 'fan-data.db', '--workspace', 'festival', '--organizer', 'org-1')
$a = python -m fan_data @pilot upload fan_data/samples/comments.csv | ConvertFrom-Json
$b = python -m fan_data @pilot upload fan_data/samples/livestream_chat.csv | ConvertFrom-Json
python -m fan_data @pilot show $a.upload_id
python -m fan_data @pilot grant $a.upload_id
python -m fan_data @pilot grant $b.upload_id
$run = python -m fan_data @pilot generate $a.upload_id $b.upload_id --seed 42 --summary | ConvertFrom-Json
python -m fan_data @pilot panel $run.panel_id --summary
python -m fan_data @pilot delete $a.upload_id
python -m fan_data @pilot show $a.upload_id
python -m fan_data @pilot panel $run.panel_id --summary
python -m fan_data @pilot show $b.upload_id
```

The two lookups immediately after deletion should return a “not found” error.
The chat upload remains available. Run `python -m fan_data @pilot delete $b.upload_id`
to remove it too. Command results are JSON on stdout. Import, permission and
lookup failures produce JSON on stderr and exit with status 1.

Each upload starts with `permission: null`. A grant records the first
`granted_by` organizer ID and `granted_at` UTC timestamp. Generation checks
every ID in the workspace, rejects repeated IDs and requires permission for
all inputs. SQLite stores only cleaned messages, import reports, permission
records, panels and their input links. An author hash stays with its message
in SQLite. Deleting an upload removes its report, permission, messages and
their author hashes, and **every complete panel** that used it in one
transaction. The receipt lists deleted panel IDs and counts of messages and
personas. Generate again from any remaining permitted uploads. The operation
covers this database. Source CSVs, backups and separately exported results
remain under the operator's control.

## Integration and sample weights

For organizer integration, create one `fan_data.store.AudienceStore` per
request using the authenticated workspace and organizer from the server.
The local CLI arguments select a workspace for testing and provide no
authentication. Keep the database private. Never take the workspace or
organizer identity from the uploaded file or an untrusted request body.

```python
from fan_data.store import AudienceStore

with AudienceStore("fan-data.db", workspace_id=workspace, organizer_id=actor) as store:
    report = store.upload(csv_bytes)
    if organizer_confirmed_permission:
        store.grant_permission(report["upload_id"])
        result = store.generate([report["upload_id"]], seed=42)
        panel = result["panel"]
```

Use `get_upload`, `get_panel` and `delete_upload` for lookups and removal.
Display `UploadError.report` when present. Handle missing or inaccessible
IDs as `NotFoundError` and absent permission as `PermissionError`.
Pilot results wrap `panel` with a storage-specific `panel_id` and sorted
`upload_ids`. Send only the synthetic panel to the simulation workstream.

The panel reports `panel_version` (2), `seed`, `sample_size`, `author_count`,
`source_counts`, `weight_basis` (`authors`), `persona_count`, `segments` and
`personas`. Messages that share an `author_hash` form one author. Each message
without a hash counts as its own author, so the sample CSVs give 20 authors.

Romanian and English keyword rules in `fan_data.signals` give each message its
first matching focus in the order value, access, lineup and experience. They
ignore case and diacritics, so `Prețul` and `pretul` match the same rule. A
message that names a festival-profile artist but no other topic counts as
lineup. Unmatched text goes to general. Each author belongs to the segment most
of their messages fall in, with ties broken in that order, and takes the most
common focus and expression (question, exclamation or statement) within it.

| Demo segment ID | Comments | Chat | Author weight | Synthetic personas |
| --- | ---: | ---: | ---: | ---: |
| `access` | 3 | 1 | 20% | 400 |
| `experience` | 2 | 2 | 20% | 400 |
| `general` | 1 | 1 | 10% | 200 |
| `lineup` | 3 | 3 | 30% | 600 |
| `value` | 3 | 1 | 20% | 400 |

For each `segment_id`, `weight` is `author_count` divided by the panel's
`author_count`. Without author hashes, repeated messages count separately, so
these proportions cannot estimate unique fans or market share. The largest
fractional remainders receive any remaining persona slots, breaking ties by
segment ID. Each segment profile counts its authors' focus and expression
pairs, and the sampler draws those pairs with replacement in proportion to
their counts. A separately seeded draw then picks one real author with that
pair, whose `traits` the persona carries.

| Trait | Values, all from that author's own messages |
| --- | --- |
| `language` | `ro`, `en`, `mixed` or `unknown` |
| `engagement_level` | `casual` for 1 message, `repeat` for 2 to 4, `superfan` for 5 or more |
| `mentioned_artists` | Artists the author named: festival-profile artists, plus names at least two authors in the upload write (see below) |
| `core_interests` | Interests from [Fan signals](#fan-signals) |
| `price_sensitivity` | `high` after any price complaint, `low` after a willing remark and no complaint, `medium` when price came up without either, otherwise `unknown` |
| `evidence_summary` | A templated line such as `Repeat fan · writes in Romanian · mentions Future · high price sensitivity` |

No fan text, author hash, age, location or income enters the panel. Pass
`profiles=[profile]` to `build_panel` to match one festival's artists; the
default uses every bundled profile.

Artists the profile does not list still count when fans name them. Before
summarizing authors, `signals.fan_names` collects capitalized names, up to four
words, that at least two different authors write, such as `Travis Scott` or
`Lil Uzi Vert`. It skips common words, tier words such as `VIP`, and the words of
every festival name and location. A one-word name must appear at least once
mid-sentence, so sentence openers such as `Sunetul` do not count, and a verb that
opens a sentence (`Bring Travis Scott`) is dropped. These names join the
profile's artists for matching `mentioned_artists` and the lineup segment.
Each persona carries a synthetic
`persona_id`, its `segment_id`, a sampled `attributes` object, `traits` and an
`author_ref` such as `a0007`. The reference numbers real authors within this
panel only, so verdict ranges can resample authors. It is not derived from the
author hash.
Panels without author hashes keep the same persona IDs and attributes as
version 1. Equivalent inputs and the same integer seed reproduce the same
ordered panel, independent of input order or database IDs. Key simulation
responses by run and persona since persona IDs can recur across runs.

## Festival profiles

Each festival edition is one JSON file in [fan_data/profiles](../fan_data/profiles).
The bundled profiles are `beach-please-2026`, `nibiru-galaxia-2026` and
`nibiru-nebula-x-2026`. Nibiru is a resort that hosts several festivals, so each
of its festivals gets its own profile. To add a festival, copy a file, rename it
to the new `id` and replace every fact.

| Field | Contents |
| --- | --- |
| `id`, `name`, `location`, `currency` | Lowercase ID matching the file name, display name, place, and `EUR` or `RON` |
| `dates` | ISO `start` and `end` days |
| `ron_per_eur` | The fixed rate used to convert lei, with the date it was taken |
| `genres`, `artists` | Names. Artists can list `aliases` for spellings fans use |
| `price_tiers` | `name`, `price`, `currency` and the number of `days` the ticket covers |
| `youtube` | Festival `channel_ids` and `video_ids` with titles, for comment collection |

Every fact needs an `https` source link. Leave a list empty when nothing
reliable is published. Do not estimate prices or lineups.

```python
from fan_data.profiles import load_profile, load_profiles, to_eur

galaxia = load_profile("nibiru-galaxia-2026")
to_eur(659, "RON", galaxia)  # 123.18
```

Loading raises `ProfileError` naming the file and the first problem.

## Fan signals

`fan_data.signals` reads one message at a time and returns labels, never text.

| Function | Returns |
| --- | --- |
| `topic(text)` | `(segment, focus)` from the shared vocabulary |
| `language(text)` | `ro`, `en`, `mixed` or `unknown`, from common words and Romanian letters |
| `interests(text)` | Any of `pricing`, `vip`, `travel_camping`, `lineup_headliners`, `sound_production`, `safety_crowd` |
| `price_sentiment(text)` | `high` for complaints such as *prea scump* or *too expensive*, `low` for *merită* or *take my money*, otherwise `None` |
| `prices(text, ron_per_eur)` | Amounts in € or EUR and lei or RON, with lei converted at the given rate |
| `artists(text, profiles)` | Profile artists and aliases named in the text, by first mention |

The rules are keyword lists, so they miss sarcasm, slang they do not list and
typos. Extend the lists in `FOCUS_RULES`, `INTERESTS` and the price patterns and
add a test case for each new word.
