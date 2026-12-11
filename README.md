# IR Lab (CS301)
Compare Boolean, TF-IDF + cosine, BM25 and Hybrid retrieval side by side, with Precision/Recall/MAP evaluation.

Run the app:     python main.py          (live search, 4 models, highlighting, sample queries)
Run the report:  python run_report.py   (writes results.txt)
Run the tests:   python tests.py              (61 checks incl. random-query fuzzing)
                 python tests_readers.py      (79 checks: every file format, Arabic, OCR, archives, corrupt files)
                 python tests_library.py      (59 checks: persistence, incremental sync, retry, watcher, corruption recovery)
                 python tests_arabic.py       (73 checks: Arabic stemmer, clitics, broken plurals, spelling correction)
                 python tests_i18n.py         (53 checks: Arabic tables, sentence patterns, right-to-left mirroring helpers)
                 python tests_gui_smoke.py    (headless check of every GUI callback)
                 python tests_gui_strict.py   (40 checks with a strict fake tkinter: typos, bad colours, pack/grid mixing, buttons wired, icons, banner, toast)
                 python tests_accounts.py     (100 checks: users, roles, permissions, login lockout, activity log + hash chain)
                 python tests_admin_gui.py    (103 checks: sign-in / setup / forced password change, Admin tab, permission wiring, idle sign-out)
                 python tests_diagnostics.py  (114 checks: health checks, self-repair, backups, tamper / corruption / offline-drive cases)
                 python tests_libui.py        (91 checks: the library inside the app - folders, background sync, watcher, Library tab, permissions, restart, damaged database)
                 python tests_health.py       (97 checks: Admin > Health, header chip, repairs / backup / support bundle from the screen, permissions, the 'How IR Lab works' page)
Build the exe:   build_exe.bat          (Windows, needs Python + internet; uses `python -m PyInstaller`)

## New in v6D: new look + Arabic interface (`theme.py`, `i18n.py`, `i18n_ar.py`)
- **Look:** calmer blue palette, a tab bar with an underline on the open tab (`theme.Nav`, same API as `ttk.Notebook`), bigger search box with a focus ring, taller table rows, flat scrollbars, regenerated icons (`tools/make_icons.py`, new `globe` icon).
- **Who is signed in is visible:** the header chip and the line under the header are gold for an administrator, teal for an editor, slate-blue for a viewer.
- **Language button** (globe chip in the header, also on the sign-in screen): English <-> Arabic. The choice is saved (`%APPDATA%\\IRLab\\ui_lang.json`) and the program restarts itself to mirror every widget. For a quick look without saving: `set IRLAB_LANG=ar` then `python main.py`.
- **How Arabic works:** `i18n.install()` wraps a few tkinter calls so texts are looked up in `i18n_ar.WORDS` / `PATTERNS` and pack / grid / anchor / justify / icon side are mirrored. English = nothing patched. A text that is not in the tables simply stays English: to translate one more thing, add one line to `i18n_ar.py`.
- Documents, titles and what the user types are never translated. The activity log and the benchmark report text stay English on purpose (they are records / technical tables).
- `python tests_i18n.py` (53 checks) covers the tables and the mirroring helpers.

## GUI tips
- Results update while you type (untick "live search" to search on Enter only). Sliders/checkboxes re-run instantly.
- Pick a sample query from the drop-down: its relevance judgments are loaded (green rows, P/R/F1 under each list).
- Click a result: ranking explanation + document with query words highlighted. Double-click = mark relevant.
- Boolean: AND OR NOT ( ) in any letter case, "quoted words" = exact phrase; words side by side = AND; stop words are ignored.
- Sliders: click/drag or mouse wheel. Typos in a query are flagged with a suggestion. Arabic documents show right-to-left.
- Benchmark tab runs automatically the first time you open it.
- **F1 or the ? button opens "How IR Lab works"** (ten short topics, English / Arabic). Ctrl+L focuses the query box, Esc clears it. "Open folder..." (Ctrl+O) adds a folder of documents of any type to the library (+ optional qrels.json at its top).

