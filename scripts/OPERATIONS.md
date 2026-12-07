# Operations

Running the scripts, the state backup, the shop's shared files and the conventions. What waits for the owner, and
the Never list: [OWNER_RULES.md](OWNER_RULES.md).

## How to use

| Task | Section |
|---|---|
| Start the server, the entry points and their skills | [Running](#running) |
| Before a commit: the offline checks | [Running](#running) (`scripts/check.sh`) |
| Back up the state (before a risky change, after each release), verify, restore | [Backup](#backup-state_backuppy-the-owner-2026-11-16) |
| Code that writes or reads a shop's files; a `busy` refusal; a `LedgerError` | [Shared files](#shared-files-shop_filespy-2026-11-16) |
| Name a product by its id, handle or link; a list of products from a file or a job | [Naming a product](#naming-a-product-shop_viewresolve-2026-11-16) |
| A test on real products (the shop fixture) | [Naming a product](#naming-a-product-shop_viewresolve-2026-11-16), "The shop fixture" |
| A product's fields, a list or count of products, the ledger, a plan checked; the store's side; what a prepare changed | [Reading the shop by hand](#reading-the-shop-by-hand-2026-11-16), skill `shop-data` |
| Code that calls the API: typed calls, sequential, cache, status codes, pagination, env, naming, style | [Conventions](#conventions) |
| An error from the API or a job | skill `api-error-triage` |

Commands (repo root), what they print and what you do:

| Command | Prints | You |
|---|---|---|
| `scripts/check.sh` | the tail of each of `server`, `scripts`, `mypy`, then `== results:` with `ok` / `FAILED` per step | non-zero exit: fix the `FAILED` step before the commit |
| `.venv/bin/python scripts/state_backup.py --dry-run` | the files left out (and why), `plan -> <folder>`, each archive's files and sizes, the estimate and the free space; `WARNING: a job is running` | a warning: back up between jobs; then run it without `--dry-run` |
| `.venv/bin/python scripts/state_backup.py` | `writing <archive> ...` per archive, then `for the cloud:` and the files | upload that folder to the cloud by hand; `refused: ...` (exit 2): not enough space, a folder inside the repository, or an archive already there (another `--dest`, or delete it yourself) |
| `.venv/bin/python scripts/state_backup.py --verify <folder>` | `ok` / `FAIL: ...` per archive, then `verify: ok` or `verify: N FAILED` (exit 1) | a failure: make the backup again |
| `.venv/bin/python scripts/state_backup.py --restore <folder> --to <empty folder> [--phase state,...]` | `  <archive>: N files -> <to>` per archive (exit 0); `nothing to restore from <folder> for <phases>` (exit 1); `refused: <to> is not empty` or `refused: <to> is the repository or holds it; ...` (exit 2); `refused: <archive>: missing from <folder>` or `refused: <archive>: sha256 differs from MANIFEST.json` (exit 1) | restore only into an empty (or new) folder outside the repository, never over a working repository; every chosen archive is checked against MANIFEST.json before anything is unpacked; a missing or changed archive: `--verify` the folder, use another copy (the cloud's); then compare and move the folders you need into the repository by hand (stop any job first; the folder's `RESTORE.md`) |
| A command refused with `<tool>: stop: <shop> is busy: <holder>: ...` (exit 2) | another process holds the shop's lock | wait for it (`job.py status`) or stop it; see [Shared files](#shared-files-shop_filespy-2026-11-16) |
| `LedgerError: <path>:<n>: ...` (a job: `STOP ... LedgerError`) | a line of a shop's file is not JSON | tell the owner the file and line; the ledger, `files.jsonl` or a listing: fixed by hand on the owner's word; a rebuilt file: the command the message names (no job running) |
| `warning: <path>:<n>: a cut-off last line ignored` | an append-only file ends in a cut-off row (a run killed while appending) | harmless now, but the next append makes it a middle line and a `LedgerError`: tell the owner the file and line before the next send (skill `recover-state`) |

## Running

Start the server first, in another terminal (setup, requirements and the adapter: [SETUP.md](../SETUP.md)):

```sh
.venv/bin/python server/run.py          # http://localhost:8000
```

Then the scripts. The entry points, each with its skill:

```sh
.venv/bin/python scripts/job.py status [--json]               # jobs: scroll / new + run (skill run-a-job)
.venv/bin/python scripts/lens.py <lens> <shop> [scope]         # products by eye, read only (skill visual-review)
.venv/bin/python scripts/publish.py <shop> --dry-run           # payloads, nothing sent (skill publish)
.venv/bin/python scripts/reprice.py <shop>                     # a dry-run price table (skill price)
.venv/bin/python scripts/state_backup.py --dry-run             # the state backup, below
.venv/bin/python scripts/smoke_endpoints.py                    # the live smoke of the API (networked)
```

**Checks before a commit** (offline): `scripts/check.sh` runs the server suite, the scripts suite
(`.venv/bin/python -m pytest scripts -q`, not part of the default `pytest` run) and mypy, each in its own process,
prints the three results and exits non-zero when any fails. It is the authority on "the tests pass"; the docs give
no test counts.

## Backup (`state_backup.py`, the owner 2026-11-16)

The data on disk (ledger, translations, prepared, jobs, dictionaries, photos, description images, saved pages) is
in no git and no cloud: back it up before a risky change and after each release, then upload the folder to the
cloud by hand (the script uploads nothing).

```sh
.venv/bin/python scripts/state_backup.py --dry-run            # the plan: archives, files, sizes, what is left out
.venv/bin/python scripts/state_backup.py                      # all five phases -> ~/Desktop/naver-backups/<date>/
.venv/bin/python scripts/state_backup.py --phase state        # one phase (adds to the folder's MANIFEST.json)
.venv/bin/python scripts/state_backup.py --verify ~/Desktop/naver-backups/<date>
.venv/bin/python scripts/state_backup.py --restore ~/Desktop/naver-backups/<date> --to /tmp/restored --phase state
```

Five archives, paths inside relative to the repository root: `01-state` (shops without photos, description images
and `prepare_cache/`, so with the owner's files `brand_by_owner.json`, `specs_by_owner.json`, `variants_by_owner.json` (2026-11-25: variants left out and the sizes of one product) and `held_by_owner.json` (2026-12-07: drafts kept off the store) and `publish/sent/`, the store's "before" of each published product (2026-11-19, [PUBLISH.md](PUBLISH.md)); jobs, journal, live dictionaries, `research/`; zstd-19), `02-photos` (`collected/<run>/images/`, zstd-3),
`03-description-images-partNN` (`description_images/cache/<id>/`, parts of at most 4 GB uncompressed, a product never
split, zstd-3), `04-server-pages` (`server/output/`, zstd-19), `05-archive` (the rest of `scripts/output/`, zstd-19).
Text compresses 17-37x at level 19; images are compressed already, so level 3. Left out by name: `.env*`, secret-like
names, `*.part`, `*.lock`, `prepare_cache/`, `__pycache__/`, `.venv/`. A folder inside the repository is refused, an
existing archive is never overwritten, a running job is warned about (back up between jobs).

## Shared files (`shop_files.py`, 2026-11-16)

A shop's files are read and written by a job, by hand commands and by the lenses, often at once. New code that
writes them goes through `shop_files.py`:

- **A rewritten file** (`prepared/products.jsonl`, `translation/translated.jsonl`, `placement/placements.jsonl`, a
  job's `job.json` / `now.json`): `write_atomic(path, text)`: `<path>.<pid>.part` beside it, then a rename. A killed
  process leaves the old file whole (and maybe a `.part`, never read: delete it by hand); a reader never sees half.
  No fsync: a reboot or power cut can leave one empty or short (rebuild it, or the backup; skill `recover-state`).
- **An append-only file** (the ledger, `files.jsonl`, a job's `events.jsonl` / `listing.jsonl` / `screened.jsonl`,
  `texts.jsonl`, `descriptions.jsonl`, the journal, `lens/reviewed.jsonl`): `append_line(path, *lines)`: one write of
  whole lines; when the file does not end with a line end (a cut-off row, a hand edit), one comes first, so the new
  row stays readable and the fragment becomes a bad line the reader names.
- **Reading**: `read_jsonl(path, tail_ok=False)`: a line that is not JSON is `LedgerError: <path>:<n>: ...` (fixed by
  hand on the owner's word; a rebuilt file: the command that rebuilds it). Only an append-only file (`tail_ok`) may end in a
  cut-off line: ignored with one warning (the next append turns it into a middle line, named). Strict this way:
  `publish.py`'s reads (the ledger, `files.jsonl`, prepared, translated, placements), `dedupe.ledger`, a job's
  `listing.jsonl` (`Job.rows`, `run_transform.paid_choices`); a job stops on it (`STOP ... LedgerError`). Left
  tolerant on purpose (a lost row costs one retry or one question again): a job's `events.jsonl` (the job, the
  lenses, `review_grid`, `dedupe --pairs`), `texts.jsonl`, `descriptions.jsonl`, the journal.
- **The shop's lock**: a command that rewrites a shop's shared files or sends its products takes
  `<shops_root>/.<shop>.lock` (`fcntl.flock`) in its `main()` for its whole life and refuses at once, never waits,
  when another process holds it: `<tool>: stop: <shop> is busy: <holder>: wait for it (job.py status) or stop it`,
  exit 2. Taken by `job.py run` / `scroll` (before a new job's folder) / `refresh`, `run_transform.py` (not
  `--verify`), `translate.py` (also `--offline`), `placement.py`, `publish.py` when it sends, `describe.py` with a
  model,
  `reprice.py --apply`, `description_images.py`, `store_diff.py --adopt`. Not by the library functions (`run`,
  `publish_one`): a job calls them in its own process under its own lock. Free: `job.py status` / `new`, the lenses,
  reports, `store_diff.py`, `publish.py --dry-run` / `--withdraw` / `--restore` / `--activate`, `job.py activate`. The kernel frees it when the
  process dies (kill -9 too); the file keeps the last holder's text after that, so `lsof <lock file>` printing
  nothing (exit 1) is the check that nobody holds it. The lock is advisory: an editor or a heredoc into a `.jsonl` is not stopped, so a
  new writer of shared files uses `shop_files` and a new sending command takes the lock.
  Refused while it is held, never taking it: `sweep.py` (`ensure_free`: a shared lock tried and dropped, the lock
  file neither made nor written; 2026-11-19: its findings would be false while a job rewrites the files; a command
  that takes the lock in that microsecond window is refused as busy, run it again); `sweep.py --confirm` the same.
  Taken by `sweep.py --seed-sent` and `--decline` (they write).

## Naming a product (`shop_view.resolve`, 2026-11-16)

Every command that takes a product takes a **ref**, not only a key (the owner's five tools, 2026-11-16):

| A ref | Example | Matches |
|---|---|---|
| a full key | `fairwardgolf:naver:102683547:13552318731` | itself, as before: not looked up by the commands that act (an unknown key behaves as it always did); `shop_view.py show` / `history` / `check` say `in none of <shop>'s files` (exit 1) for a key no file has |
| a Naver product id | `13552318731` | the key ending in it (a Shopify product number, all digits, too) |
| a handle | `a11n-sports-forged-golf-wedge-set-db4p` | any handle the ledger ever had for it (an older one after a rehandle too) |
| a link | `https://fairwardgolf.com/products/<handle>`, `https://admin.shopify.com/store/<s>/products/<number>`, `https://smartstore.naver.com/<s>/products/<id>` | the handle, the Shopify number or the Naver id in it |
| a gid | `gid://shopify/Product/<number>` | the ledger's `product_id` |

No match, or several (one product id under two channels), stops a command that acts (publish, translate, describe,
store_diff, reprice) with exit 2 before anything is read from or sent to the store, the candidates listed with their
status and handle: name the key. Never "the first". The read tools say the same with exit 1 (Reading the shop by hand).
`publish.py --only <ref>` keeps its old soft path for a ref that names nothing: `<ref>: not ready`, skipped, exit 0.

```sh
.venv/bin/python scripts/shop_view.py key <shop> <ref> [<ref> ...]       # ref<TAB>key; exit 1: a ref did not resolve
.venv/bin/python scripts/publish.py <shop> --withdraw <ref> --reason "..." --dry-run   # the key it would act on, nothing sent
.venv/bin/python scripts/publish.py <shop> --activate --job <id> --event published --dry-run
```

Takes refs: `publish.py` (`--only`, `--withdraw`, `--restore`, `--activate`; `--rehandle` acts on `--only`'s),
`translate.py --only`, `describe.py --only`, `store_diff.py --only`, `reprice.py --only`, `lens.py products`. The same
commands take **`--keys-file F`** (one ref a line, its first word: a TSV whose first column is the key works; blank
lines and `#` lines left out) and **`--job ID [--event E]`** (the keys of the job's `events.jsonl`, with `--event`
only those with it: `published`, `not_taken`, ...). In `publish.py` they join the action given; a bare `--withdraw` /
`--restore` / `--activate` takes only them. A file that names nothing stops the command (never "every product"), and
so does an empty value (an unset shell variable): `--only ""`, `--keys-file ""`, `--job ""`, and `--event` without
`--job` are exit 2. `publish.py --dry-run` with `--withdraw` / `--restore` / `--activate` prints `<key>: would
<action>`, or what the real call would refuse (`not published here`, `not withdrawn here`, `not a draft here`), and
sends nothing (before 2026-11-16 the dry run did not stop them). In code: `shop_view.resolve(view_or_shop, ref)`,
`selected_keys(...)`, a CLI's flags `add_ref_flags(ap)` + `keys_from_args(ap, args, shop, refs)`.

**The shop fixture** (`scripts/fixtures/shop/`, `make_shop_fixture.py`): 16 real products of `fairwardgolf` in the
real layout (prepared, translated, texts, descriptions, placements, the ledger with every history row, two payloads,
each product's newest collected line cut short) and two of its jobs (`job.json`, `events.jsonl`, `screened.jsonl`,
`now.json`); `cases.json` says which key stands for which case (live, draft activated, withdrawn `replaced_by:` /
`hold:`, agency withdrawal restored, rehandled, held `single_only`, placement unresolved, `duplicate_of`, in two jobs).
A test takes the pytest fixture `shop_fixture` (scripts/conftest.py): a tmp copy, `.shops`, `.jobs`, `.key(pid)`.
Rebuild it after a deliberate change, then read the diff: `.venv/bin/python -I scripts/make_shop_fixture.py` (offline;
a case gone from the shop stops it: change `CASES`). Paths are made relative and draft preview keys removed.

## Reading the shop by hand (2026-11-16)

Read-only tools over the shop's files, the jobs and the store (the owner's five tools), in place of `grep` and
hand-written Python. Each prints a TSV (`shop_view.cell`: a list comma-joined, whitespace one space) or, with
`--json`, the same as JSON; each takes refs as in [Naming a product](#naming-a-product-shop_viewresolve-2026-11-16).

```sh
.venv/bin/python scripts/shop_view.py show <shop> <ref...> [--fields f,g] [--raw prepared|translated|placement|ledger|description|collected [--path a.b.0]]
.venv/bin/python scripts/shop_view.py query <shop> [--where F=V|F!=V ...] [--category C] [--leaf L] [--store published|withdrawn|draft|active|none|any]
                                     [--grep RE [--in f,g]] [--fields f,g] [--count-by F] [--keys-out F] [--keys-file F | --job ID [--event E]]
.venv/bin/python scripts/shop_view.py ledger <shop> [--status S] [--since ISO] [--count-by event|status|store_status|key|day|reason_code]
.venv/bin/python scripts/shop_view.py history <shop> <ref...>      # one product's ledger rows, oldest first
.venv/bin/python scripts/shop_view.py check <shop> plan.tsv        # ref<TAB>status[<TAB>reason] a line -> ok / FAIL
.venv/bin/python scripts/job.py report|where|watch ...             # a job's events: JOB_AGENT.md, 3. Watch
.venv/bin/python scripts/prepared_diff.py old.jsonl new.jsonl [--fields ...] [--published-only] [--keys-out F]
.venv/bin/python scripts/run_transform.py <shop> --diff            # a prepare, then what it changed (TRANSFORM.md)
.venv/bin/python scripts/sweep.py <shop> [--answers | --store] [--json] [--only <ref> | --keys-file F | --job ID]   # old answers; what a resend changes
.venv/bin/python scripts/shopify_catalog.py <shop> show <ref> [--variants] [--metafields [NS[.KEY]]] [--media]
.venv/bin/python scripts/shopify_catalog.py <shop> counts | vendors [--query Q] | collection <handle> [--count-by vendor,status]
.venv/bin/python scripts/shopify_catalog.py <shop> dump [--fields ...] [--query 'status:active'] --out F.jsonl
```
- **`shop_view.py`**, the shop's files: `show` a block a product (`field<TAB>value`: prepared, held, notes, brand and
  its source, titles, price, placement, leaves, state, handle, admin link, ...); `query` every product whose fields
  match (`--where prepared=held`, `held=single_only`, `notes=brand_fallback`, `brand_source=title`; `F=` empty;
  repeated: all hold); `state` is `none` (never sent), `withdrawn`, `draft` or `active`, `--store published` = draft
  or active. `--keys-out F` writes the matching keys for a `--keys-file F`. `ledger` one row a ledger line with its
  event (`created`, `sent`, `withdrawn`, `restored`, `activated`); `check` a plan of expected states against the files
  (after a batch of actions: every line `ok`). `--where` aliases: `status` = `prepared`, `note` = `notes`, `leaf` =
  `leaves`; `--count-by` prints `total N` (the rows counted) on stderr, also when nothing matched.
- **`prepared_diff.py`**, two prepared files product by product (status, held, notes, brand, title, price, variants,
  package, images, other): `key<TAB>change<TAB>field<TAB>old<TAB>new`. `--published-only`: only products in the
  store, the answer to "which of the changed ones does the owner have to decide on" (OWNER_RULES.md, rule 1).
- **`sweep.py`**, the published products' cached model answers (titles, option names, descriptions) that a rule,
  dictionary or prompt improvement now judges wrong, check by check, and what a resend would change (today's
  offline build against `publish/sent/`: same, changed in groups for the owner, worse apart with exit 1), live and
  drafts apart; it writes only `shops/<shop>/sweep/` (`latest/`: answers.json, `<check>.live.keys` / `.draft.keys`,
  store.json, `groups/<id>.keys`; `prev/` the run before; `selection/` a run with a selection, compared with
  nothing) and refuses while the shop is busy (exit 2) without
  taking the lock. `--decline` (the owner's no, `sweep/decisions.jsonl`) is run only on his no; `--confirm <group>` is a step
  of a resend he already approved, no question of its own (it sends nothing). What each result means and what to do: [SWEEP.md](SWEEP.md), skill `sweep`.
- **`shopify_catalog.py`**, the store itself (Admin API, read only, `WRITES = False`; one query a command, a page of
  100): what the store holds now, after an action or when our ledger and the store may disagree (`store_diff.py`
  compares every field).

Exit codes, the same for these read tools: 0 done; 1 a ref that names no product or several (named on stderr,
never "the first"), a broken shop or job file (`LedgerError`, the file and line named), `check`: a line not ok;
2 usage. Their own after 2: `job.py watch` 3-9 (JOB_AGENT.md), `shopify_catalog.py` 3 the store not configured,
4 the catalog cannot be trusted. `prepared_diff.py` keeps diff's: 1 differences listed, 2 a missing or broken file.

## Conventions

- **Typed calls.** Use the typed client methods (`api.search()`, `api.product_details()`, `api.listing()`, ...) and
  the shapes in `naver_types.py`; guard every `X | None` field (`product["reviews"]`, `product["variants"]`, names).
  Run mypy on what you write (see COLLECT.md, Response types). Rules: server/docs/DEVELOPMENT_RULES.md R-TYPE.
- **Sequential by default.** The server keeps one Chrome per proxy
  (`config.NAVER_SHOPPING_BROWSER_SLOTS = 1`), and box calls serialize on that
  Chrome's lock. Parallel calls just queue up inside the server (cheroot has
  16 threads) and make blocks more likely. Add a pause (`--delay`) for long
  runs.
- **Lean on the server cache.** A repeat call within the TTL is free. TTLs are
  in `server/naver_shopping/cache_config.py`, from 2 h for search to 7 d for
  the category list. `/products/details` and `/products/reviews` share one
  cached product record (`api._record`), so calling reviews after details
  costs no extra fetch.
- **Status handling** (`routes.call`):
  - `404`: the entity does not exist. Skip it and log it.
  - `400`: the input is wrong. Fix the script; do not retry.
  - `502`: blocked or an upstream failure. Back off. The client retries twice
    (10 s, 30 s).
  - `500`: a server parser bug. Report it.
  - Read timeout: the server is still working. Do not retry blindly, because
    the retry would queue duplicate work behind the same Chrome.
  - Connection errors: the client retries only a failure to open the
    connection (`ConnectTimeout`, or refused / DNS). requests also raises
    `ConnectionError` for a dropped connection or a read timeout mid-body,
    after the request was sent; those are raised, not retried.
- **Pagination.** Use `client.pages()`. It increments `page` until `next` is
  null or `results` is empty, stops at the schema cap (500 for
  `/products/reviews`, 25 for `/keywords/rank`, also under the
  `/naver-shopping/` prefix), and treats a 400 whose `errors` name `page` as
  the end once a page was yielded; any other 400 raises. It never follows
  the absolute `next` URL. The server builds that URL from its own request
  host, which is wrong behind a proxy.
- **Config from env, no secrets in files.**
  - `NAVER_API_URL` (default `http://localhost:8000`)
  - `NAVER_API_READ_TIMEOUT` (default 900 s; the connect timeout is 5 s)
- **Naming.** One script per job, with an argparse CLI. Module names must not
  collide with server top-level modules (`config`, `cache`, `routes`, `main`,
  `run`, `browser_client`, ...), because pytest puts `server/` on `sys.path`.
- **Style.** Follow the server's style:
  - a module docstring that says why;
  - `# ---- section ----` banners;
  - `print("<script>: ...")` with a prefix;
  - type hints in new and changed code, checked by mypy (R-TYPE-5; the server stays untyped, R-STYLE-3).

## History

- 2026-11-16: split from scripts/README.md (history: `git log --follow scripts/README.md`); the backup
  (`state_backup.py`, the owner) and the shared files (`shop_files.py`) added the same day; then naming a product
  by a ref and the shop fixture (the owner's five tools), and Reading the shop by hand (`shop_view.py` show / query /
  ledger / history / check, `prepared_diff.py`, `shopify_catalog.py`'s CLI).
