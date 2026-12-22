# Muster – offline 40K army list builder (unofficial)

Personal-use Progressive Web App with current **Munitorum Field Manual** points, laid out like New Recruit.
Static files only (no CDN; optional free Supabase backend for accounts + list sync); works offline once loaded. Not affiliated with Games Workshop –
faction names/artwork are © Games Workshop and are mirrored here for personal use only.

```
app/                    the PWA (deploy this folder)
  index.html  manifest.webmanifest  sw.js
  css/app.css  js/core.js (pure logic, UMD)  js/app.js (UI)  js/sync.js (accounts + sync)  js/config.js
  icons/  assets/factions/ (MFM artwork, 30 factions)  data/{points,version,winrates}.json
scraper/                fetch_mfm.py · fetch_grimslate.py · fetch_winrates.py · fetch_images.py · build_data.py
supabase/schema.sql     table + row-level security for accounts/sync
scripts/refresh.sh      one-command, fail-safe refresh
tests/                  node:test unit tests + jsdom smoke tests + refresh fail-safe test
.github/workflows/refresh.yml   daily refresh + GitHub Pages publish (prepared, not pushed)
```

## Use locally
    make serve            # = cd app && python3 -m http.server 8765  ->  http://localhost:8765/
    make test             # cd tests && npm install (once) && npm test

## Data sources and merge
| Source | Used for | Notes |
|---|---|---|
| MFM (mfm.warhammer-community.com) | **all legal points**: units (cost tiers per copy), wargear add-ons, enhancements, detachment points, Muster battle sizes | primary; Next.js RSC payload |
| GrimSlate | stratagems, detachment rules, enhancement text, unit keywords/roles, **unit compositions + wargear options/default loadouts**, **datasheets: unit stats (M T Sv W Ld OC + invuln), ranged/melee weapon profiles, abilities, weapon-keyword glossary** (never points); DP for detachments MFM lacks | secondary; MFM always wins; GrimSlate-only detachments are listed under "Not in current MFM" and warn (the source name is never shown in the app), except for the codex-override Adeptus Astartes factions, where they are pre-codex leftovers and dropped |
| listhammer.info | Meta Win Rates tab | server-rendered `__NUXT_DATA__` from `/stats[?range=4weeks\|dataslate][&includeRtt=true]` (6 views) and `/factions/<slug>[?includeRtt=true]` (This Weekend detail + recent lists, split into `app/data/meta-lists/<slug>.json`); robots.txt is re-read every run and `/api/`, `/players/`, `/events/`, `/list/` are never touched. The scraper reads the window label from either the old "This Weekend Meta Breakdown" heading or the Dec 2026 "40K Meta Breakdown / This Weekend · dates" layout |

`build_data.py` merges `data/mfm.json` + `data/grimslate.json` into `app/data/points.json` (compact keys), writes
`app/data/version.json` (MFM version, fetched_at, content hash, win-rate hash) and copies `data/winrates.json`.
Datasheets go to a separate `app/data/datasheets.json` (own `datasheets_hash`, plus GrimSlate's own data date
`data_version`, e.g. 2026-10-07, shown in the footer) so profile/text changes never trigger the points-change banner.
They are re-fetched by the same daily refresh; the refresh refuses to publish if fewer than MIN_DATASHEETS (1000)
units have datasheets. Units missing in GrimSlate (Titans, Kaius Konorius, generic Soul Grinder) show "no datasheet".