## New in v6, Part 6C: the Health screen and the "How IR Lab works" page (`health_ui.py`, `howitworks.py`)
- **Header chip** (administrators only): *Healthy* (green), *N warnings* (amber) or *N problems* (red), from the start-up check and then from every check run on the Health screen. Click it = open Admin > Health. Problems a successful repair already solved are not counted.
- **Admin > Health** (needs *Manage users*; the section is not shown to someone who may only read the activity log):
  - Opens by itself with a full check the first time. Big headline (*Everything looks healthy* / *2 warnings to look at* / *1 problem needs attention*), four tiles (Problems, Warnings, Notes, Passed), and one line per check: status, area, English title and **Arabic title**. Problems come first; *Show problems only* hides the rest.
  - **Details panel** for the selected line: what was found, what to do, and - when the program can fix it - a button with a one-sentence explanation of what it will do.
  - **Check now**, **Fix what can be fixed** (lists every repair first and asks; your documents and folders are never touched; a backup of the library is saved before it is changed; afterwards the checks run again and a before / after summary is shown), **Back up now** (library.db + accounts.db into `backups/`, last 5 of each kept), **Support bundle...** (the zip from Part 6A: report, library events, capabilities - no document text, no accounts; it can mention file names), **Copy report** (plain text, user name hidden), **How this works** (opens the matching help topic). Repairs that rebuild or compact the database ask before they run.
  - **Never freezes the window**: checks, repairs, backup and bundle run in a worker thread; the screen takes results from a queue every 150 ms; buttons are greyed while a job runs; a second request is politely refused; repairs wait while the library is syncing; an error inside a job becomes a message plus a failed entry in the activity log. If the Admin tab is rebuilt while a job runs (a permission changed) the result is still taken and the new screen shows it.
  - **Logged**: manual checks, every repair (with its result), backups and bundles are written to the activity log as `health.*` (the *Settings & system* filter shows them). The automatic first check is not logged.
- **How IR Lab works** (F1, the ? button, or the Health screen): ten topics - the big picture, reading files, the library, words / index / the four methods, Arabic and typos, measuring quality (P, R, F1, MAP), people and the activity log, health and self-repair, where your data lives, using the screens. English and Arabic with one switch; a strip at the top shows the path of a document (files > readers > library > index > four methods > results) and lights up the step of the open topic. The first topic and the data-folder topic show the real number of documents and the real folder. The old text that said "110 documents" is gone.
- The page is plain data (`howitworks.SECTIONS`) and the tests compare its numbers with the program's real defaults (lock-out 5 x 5 min, idle 30 min, 5 backups, watcher 5 s, 3 retries), so the text cannot drift away from the program unnoticed.
- Small fixes found on the way: the *tkinter* and *program modules* checks no longer report a failure when a module is loaded without a spec (they treat "already loaded" as present); the fake tkinter now destroys children recursively like real Tk, which the tests needed.
- Honest limit (same as Parts 4-6B): tested on the strict fake tkinter with real threads, real files and the real diagnostics, not on a real screen. Please open `python main.py` once on Windows, open Admin > Health and the F1 page, and send a screenshot of each.
- **Part 6 is now complete.** Next: Part 7 = build the exe and the final test.