### Codex override (Space Marines, 11th edition)
`scraper/overrides/space_marines_codex/*.txt` is a hand transcription of the Space Marines codex (army rules,
15 detachments with rules/stratagems/enhancement text, 85 datasheets incl. wargear options + composition).
`python3 scraper/codex_parse.py` compiles it to `scraper/overrides/space_marines_codex.json` (committed);
`build_data.py` applies it after the GrimSlate merge (`scraper/codex_override.py`), so it survives the daily refresh
and beats GrimSlate for Space Marines and the generic Adeptus Astartes units/detachments of Black Templars, Blood Angels,
Dark Angels, Deathwatch and Space Wolves. MFM still owns all points, unit/detachment names, enhancement names/points
and detachment unit restrictions; units are matched by name. Report: `data/codex_report.json`.
`scraper/overrides/sm_chapter_detachments.json` (same schema, hand-entered from the Warhammer 40,000 app data of
30 Sep 2026 + Warhammer Community 16 Sep 2026) adds the detachments the codex does not cover: Champions of Fenris,
Saga of the Beastslayer, Saga of the Great Wolf (Space Wolves) and Deathwatch Support.

### Warhammer 40,000 app detachment layer (all armies)
`scraper/overrides/gwapp_detachments.json` holds every detachment's rule, stratagems (name, CP, category,
WHEN/TARGET/EFFECT) and enhancement text from the Warhammer 40,000 app data (via 40k.app; version + release date in the
file). `build_data.py` applies it last (`scraper/gwapp_override.py`), after GrimSlate and the codex override, so the
newest published text wins on every daily refresh; points, DP, detachment lists and enhancement names/costs stay MFM.
Refresh it with `python3 scraper/fetch_gwapp.py /tmp/gwapp` (headless Chrome; the site blocks plain HTTP) then
`python3 scraper/gwapp_compile.py /tmp/gwapp <app version> <release date>`. Report: `data/gwapp_report.json`
(detachments not found in the app, unmatched enhancements, app-vs-MFM enhancement cost differences).

## Refresh
    make refresh          # = scripts/refresh.sh
1. MFM → temp file; must have ≥ MIN_FACTIONS (25) factions and ≥ MIN_UNITS (1400) units, else **abort, old data kept, exit 1**
2. GrimSlate → temp; failure keeps the previous grimslate.json
3. faction artwork (existing images kept on failure)
4. listhammer win rates → temp; needs ≥ 20 factions / 15 with matchups and the default view, else previous winrates.json (and meta-lists/) kept
5. build into a temp dir, re-check, then atomically move into `app/data`

Individual steps: `python3 scraper/fetch_mfm.py` (~45–70 s), `fetch_grimslate.py` (~3 min), `fetch_winrates.py` (~50 s), `fetch_images.py`, `build_data.py`.

### Points guard (independent MFM audit)

    make audit            # needs Chrome + pip install websocket-client beautifulsoup4 lxml

The Munitorum Field Manual is the only points source (units, sizes, wargear, enhancements, detachment DP - Space Marines
and chapters included). `audit/` re-checks that, sharing no code with `scraper/`:
`mfm_dump.py` renders every live faction page in headless Chrome (Legends shown), `mfm_parse.py` reads the DOM, and
`check_points.js` prices everything through the app's own `core.js` (every size of every cost tier incl. 1st-to-Nth
copies, add-ons, each MFM wargear line, every loadout option that grants a priced weapon x the copies its text names,
enhancements, DP, Legends flags, units missing on either side, plus 3 random end-to-end unit totals per faction).
The daily workflow runs it after the tests; any mismatch fails the run before the data commit and the Pages publish.
Known, reported-only: Imperial Agents' second price list "Every model has the Imperium keyword" (allied Agents) is not
used because Muster has no allied-Agents mode; GrimSlate-only detachments (not in the MFM) are flagged in the app.

### Core stratagems