## New in v6, Part 6B: the library inside the app (`libsvc.py`, `libui.py`, changes in `app.py`)
- **The app now searches the library** (Part 2), not a fixed `docs/` folder. First run: the 110 sample documents (+ `qrels.json`) are *copied* into `workspace/sample_docs` and registered as the first source, so the program is never empty and a one-file exe never points at its temporary folder. An administrator can remove that source; it does not come back.
- **Start-up** (about 10 ms for a normal library): quick self-check + housekeeping (Part 6A) -> documents come from the database, no file is read -> in the background the library looks for changes and builds the search index, so the first search is instant.
- **Never freezes the window**: syncing, re-reading and building the index run in worker threads. The window only takes finished results from a queue every 300 ms and swaps the new documents in (header counter, sample chips, spelling tables and the visible results update by themselves). Searching keeps working while a sync runs.
- **Library tab** (needs *Open folders / sync library*, so editors see it too, not only admins): four tiles (documents, files read, need attention, last update); the list of folders with status (Online / Offline), files, problems and last read; **Add folder...**, **Sync now**, **Re-read** (asks first), **Remove** (asks first; files on disk are never touched), progress line with **Cancel**, and a switch *Watch the folders and update by itself* (every 5 s, remembered between runs). The right-hand list switches between *Needs attention* (plain reason per file, double-click for details, **Retry failed**), *Duplicates* and *Recent events*.
- **Safe by design**: an unplugged drive shows *Offline* and keeps its documents; a file still being written waits; a file that keeps failing does not wake the window every few seconds; two syncs never run at once; an error inside a job becomes a message plus an entry in the library event log, and the next job works; closing the window stops every thread; a destroyed `library.db` is set aside at the next start, rebuilt from `sources.json` and read again.
- **Activity log**: Add folder, Sync, Retry, Re-read, Remove folder and the watcher switch are logged (`library.*`); refused attempts by a viewer are logged as *Refused*.
- Ctrl+O / *Open folder* now means *add a folder to the library* (it used to replace the loaded documents). An empty library tells the person what to do (administrator: open the Library tab; others: ask an administrator).
- Small changes elsewhere: `Library.get_meta / set_meta / syncing`, `Session.flags / build_for / adopt`, white versions of the *alert* and *refresh* icons, tabs are now compared by identity instead of position (Simple, Advanced, Benchmark, **Library**, Admin).
- Honest limit (same as before): tested on the strict fake tkinter with real threads and real files, not on a real screen. Please open `python main.py` once on Windows, add a folder with a few PDFs / Word files and send a screenshot of the Library tab.

## New in v6, Part 6A: diagnostics and self-repair (`diagnostics.py`, no GUI yet)
- `python diagnostics.py [workspace] [--fix] [--auto] [--json]` prints a health report (exit code 0 healthy, 1 warnings, 2 failures); `--fix` repairs what can be repaired, `--auto` only the housekeeping.
- **What it checks** (10 groups): Python / tkinter / SQLite, workspace writable + free disk space, optional components (OCR, Arabic OCR, PDF, LibreOffice, chardet - a warning only when the library actually holds files that need them), `library.db` health + bookkeeping, `sources.json` safety copy, every source folder (offline / unreadable / never read), documents (failed, new / changed / deleted since the last sync, duplicates, name-only), `accounts.db` + an active administrator + the activity-log hash chain, the search engine (index builds, all four models answer, a document is found by its own title, qrels match the documents), history.json, program modules.
- **What it repairs by itself**: re-sync / retry failed files, drop inconsistent rows and re-read them (backup first), compact the database (backup first), rebuild a damaged `library.db` from the saved source list, rewrite `sources.json`, delete leftover `.tmp` files and damaged copies older than 30 days, reset a damaged `history.json`.
- **What it never does**: touch your documents or source folders, delete users or activity-log rows, "repair" a tampered activity log (that would hide who changed it), delete documents of an unplugged drive, or repair a damaged `accounts.db` silently. These are reported with the exact next step.
- `Diagnostics(...).self_heal()` is the start-up call (quick check + housekeeping only); `.repair(report, only=, auto_only=, dry_run=)`, `.fix_and_verify()`, `.backup()` (last 5 kept in `workspace/backups`), `.bundle(path)` (zip for a support request: report + library events + capabilities, never document text or users) and `Report.text(redact=True)` (hides the user name in paths) are ready for the Admin screen.
- Every finding has an Arabic title (`Finding.title_ar`) for Part 6B.
- The checks run from the command line, at start-up (quick check + housekeeping, Part 6B) and from **Admin > Health** (Part 6C).

## New in v6, Part 5B: sign-in, Admin tab, permissions in the app (`admin_ui.py`)
- **Sign-in screen** fills the window until someone signs in. First run = "create the administrator" (live password checklist). Temporary password (new user / admin reset) = must pick a new one before entering. Caps Lock warning, show/hide password, the error says how many misses lock the account.
- **Where the data lives**: `workspace/accounts.db` next to the program, or `%APPDATA%\IRLab` when the program folder is read-only (e.g. Program Files). The path is shown in Admin > Settings with the emergency command ready to copy.
- **Header chip** with your name and role: Change password, Sign out.
- **Permissions are enforced in the app**: no Search = boxes greyed out with the reason; no Read documents = you see which documents match but not their text; Export / Open folder / Benchmark buttons and menu entries are greyed out, the Benchmark tab is hidden; Ctrl+E / Ctrl+O are refused with a toast and logged as "Refused". Changes an admin makes apply at once.
- **Admin tab** (only with Manage users or View activity):
  - *Users*: list with role, status (Active / Online / Locked / Disabled / Must change pw) and last sign-in; detail panel with full name, role, a tick list of permissions (ADDED / REMOVED marks show differences from the role), Save, Reset password (one-time temporary password + Copy), Unlock, Sign out now, Disable / Enable, Delete (both ask first). You cannot delete or disable yourself, and the last administrator cannot be demoted.
  - *Activity*: four summary tiles (events, sign-ins, failed sign-ins, refused actions), filters (text, user, action group, period, failures only), 200 rows per page, double-click for the full entry, Export CSV, Check integrity (names the first edited entry), Delete older than 30-365 days (admins only).
  - *Settings*: log searches on/off, idle minutes, wrong passwords before lock, lock minutes.
- **Logged from the app**: explicit searches (Enter, Search button, sample chip, "Did you mean"), exports, saved reports, opened folders, benchmark runs, refused actions. Live typing is not logged.
- **Sign-out**: after the idle limit (no key / click), when an admin disables the account, resets its password or presses "Sign out now" (checked every 20 s), and when the window is closed.
- `accounts.py` additions: `session_state()` (checks a session without counting as activity) and `usernames()` (for the log filter).
- Honest limit (same as Part 4): tested on the strict fake tkinter, not on a real screen. Please open `python main.py` once and send a screenshot of the sign-in screen and the Admin tab.

## New in v6, Part 5A: accounts, permissions, activity log (`accounts.py`, no GUI yet)
- **Separate database** `<workspace>/accounts.db` (a library rebuild never touches users). Standard library only.
- **Passwords**: PBKDF2-SHA256 + salt, never stored in clear; min 8 chars, common/own-name passwords refused; `generate_password()` for admin resets. First run: `create_first_admin()` (only when there are no users).
- **Roles**: viewer (search, read) < editor (+ export, benchmark, manage docs) < admin (everything). Per-user **grant / deny** of single permissions (admins cannot be restricted). Changes apply to open sessions at once.
- **Login**: case/space-insensitive names (Arabic and full-width letters too), 5 wrong passwords lock the account 5 min (unknown names are locked the same way, nothing leaks), idle timeout 30 min, forced password change after an admin reset or on a new account, wrong username costs the same time as a wrong password.
- **Safety rails**: the last active admin can't be deleted/disabled/demoted, nobody deletes themselves, disabling or resetting a user ends their sessions, a damaged `accounts.db` is set aside and setup starts again. Emergency: `python accounts.py reset-admin <workspace> <username>`.
- **Activity log**: logins, failures, searches (switchable), exports, user changes and refused actions. Each row is chained to the previous one by SHA-256, `verify_log()` finds edited / deleted rows; purge keeps an anchor so the chain still verifies. Filters (user, action prefix, ok, dates, text), paging, summary numbers, CSV export for Excel (formulas neutralised).