`scraper/fetch_core_strats.py` reads the ten 11th-edition Core Stratagems (Core Rules section 15) from Wahapedia's
reproduction of the GW Core Rules (https://wahapedia.ru/wh40k11ed/the-rules/core-rules/); the refresh keeps the last
good copy and falls back to the transcribed `scraper/overrides/core_stratagems.json`. They ship in
`app/data/datasheets.json` as `core_st` and show in the Stratagems card and in each unit's "Stratagems for this unit"
box (keyword-filtered by their TARGET line, like detachment stratagems).

### Core Rules (searchable)

`scraper/fetch_core_rules.py` scrapes Wahapedia's reproduction of the 11th-edition Core Rules and Rules Appendix
(https://wahapedia.ru/wh40k11ed/the-rules/core-rules/ and .../rules-appendix/, allowed by robots.txt) into
`app/data/core_rules.json`: a flat list of sections (book > part > chapter > section > rule / ability / stratagem, with
rule numbers) holding sanitized HTML (lists, tables, rule boxes, FAQ/errata Q&A), plus source URLs, the GW "last
updated" date, fetch time and a content hash. The daily refresh rewrites it only when the hash changes and keeps the
previous copy when a scrape fails or looks incomplete (needs 250+ sections, 150k+ characters and key rules such as
Lethal Hits / Deep Strike / Fire Overwatch). The Core Rules view (`#/rules`; on phones via the "My Lists | Core Rules" switch on the Lists page)
searches it in the browser with ranked heading matches, highlighted snippets and a collapsible table of contents; the
service worker precaches it for offline use.

## In the app: loadouts
Unit options panel shows a New Recruit-style tree from GrimSlate compositions: each model type with its count
(upgrade models such as "Intercessor w/ Grenade Launcher" trade with their base model, min/max incl. size-dependent
maxima), fixed weapons, and each weapon slot as radios (one per model), checkboxes (optional) or counters (multi-model).
Defaults come from GrimSlate's default choices. Options whose name/weapon matches an MFM wargear cost
(e.g. Macro Plasma Incinerator +10) are priced automatically from the MFM. Roster rows and all exports show loadout lines
("1x Intercessor Sergeant: Bolt pistol, Bolt Rifle, Close combat weapon"). Loadout problems are warnings, not errors.

## In the app: list-building rules
* **Multiple detachments**: every selected detachment's rule, enhancements and stratagems are shown, grouped under
  its name (Detachment panel, Configuration card, unit Stratagems, Stratagems export).
* **Detachment-locked units** (`u.req`): neither source has an explicit field, so `build_data.py` derives it from
  the MFM page's named sub-groups (e.g. World Eaters "BLOOD LEGIONS"), the GrimSlate faction keyword, and the
  detachment whose rule names that group. Currently: Blood Legions → Khorne Daemonkin, Plague Legions → Tallyband
  Summoners, Scintillating Legions → Changehost of Deceit, Legions of Excess → Carnival of Excess. Hidden in the
  catalog unless the detachment is selected (toggle shows them greyed); an error if the detachment is removed.
* **Leaders / Support** (MFM "Leader"/"Support" lists), modelled on New Recruit: an "Attached to" group in the
  character's panel lists only eligible bodyguards in the list (size, points and loadout; wargear that differs between
  identical candidates in bold; filled slots disabled with the reason). Attached characters sit inside the bodyguard's
  roster card with a combined Σ points chip and a combined datasheet; detach with the ⛓✕ button, by swiping a row left
  on a phone (Duplicate / Unlink / Delete) or by choosing "Not attached". List option "Attached characters in their own
  category" keeps them in the Character section. One Leader + one Support per bodyguard, "Attached to: …" in exports.
* **Datasheets** (New Recruit "Profiles"): unit panel, catalog preview (eye) and the roster eye icon (popup; full-screen
  sheet on phones) show the stat line, weapon tables with the current loadout highlighted (count per weapon) and other
  options dimmed, core/faction/datasheet/wargear abilities, Leader/"can be joined by", keywords, faction keywords and
  MFM points; eye icons beside loadout options show just that wargear's profile.
* **Enhancements**: keyword restrictions parsed from the text ("WORLD EATERS INFANTRY model only", "(excluding …)"),
  each once per army, one per attached unit, the battle-size limit, no Epic Heroes (unless the text names them).
  Restrictions whose wording can't be mapped to keywords fall back to the basic rules.

## In the app: points updates
On start the app shows cached data (IndexedDB) immediately, then fetches `data/version.json` network-first.
If the hash changed it downloads the new `points.json`, recalculates every saved list and shows a banner:
which lists changed (old → new total, per unit/enhancement/detachment) plus all unit/enhancement/detachment
changes. Offline it keeps using the cached data; the service worker also serves the last data files.
Saved lists live in localStorage on the device (export/import JSON to move them).

## Accounts & sync (Supabase, free tier)
Free accounts with automatic cloud sync of saved lists. Plain `fetch` to Supabase's REST APIs – no SDK, no CDN.
* **Config**: `app/js/config.js` (`SUPABASE_URL`, `SUPABASE_ANON_KEY` – public client values; row-level security
  protects the data). Leave both empty and the app runs exactly as before: local-only, no sign-in.
* **Database**: run `supabase/schema.sql` once in the Supabase SQL Editor (idempotent): table `lists`
  (`id`, `user_id`, `data` jsonb, `updated_at`, `deleted`; PK `(user_id, id)`), RLS on, own-rows-only policies.
* **Auth** (`js/sync.js`, GoTrue REST): sign up, sign in with password, forgot password (`/recover` → email link →
  "Set a new password"), refresh-token renewal before expiry, sign out. When configured, every page shows the
  sign-in / create-account screen until signed in; share links and the Meta tab resume after signing in. The session
  is kept in localStorage, so the app stays signed in and works offline.
* **Sync**: every create / edit / rename / delete / import saves locally, then upserts to `/rest/v1/lists`
  (debounced 1 s, `Prefer: resolution=merge-duplicates`). Deletes are soft (tombstones) so other devices drop them.
  Pulls on sign-in, app open, window focus / tab visible, coming back online and every 60 s while visible.
  Merge is last-write-wins per list on its `updated` time (`MusterCore.mergeLists`, unit-tested). Lists made before
  the first sign-in are uploaded to the account; offline edits stay pending and upload when back online. Signing in
  with a different account parks the previous account's local lists under `muster.stash.<id>` (nothing is mixed).
  Header cloud icon: green = synced, blue = syncing, grey = offline, red = error (tooltip has details); click it
  for the account / Sync now / Sign out dialog.
* **Auth settings** (Supabase → Authentication): Site URL and Redirect URL `https://disclamier.github.io/muster/`.
  Email confirmation OFF = friends can sign up and use it instantly; ON also works (the confirmation link signs them in).
* **Keep-alive**: free projects pause after ~7 idle days; the daily workflow pings `/rest/v1/lists` with the anon
  key (repo secrets `SUPABASE_URL`/`SUPABASE_ANON_KEY` or `config.js`). Non-fatal.

## Deploy (GitHub Pages) – prepared, not pushed
This folder is already a git repo (branch `main`, one local commit, no remote). What gets committed:
`app/` (the whole site incl. `app/data` and faction art), `scraper/`, `scripts/`, `tests/`, the workflow, and
`data/build_stats.json`. Raw scraper output (`data/mfm.json`, `data/grimslate.json` ~11 MB, `data/winrates.json`,
logs, `raw/`) is git-ignored: the workflow regenerates it, and keeps the last good copy in the Actions cache.

1. Create an empty GitHub repo (public = free Pages on any plan; private Pages needs a paid plan) and push:
   `git remote add origin https://github.com/<user>/<repo>.git && git push -u origin main`.
2. Repo → Settings → Pages → *Build and deployment*: **Source = GitHub Actions**.
3. Settings → Actions → General → *Workflow permissions*: **Read and write permissions**.
4. Run *Refresh points & publish* once from the Actions tab (workflow_dispatch). It then runs at 09:37 UTC
   (04:37 CDT / 03:37 CST) on Sunday and Tuesday–Saturday, plus Monday 09:30 UTC (04:30 CDT / 03:30 CST)
   so the Meta tab picks up weekend tournament results after they land: restore cached scrapes →
   `scripts/refresh.sh` → tests → commit changed `app/data` → publish `app/` to Pages. The Monday
   03:30 CST run fails if listhammer win rates were not refreshed, and if the published Meta dates do
   not match that run's scrape.
   Every push to `main` re-runs tests + publishes (no scrape).
5. Open `https://<user>.github.io/<repo>/` on the phone and "Add to Home Screen" / "Install app".

Fail-safe behaviour (covered by `tests/refresh_failsafe.sh`):
* MFM scrape fails / looks incomplete → refresh exits 1 before rebuilding; `app/data` untouched.
* GrimSlate fails → previous `grimslate.json` (cache) is used; if there is none at all → exit 1, `app/data` untouched.
* listhammer fails → previously published win rates are kept, except the Monday 03:30 CST run, which fails if Meta
  stats were not refreshed or the published win-rate dates do not match that run's scrape.
* Built data must pass sanity checks (factions, units, ≥1000 units with loadouts, ≥100 detachments with stratagems).
* Same content hash as the published data → nothing is rewritten or committed (no daily 2 MB churn).
* The refresh step may fail without failing the job; the tests then run on whatever is on disk. If tests fail,
  nothing is committed and the site is not redeployed (the previous deploy stays live).
Note: GitHub pauses scheduled workflows in a repo with no activity for 60 days; re-enable from the Actions tab.
All asset paths are relative, so the app works from a sub-path. Any static host works the same way: upload `app/`.

## mfm.json
{source, fetched_at (UTC), source_version ("v1.5"), language, elapsed_seconds, errors[],
 factions:[{id (slug), uuid, name, url, version,
   units:[{name, id, legends, source_group?, points_change? ("increased"/"decreased"),
           costs:[{models, points}]                # first tier = what you pay for your 1st copy
           cost_tiers:[{label, from_unit, to_unit|null, costs:[{models, points, change?, label?}]}],
           wargear_costs?:[{name, points, per_item}], leader_of?:[], support_for?:[], changes?:[]}],
   detachments:[{name, id, detachment_points, force_dispositions[], restrictions?, support?, changes?,
                 enhancements:[{name, points, change?}]}],
   enhancements:[{detachment, name, points}]}]}
`change` = delta vs previous MFM as shown by the site (e.g. -10). `label` is kept when the site lists a
composition instead of "N models" (models is then summed from the label; null for add-ons like
"+ 1 Tidewall Defence Platform").

## grimslate.json
{source, fetched_at, factions:[{id, name, source_roster, url,
   detachments:[{name, detachment_points, force_disposition, unique_tag, rule{name,text},
                 enhancements:[{name, points, is_upgrade, text}],
                 stratagems:[{name, cp, phase, turn, type, text}]}],
   units:[{name, keywords, faction_keyword, costs:[{models, points}], model_constraints{minModels,maxModels},
           composition:[{name, min, max, fixed[], upgrades_from, max_at_size, add_on,
                         options:[{slot, default[], min_total, max_total, optional, options:[{name, max, grants[], text, max_at_size}]}]}],
           unit_wargear_options:[slot…], wargear_costs:[{item, points, match_names}]}]}],
 comparison_with_mfm:{dp_disagreements, dp_filled_from_grimslate, enhancement_disagreements,
                      detachments_missing_in_grimslate, detachments_only_in_grimslate}}

## winrates.json
{source, source_url, date_range{label, dates}, ranges{weekend, 4weeks}, notes, fetched_at, dispositions_4weeks[],
 factions:[{name, slug, url, mfm_id, win_rate, games, wins, losses, players, x0, x1, event_wins, event_count, overrep,
   last_4_weeks{win_rate, games, players, x0, x1, top4, event_wins, overrep}, overall_6mo{win_rate, games},
   weekly[{week, win_rate, games}],
   detachments[{name ("A | B" combination), parts[], win_rate, games, wins, losses, players, field_pct, mfm[{faction, name, src}]}],
   detachments_single[{name, win_rate, games, wins, losses, players, mfm}]   # derived: sums combos containing it
   matchups[{opponent, opponent_mfm_id, opponent_slug, win_rate, games, wins, losses, avg_diff, go_first{win_rate, games, avg_diff}}],
   dispositions{name: players}}]}