## New in v6, Part 4: modern interface
- **Icon set** (20 line icons, one stroke weight, 3 sizes for 100 / 150 / 200 % screens) is embedded in `icons_data.py` - no image files, no Pillow needed at run time. Regenerate / preview with `python tools/make_icons.py` (+ `--sheet sheet.png`, needs Pillow).
- Every button, tab, the header help button, the best-match card and the hint line carry an icon; the selected tab's icon turns indigo.
- **Search bar** (`theme.SearchBar`): magnifier, borderless field, **x** clear button that appears only when there is text, indigo border on focus. The old Clear button is gone from the Simple tab.
- **"Did you mean ...?" banner** (`theme.Banner`) in both tabs: click it to run the corrected query (Part 3's `out["suggest"]`).
- **Toast** (`theme.Toast`): small dark message bottom-right for "copied", "saved", "loaded N documents" instead of changing button labels.
- Simple tab: hover highlight on results, **Up / Down** arrows in the search box walk through the results.
- Spelling tables are built in a background thread 0.4 s after start-up (and after opening a folder), so the first typo is answered instantly.
- Design tokens (`theme.SP`, `theme.TYPE`, `theme.C`) and helpers `theme.icon()` / `theme.button()` keep spacing, type sizes and colours the same on every screen.
- Honest limit: the tests run on a strict fake tkinter (the build machine has no display), so they prove the code is valid and wired, not how the window looks. Please open it once on Windows (`python main.py`) and send a screenshot if anything looks off.

## New in v6, Part 3: stronger Arabic + spelling correction (`arabic.py`, `spell.py`)
- **Normalisation**: diacritics, tatweel, أ/إ/آ/ا, ى/ي, ة/ه, hamza on a seat (ؤ ئ ء), Persian/Urdu look-alike letters (ک ی گ پ ...), stretched letters (الفهررس) and Arabic-Indic digits (٣) all give the same token.
- **Stemmer** (rule-based, still light): clitics و/ف + بال/كال/لل/ال, attached pronouns (ها هم نا كم ...), plurals and duals (ات ون ين ان), teh marbuta and nisba (شبكة = الشبكات, منطقي = المنطقية), tanween alef, verb plurals (يبحثون), ترتيب = ترتب. Length guards keep short words whole (بحث, وزن, ميزان, قانون are not cut) and ال stays in الكتروني.
- **Broken plurals** (أوزان → وزن, نتائج → نتيجة, اللغات → لغة ... about 150 words, a lexicon because no suffix rule can find them): `arabic.add_irregular("حواسيب", "حاسوب")` adds more.
- **Collection-aware clitics** (in `Index`): a stray one-letter prefix (ب ل ك ف و) is cut only when the shorter word really exists in the collection and is at least as common, so `بمتجه` finds `متجه`, but `بحث` and `كلمة` are safe.
- **More Arabic stop words** (also with و/ف in front: وهو، ولذلك).
- **Spelling correction**: weighted edit distance over the indexed words *and* the words as written (people type inflected words). Cheaper for letters that sound or look alike in Arabic (ص/س, ض/ظ, ز/ذ, ت/ط, ك/ق, ه/ح, ع/ء ...), doubled letters and swapped neighbours; keyboard-neighbour typos in English; wrong first letter costs more. Words under 4 letters are never "corrected" and the allowed cost is 1 (4-6 letters) or 2 (7+).
- **Wrong keyboard language**: `hgtivs` → الفهرس and `هىيثء` → index.
- `Session.search()` now also returns `out["suggest"]` (the whole query corrected, with AND/OR/NOT, quotes and brackets kept) and `Session.did_you_mean(text)`; `Session.warm_spelling()` builds the tables ahead of the first typo (call it in a background thread; 40 000 words take 0.4 s). Typos in `NOT` words are flagged too now.
- Side effect: `Index` building is about 2.5x faster (words are tokenised once and cached). Benchmark: BM25 MAP 0.632 → 0.660, TF-IDF MAP 0.601 → 0.626, Hybrid unchanged; Boolean F1 0.767 → 0.761 because `الفهرس AND المستندات` now also finds d30 (a correct match the draft qrels do not list).

## New in v6, Part 2: document library (`library.py`)
- A workspace folder keeps a SQLite database of every source folder, file and extracted text: **start-up is instant** (3000 files reopen in 0.05 s) and the Index is rebuilt from it in memory.
- **Incremental sync**: only new/changed files are read, deleted ones are forgotten, renames are handled, archives replace all their members. A no-change sync of 3000 files takes 0.05 s.
- **Failures are kept, not hidden**: bad files get a status + error, are retried automatically (max 3 times), can be retried by the admin, and stay findable by name.
- **Safety**: an unplugged drive never deletes its documents; a file still being written is waited for; a corrupted database is set aside and rebuilt from `sources.json`; every action is written to an event log.
- Duplicate detection (SHA-1), per-source options (recursive / exclude), several sources at once, `qrels.json` found at the top of a source, a polling **watcher** thread, cancel + progress, and `lib.refresh_session(session)` for the GUI.
- Tests: `python tests_library.py` (59 checks).

## New in v6, Part 1: universal file reader (`readers/`)
- Reads **any file**: text/code/markdown/logs, csv/tsv, json/jsonl/ipynb, html/xml, **pdf** (text layer, or scanned pages through OCR), **docx, xlsx, pptx, odt/ods/odp, epub, rtf, eml**, subtitles, **images** (OCR), **zip / tar / gz** (every member becomes a document), and old doc/xls/ppt (through LibreOffice when installed, otherwise readable fragments).
- Wrong extensions are fixed from the file content; unreadable files stay findable by name; nothing can crash an indexing run (every problem becomes a status the admin page will list).
- Arabic care: Windows-1256 files, presentation forms (ﻻ) and Arabic-Indic digits (١٢٣) are normalised, reversed Arabic inside PDFs is repaired.
- Try it: `python read_any.py <file or folder>`  |  tests: `python tests_readers.py` (79 checks)
- Optional extras are listed in `requirements.txt`; Arabic OCR needs the Tesseract program with the `ara` language pack.

## New in v5 (redesign, part 1)
- New look: indigo palette, flat tabs, one main (blue) button per screen, quiet grey buttons for navigation, pill buttons for sample queries.
- Simple tab: title + **Open my folder…** + **Advanced →** on top, search box with **Search / Clear**, sample chips, selected result highlighted, **Copy text** on the document.
- Advanced tab: **More ▾** menu groups Open folder / Export results / Export log / Help; **Ctrl+O** opens a folder.
- Search logic is unchanged (61 engine tests still pass).

## New in v4
- **Simple tab** (opens first): one search box, the best documents with a matching sentence and a match strength, click to read. The old screen is the **Advanced** tab (buttons switch between them).

## New in v3
- **Best-match card** (yellow, under the hint): the top BM25 document with the sentence that matches your words. Click it to open the document.
- **Help window (F1)** in plain English + Arabic, and **tooltips** on every option, slider and model title.
- **Exact phrase search**: put words in quotes, e.g. `"stop words" AND index` (works in Boolean and Hybrid, order matters).
- **Export results** (Ctrl+E): the current results of all four models as a CSV that opens correctly in Excel (Arabic included).
- Query **history is remembered** between sessions (history.json next to the program). Result lists and text panels now have **scrollbars**.
- Fixes: English plurals (`indexes` now matches `index`, `queries` = `query`, `rankings` = `rank`); sliders no longer get clipped at the minimum window width (they have their own row).
- Tests: 61 engine/session checks (`python tests.py`) + headless GUI check (`python tests_gui_smoke.py`).

## New in v2
- Options row: **synonyms** (query expansion) and **title x3** (field weighting). Both are off by default; the Benchmark report compares them with the baseline.
- NDCG metric, an "Experiments" table in the report, and a model-comparison bar chart in the Benchmark tab.
- Refreshed colours; the top-ranked result is highlighted in each list.
- Names from the project brief are available in engine.py: preprocess, build_index, boolean_search, vsm_search, bm25_search, explain, evaluate.
- main.py is the entry point (build_exe.bat builds IRLab.exe from it).

## Notes
- Boolean returns an unranked set: P/R/F1 only (MAP = n/a). The report also shows F1 vs top-k and a 2-fold check of k1/b tuning.
- qrels.json: 20 queries over 110 documents. Judgments are a DRAFT (written by design, then checked by pooling the top results of all models): re-judge each query with a second team member.
- Arabic: add documents as UTF-8 .txt files (first line = title). The Arabic stemmer is a light rule-based one plus a small broken-plural lexicon (see Part 3).

| File | Owner | Content |
|---|---|---|
| docs/, preprocess.py | Member 1 | 110 documents (84 EN, 26 AR), tokenization, stop words, stemming |
| index.py, models.py (boolean, hybrid) | Member 2 | Inverted index, Boolean, Hybrid |
| models.py (tfidf), evaluate.py (advise) | Member 3 | TF-IDF + cosine, query advice |
| models.py (bm25), evaluate.py (grid_search, cv_tuning) | Member 4 | BM25 + explanation, k1/b tuning |
| qrels.json, evaluate.py, report.py | Member 5 | Judgments, P/R/F1/MAP, ablation, CSV log |
| app.py, admin_ui.py, libsvc.py, libui.py, accounts.py, session.py, theme.py, helptext.py, icon_data.py, icon.ico, build_exe.bat, run_report.py, tests.py | Member 6 | GUI, integration, exe, tests |
