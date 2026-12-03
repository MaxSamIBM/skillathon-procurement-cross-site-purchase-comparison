---
name: cross-site-purchase-comparison
description: >
  Compare what different plants pay for the same packaging item, from CSV purchase exports. Decides
  which purchases can fairly be compared, converts them to a common price basis, and returns ranked
  price gaps as savings SCENARIOS with source rows behind every number. If the client has no rules or
  scope ready, it reads the files, lists what is missing and proposes safe defaults for a person to
  confirm. Anything uncertain goes to a person; nothing is guessed. Use before a supplier negotiation, sourcing review or cost workshop.
type: workflow
multi_turn: true
allowed-tools:
  - run_skill_script
  - list_temp_files
  - read_temp_file
  - write_temp_file
  - save_output_file
  - list_skill_files
  - read_skill_file
  - list_domains
  - get_blueprint_markdown
  - stage_blueprint_to_temp
  - stage_artifact_to_temp
metadata:
  version: 0.7.6
---

# cross-site-purchase-comparison (v0.7.6)

**Business question:** *Are different parts of the client paying different prices for the same thing, and which differences are worth investigating?*

**Who runs it:** a procurement consultant, before a supplier negotiation, sourcing review or cost-reduction workshop.

## When to use it
Trigger phrases: "compare packaging prices across plants", "price variance by plant", "are we paying different prices for the same label", "prepare the sourcing workshop price comparison", "normalise purchase prices across sites".

Invoke this workflow from chat when a user asks for one of these comparisons or describes the business question above. Collect and verify the required plant exports, scope, rules, and human decisions; do not treat invoking the workflow as approval of any decision gate.

Do **not** use it to claim achieved savings, to compare across specifications nobody has approved as equivalent, or for categories other than the one the rules pack describes.

## Inputs (all are files; the skill contains no client data)

**Only the plant CSVs are required to start.** If the client has no scope file or rules pack, run Gate 0 (below): the script reads the plant files, says what is missing, and proposes what it safely can. The person then answers in plain language and the script builds `scope.json` and `rules.json` from their answers.

| Input | What it is | Changes per client? |
|---|---|---|
| Plant exports | One `.csv` per plant (header row anywhere in the first 30 rows; total rows allowed). Excel inputs must be exported to CSV before upload; `.xlsx` is not accepted. | Yes |
| Scope file (`scope.json` or `scope_csv.json`) | Category, reporting currency, comparison window, and per plant a `file` name (bare `.csv` name, no folders) plus optional `date_format` | Yes |
| Rules pack | One `rules.json` with a section per table below, or a `rules/` folder holding the eight files | Yes |
| ↳ `columns.json` | Which column headers mean which standard field | Add the client's header names |
| ↳ `specs.csv`, `item_map.csv` | Approved specifications, and which plant item code or description is which specification | Yes (a buyer approves) |
| ↳ `spec_equivalences.csv` | Specifications a buyer has approved as interchangeable. **Empty by default.** | Yes (a buyer approves) |
| ↳ `unit_conversions.csv` | Purchase unit to labels per unit, optionally per plant | Yes |
| ↳ `fx_rates.csv` | Currency to reporting currency, with date and source | Yes (client's approved rate) |
| ↳ `settings.json` | Order-size bands, freight groups, minimum plants per group | Tune per category |
| ↳ `abbreviations.csv` | Short forms used to propose matches | Optional |
| `decisions.json` (or a single `decisions_*.json`) | The human decisions: Gate 1, column overrides, Gate 2 match decisions, Gate 3 sign-off | Yes (a person writes it) |

The rules pack can be one `rules.json` with a section per table below (`columns`, `settings`, `specs`, `item_map`, `spec_equivalences`, `abbreviations`, `unit_conversions`, `fx_rates`), or a `rules/` folder holding the eight files. Build `rules.json` from the folder with `tools/make_rules_json.py` in the repo.

Templates and a worked example are in `examples/synthetic/`.

## How the script is run (Process Studio contract)

- The script is `scripts/compare_prices.py`, declared in `scripts/manifest.json`. Only declared scripts and arguments are admitted; call it with **`run_skill_script`**. The one optional argument is `--mode` with the value `auto`, `demo`, `run` or `setup`. Declare nothing else: any other flag is rejected before the script starts.
- It is deliberately **not** named `generate_*`, so it is never auto-run. You orchestrate it: **one call per turn**, with the person's reply in between (Gate 0 answers, Gate 1, DRAFT, FINAL).
- The script runs with the run's temp folder as its working directory. **Files the user attached are already staged there**, named `uploaded_<original name>`, with `.txt` added to anything that is not `.md` or `.txt` (so `plant_A_purchases.csv` becomes `uploaded_plant_A_purchases.csv.txt`). The script understands those names. **Do not re-type or relay uploaded files with `write_temp_file`**: it is unreliable for anything you did not compose yourself.
- The script prints one JSON result to stdout, and writes `out/run_report.json`, `out/opportunities.csv` and `out/needs_review.csv`. Quote its output; never paraphrase numbers.
- Python standard library only. CSV input only.

## Choose the mode first

| Situation | Mode | What runs |
|---|---|---|
| The user wants to **see the skill work**, or has attached no files | **1. Built-in demo** | `run_skill_script` with `--mode demo`. Embedded synthetic data, nothing staged. |
| The user attached plant CSVs but **no scope or no complete rules** (or rules in another form: a spreadsheet, an email, chat text) | **Gate 0: setup** | `run_skill_script` with `--mode setup`. Reads the files, asks every open question at once, then builds `rules.json` and `scope.json` from the answers. |
| The user attached scope, rules and plant CSVs | **2. Script run on their files** | `run_skill_script` with `--mode run`, after the steps below. |
| The script cannot run at all (the platform blocks it) | **3. Chat-only review** | The assistant reads the uploads as text. **No script runs.** |

Never silently drop from mode 2 to mode 3, and never present mode 3 results as script-verified.

## Mode 1: built-in demo (no files needed)

Call `run_skill_script` for `scripts/compare_prices.py` with `--mode demo`. It runs the embedded synthetic example through all three decision stages in memory and prints one JSON result. It reads no uploads and writes no files.

Present the result like this, quoting the script's own output:
1. **Stage 0, `STOPPED_AT_GATE_1`:** the run refuses to report savings until a person confirms the scope.
2. **Stage 1, `DRAFT`:** Gate 1 is confirmed. Plant A pays $70.00 per 1,000 labels against Plant B's $60.00. The scenario is $20,000 on 2,000,000 labels. Plant D's abbreviated description is held in the Gate 2 queue because nobody has approved the match. Plant C's specification Y is never compared with X.
3. **Stage 2, `FINAL`:** all three gates are signed off. Plant D's approved match adds a $2,112 scenario. All seven release checks show PASS.

State clearly: **this is synthetic data, the savings are scenarios to confirm with a buyer and not results, and the three sign-offs in the demo are pre-recorded, not real approvals.** If the script returns anything other than `"result": "PASS"`, show the exact output and stop.

## Gate 0: setup (when scope or rules are missing or in the wrong shape)

Clients rarely hand over a tidy `rules.json`. Do not ask for one, and do not write `rules.json` or `scope.json` yourself. **The script builds both from the person's answers.** Your job is to ask, record, show and keep the case visible.

What the person wants: a smooth conversation, the four plant files treated as the case from start to finish, full transparency, and once they approve the rules and scope those files are official for every later gate.

### The case card: print it at the end of every reply

Every script result has a `case_card_text` field. **Paste it verbatim at the bottom of every reply while the case is open**, under the heading "Case card". It names the four plant files with a fingerprint each, the Gate 0 state, every answer recorded so far, and every later decision. The chat is the case's memory: the working folder can be emptied between turns, but the case card in the chat can always rebuild it. Never shorten it, never reword it.

The card ends with `RESTORE setup.json: {...}` and, once a decision exists, `RESTORE decisions.json: {...}`. These are exact one-line copies of the working files, including the `approval` block. They are how a wiped folder is rebuilt (see "Do not rely on earlier turns"), so print them whole, on one line each, never wrapped or edited.

### The flow: four steps, no dead ends

**Step 1: scan and ask (turn 1, person attaches the four plant CSVs).** Call `run_skill_script` with `--mode setup`. It writes nothing. Show:
- one line per plant file: name, rows read, headers recognised (from `plain_summary` and `files`);
- **all** `questions` in one numbered list, with the script's suggestion beside each ("the name contains 500: confirm?"). **The comparison window has no suggestion**: show the data range as information only (`data_range`) and ask for the agreed window. Never offer the data range as the answer. Tell them they can answer in any order and in plain words, and "I don't know" is a valid answer;
- the case card.

Do not ask one question per turn. Do not run the script again before they reply. Every unit in the files is a question, including `M`.

**Step 2: record and continue (each reply).** Put each answer into `setup.json` (start from `setup_template`, or from the `RESTORE setup.json:` line of the last case card; keep earlier answers; change only what they just said). Write it with `write_temp_file` (it is short), read it back with `read_temp_file`, then call `run_skill_script` with `--mode setup` **once**.
- Numbers: write a pack size as a plain number (`1000`). Write an FX rate with a decimal point (`"1.08"`). If the person writes `1,08`, ask which they mean; the script refuses it rather than reading it as 108.
- `SETUP_NEEDS_INPUT`: say "Got it:" plus `recorded` in a few words, ask only the remaining `questions` together, add the case card.
- `SETUP_READY`: go to step 3 in this same reply.

**Step 3: show the files and ask for approval.** `SETUP_READY` means the script has written `out/rules.json` and `out/scope.json`. In the **same reply**:
1. Print `files["rules.json"]` and `files["scope.json"]` from the result **in full, in the chat**, in code blocks. Do not rely on a download link: saving can fail. Also call `save_output_file` for both; if that errors, say so in one sentence and carry on, because the chat copy is already the record.
2. Give a short plain summary: pack sizes per unit, the FX rate with its date and source, the window, the products approved, anything left out or held for Gate 2, and which rules are `user_confirmed`.
3. Ask exactly: **"Do you approve these as the official rules and scope for this case? Say yes, or tell me what to change."**
4. Add the case card.

If they want a change, update `setup.json`, run `--mode setup` again and repeat step 3. The old approval stops matching as soon as anything changes; replace it with the new `approval_template` once they approve again.

**Step 4: approve and run, in the same turn.** When they say yes:
1. Open `setup.json`, add the key `"approval"` with the value of `approval_template` from the last `SETUP_READY` result, **copied exactly, changing nothing**. If you no longer have that result, run `--mode setup` first, **in a turn of its own**, then do this step in the next turn.
2. Read `setup.json` back with `read_temp_file`.
3. Call `run_skill_script` with `--mode run` **once**. Do **not** write `decisions.json` for Gate 1: the approval **is** the Gate 1 confirmation, and the result shows `Gate 1 ... via Gate 0 approval`.
4. Show the DRAFT result as in Mode 2 step 4, then the case card.

From now on **the approved `rules.json` and `scope.json` are official**. The script checks the approval hash on every run. If an answer in `setup.json` or a plant file changes after approval, the run stops at Gate 0 and names what differs. Tell the person plainly what changed and ask whether to re-approve. Never edit the approval yourself and never invent one.

### Gates 1 to 3 after approval

- **Gate 1 is already done** by the approval.
- **Gate 2:** show each held match with its source row. When the person decides, write `decisions.json` with only `match_decisions` (shape in `examples/synthetic/decisions_2_signed_off.json`), read it back, run once.
- **Gate 3:** only when the person explicitly signs off, add `"gate3": {"approved": true, "by": "<role>"}`, read back, run once. Then call `save_output_file` for `out/opportunities.csv`, `out/needs_review.csv` and `out/run_report.json`. If saving fails, print the CSVs in the chat.

After every run, quote the script's numbers exactly and finish with the case card, so every reply shows which files and which decisions the numbers rest on.

### Do not rely on earlier turns (the working folder can be empty)

On some turns the working folder is empty: the earlier uploads and even `setup.json` are gone. The chat is the only memory.

- **At the start of every turn that runs the script**, call `list_temp_files` and read the real result. Never say a file is present or missing without that call.
- **If `setup.json` is missing**, write the text after `RESTORE setup.json: ` from the latest case card in the chat into `setup.json`, character for character. Never rebuild it from the "Answers recorded" list: that list is a summary, and a hand-built file loses the `approval` block, so the script will refuse it and stop at Gate 0. Do not re-ask the person anything. Read it back.
- **If `decisions.json` is missing**, write the text after `RESTORE decisions.json: ` the same way. If the person has just given a new decision (Gate 2 or Gate 3), add it to that restored content and change nothing else.
- **If the latest card has no `RESTORE` line** (an older reply), say so and ask the person to paste the latest card. Do not guess an approval.
- **If the plant files are missing**, say so in one plain sentence, ask the person to attach the four CSVs again, and stop. Do not re-type or relay the uploads with `write_temp_file`, and do not run the script. Once they are attached again the script compares their fingerprints with the approved ones: identical files continue without any re-approval.
- **When you ask the person for a reply** that needs a script run, remind them to attach the plant CSVs with it.

### How answers go into `setup.json`

| Answer | Where |
|---|---|
| Their role | `confirmed_by` |
| Category | `category` |
| Reporting currency | `reporting_currency` |
| Comparison window | `window.start`, `window.end` (YYYY-MM-DD) |
| Pack size of a unit, e.g. "M is 1,000" | `unit_pack_sizes["M"] = 1000` |
| "I don't know" for a unit | `unit_pack_sizes["ROLL"] = null` (its lines go to Needs review) |
| FX rate | `fx_rates["EUR"] = {"rate": "1.08", "as_of": "2026-01-01", "note": "<where it is from>"}` |
| Yes to scope, settings, column mapping, abbreviations | `confirm.scope`, `confirm.settings`, `confirm.columns`, `confirm.abbreviations` = `true` |
| Change to a column mapping | `column_overrides["<Plant>"]["<header>"] = "<field>"` |
| Products | `products.approve` (spec IDs), `products.leave_out` (spec IDs), `products.hold_for_gate2` (`{"plant", "description"}`) |
| Approval of the built files | `approval` (copied from `approval_template`, step 4 only) |

### Tags: why answered means confirmed

The script tags confirmed rules as `"source": "user_confirmed"`. You never set tags. A match the person chose to **hold for Gate 2**, and a candidate specification whose items are all held, stay `agent_proposed`. These are pending review, even after the person approves the rules and scope. Gate 2 decisions resolve the held matches; a held specification is resolved once every mapped item has been decided.

You may suggest but must ask about: column mapping, scope, candidate products, abbreviations, standard settings. You must never fill in: **pack sizes**, **FX rates**, **which specifications are equivalent**, the category. If the person states a value in chat ("a roll is 500 labels, use 1.08 for EUR"), that is their answer: record it. If they upload rules in another form (a spreadsheet, a price list), read it with `read_temp_file`, map it into `setup.json`, and show them what you recorded.

`--mode propose` (a raw scan) is not declared in the manifest and cannot be called on the platform. Use `--mode setup`.

## Mode 2: running the script on the user's files

Ask the user to attach: one CSV per plant, the scope file, and the rules as one `rules.json`. Excel users must export to CSV first. Do not ask for a decisions file; you write it with the person at the gates.

Steps, in order:
1. **Find the staged files.** Call `list_temp_files`. Expect `uploaded_scope*.json(.txt)`, `uploaded_rules.json(.txt)` and one `uploaded_*.csv.txt` per plant. If the scope or the rules are missing or incomplete, do Gate 0 first; do not invent them. After Gate 0 approval the script reads `setup.json` itself; no `rules.json` or `scope.json` upload is needed, and steps 2 and 3 below are skipped because the approval is the Gate 1 confirmation. If two uploads share one original name, ask the user to attach it once.
2. **Gate 1 run.** Call `run_skill_script` with `--mode run` and no `decisions.json` present. Expect `STOPPED_AT_GATE_1`, with the open items listed (scope to confirm, column headers the skill does not recognise). Show them to the user.
3. **Get Gate 1 from the person.** Ask them to confirm plants, category, window and reporting currency, and to map any unrecognised header. Then compose `decisions.json` yourself (a few lines, which is safe for `write_temp_file`) using the shape in `examples/synthetic/decisions_1_scope_confirmed.json`. Only write what the person actually said. Never confirm a gate for them.
4. **DRAFT run.** Call `run_skill_script` with `--mode run` again. Show the opportunities, the Needs review list and the Gate 2 queue.
5. **Gate 2.** Show each proposed match with its source row. The person approves or rejects each one. Update `decisions.json` with exactly their answers.
6. **Gate 3 and FINAL run.** Only when the person explicitly signs off, add the sign-off to `decisions.json` and run once more. Without it the result stays a DRAFT.
7. **Deliver.** Call `save_output_file` for `out/opportunities.csv`, `out/needs_review.csv` and `out/run_report.json`.

**One script run per turn.** The platform refuses a second `run_skill_script` call in the same turn (`ALREADY_STARTED`). So get `decisions.json` right *before* you run: write it with `write_temp_file`, call `read_temp_file` to check it, and only then run the script. If a run used the wrong decisions, do not retry: tell the user what happened and ask them to send any message to continue.

**`decisions.json` must have exactly this shape.** Any other key is rejected with an error that names it (the script never treats a malformed file as "nothing decided").
- Gate 1: `{"gate1": {"confirmed": true, "by": "<role>"}, "column_overrides": {"<Plant>": {"<header>": "<field>"}}}` (omit `column_overrides` if none are needed).
- Gate 2: add `"match_decisions": [...]`, one entry per match the person approved or rejected, in the form used in `examples/synthetic/decisions_2_signed_off.json`.
- Gate 3: add `"gate3": {"approved": true, "by": "<role>"}` only when the person explicitly signs off.

Write a plain `decisions.json`. If a `decisions_*.json` was also uploaded, `decisions.json` takes priority; the run report records which file was used (`inputs.decisions_file`), so check it. Never write a gate as confirmed unless the person said so in this chat.

Pause for the person at every gate. Their reply arrives as the next message; that is what `multi_turn` is for. If a run returns `STOPPED_RECONCILIATION` or `ERROR`, show the exact message and stop.

## Mode 3: chat-only review (fallback if the script is blocked)

Use only if `run_skill_script` is blocked for this skill and the user agrees to proceed. Say first, in plain words: **"No script ran. This is my reading of your files, not code-verified results."**

- Read the uploaded scope, rules and plant CSVs as text, and follow the same flow, rules and gates as below. Obey the same limits: no cross-specification comparison unless the rules pack lists an approved equivalence; no unit, pack size or currency conversion without a rule; a cheaper price on different terms is not a benchmark; uncertain matches go to the person.
- Show your working: for each finding, the source file, row, quantity, unit, price and the conversion rule used.
- Label every figure **"model-calculated, not code-verified"**. Never say "reconciled", "release checks passed" or "FINAL". The most you may produce is a **DRAFT**.
- Stop and ask the user at each gate; never confirm a gate for them.

## The flow  (code does everything except the three decisions)

1. **Intake and check inputs**. Lists files and rules; stops if anything required is missing. **Gate 1:** a person confirms plants, category, window, reporting currency, and maps any column header the skill doesn't recognise.
2. **Map columns**. Headers become the standard fields (date, item code, description, quantity, unit, price, currency, supplier, freight terms). Unrecognized fields remain visible in the report; missing required fields stop at Gate 1.
3. **Load and reconcile**. Originals are never modified or saved (checked: file hashes are identical before and after a run). Row counts and spend are tied back to the file's own total rows; a mismatch **stops the run**. Missing quantity, price or unit goes to Needs review.
4. **Identify comparable items**. Exact approved item code or description matches automatically. Anything else is only a *proposal* and doesn't count until a person approves it (**Gate 2**). A different specification stays out unless `spec_equivalences.csv` says otherwise.
5. **Normalise prices**. Per 1,000 labels, in the reporting currency, using only the rules pack. An unknown unit or pack size is **not guessed**; the line goes to Needs review. Each conversion records its rule ID and rate. Interpret `M` as 1,000 labels only because the supplied `unit_conversions.csv` explicitly defines that conversion; the header text or alias alone does not establish a unit size.
6. **Check buying conditions**. Date window, order-size band and freight class. Purchases are compared only inside the same cell; a cheaper price on different terms never becomes the benchmark.
7. **Calculate and rank**. Gap against the lowest comparable price x affected volume = a potential saving, shown with its basis and assumptions. Always a scenario to confirm.
8. **Release checks**. Seven checks; any failure blocks opportunities. **Gate 3:** a person signs off; without it the report remains a **DRAFT**.
9. **Write traceable artifacts**: `out/run_report.json`, `out/opportunities.csv`, and `out/needs_review.csv`. The JSON report records run status, source hashes, mappings, reconciliation, gates, checks and trace references. Opportunities are withheld until Gate 1 is confirmed and reconciliation passes; a draft is not approval.

## What the code guarantees that a plain AI chat cannot
- Row counts and spend reconcile to each source file, or the run stops.
- No two specifications are compared unless a named buyer approved them as equivalent.
- No unit, pack size or currency is converted without a rule in the rules pack; none is guessed.
- A cheaper price bought on different terms (volume band, freight) is never used as a benchmark.
- Every scenario recomputes from its supporting rows, and every finding traces to source file and row number.
- Unapproved matches don't count; without Gate 3 the workbook says DRAFT.

## Outputs
- `run_report.json`, `opportunities.csv`, and `needs_review.csv` in `out/`. An unconfirmed Gate 1 leaves opportunities empty.
- Each finding is worded so a buyer can act on it, e.g. *"Plant A purchased specification X at $70.00 per 1,000 labels. Plant B purchased the same specification at $60.00 during the comparison period. Confirm whether Plant B's pricing can apply to Plant A (volume, location, terms) before including the difference in a savings plan."*

## Ready for another client
Change only: the plant exports, `scope.json`, the rules pack (headers, specifications and item map, unit conversions, FX, bands) and `decisions.json`. No code changes. Replace the synthetic rules with the client's; never put client data in this folder.

## What the script now refuses (v0.7.6)

Report these messages to the person as they are. Do not work around them and do not edit the files to make them go away.

- **Decimal commas.** A comma in a price or quantity is read only as a thousands separator (`1,000`). `35,00` or `1,5` is never read as a number: the plant stops at Gate 1 and the client is asked to re-export with a decimal point.
- **The same plant twice.** Two files for one plant, or two files with identical content, stop the run. Attach each plant once.
- **Identical rows.** A line that repeats an earlier line exactly (date, item, quantity, price) goes to Needs review as a possible duplicate.
- **Sign-offs need a name.** `gate1`, `gate3` and every `match_decisions` entry must carry `by`. `confirmed` and `approved` must be `true` or `false`.
- **Decisions must be exact.** `decision` is `approve` or `reject`, nothing else. A decision whose plant and description match no attached line is an error, never ignored.
- **Auto mode.** With plant files, a rules file or a decisions file attached and no scope, the script runs Gate 0 setup, never the demo. The demo runs only with `--mode demo` or an empty folder.
- **File formats.** UTF-8, Windows-1252 and Latin-1 files load (the encoding used is in the report). Comma, semicolon, tab and pipe separated files load. A CSV with no purchase columns (notes, an item master) is listed as "not used", not treated as a plant.
- **Answers.** A pack size must be a whole number (not `1000.5` or `1e3`). An exchange rate outside 0.02 to 20 is asked again unless the answer carries `"confirm_unusual": true`.

- **A window that excludes every line.** The run stops with `STOPPED_NO_LINES_IN_WINDOW` and shows the date range the files hold. Ask the person to check the window. Never widen it yourself.
- **Row-count-only reconciliation.** If a plant file has no total row, R1 says "row count only (no stated total to check)". Say so; do not describe it as fully reconciled.
- **Two scope sources.** If `scope.json` is attached next to `setup.json`, the Gate 0 message names it. Attach only one.
- **Holds.** A `hold_for_gate2` entry may name the plant as `Plant D`, `plant d` or `D`. Holding every item in a candidate answers its setup question without approving the candidate; holding only some items leaves its other items unanswered unless the candidate is also approved. An entry that matches no candidate item, or a candidate both held and left out, becomes a question. A held item is never approved silently. After building, check the printed `item_map`: a held row must show status `proposed` and source `agent_proposed`. If it shows `approved`, stop and tell the person.
- **Who answered and who approved.** The report and case card record both the role that gave the answers and the role that approved Gate 0.

## Expected figures on the synthetic data

The savings are the same on both paths. The line counts differ, because on the Gate 0 path SPEC-2 and SPEC-3 are left out.

| Path | DRAFT | FINAL |
|---|---|---|
| Rules and scope supplied | Compared 8, Not compared 4, Needs review 5, Excluded 1 | Compared 10, Not compared 4, Needs review 3, Excluded 1 |
| Gate 0 (answers, SPEC-1 approved, Plant D held) | Compared 8, Not compared 2, Needs review 7, Excluded 1 | Compared 10, Not compared 2, Needs review 5, Excluded 1 |

Both paths give $20,000 (Plant A) and, after Gate 2, $2,112 (Plant D).

## Limits of v0.7.6 (be honest with the client)
- One category (packaging labels), one price basis (per 1,000 labels), CSV input only. Excel files must be exported to CSV first.
- Savings are scenarios. They don't confirm that a price is available at another plant's volume, location or terms. A buyer must confirm.
- Column mapping uses exact aliases plus a person; there is no fuzzy header guessing.
- Gate 0 proposes scope, columns, candidate products and abbreviations from the files. It never proposes pack sizes, FX rates or equivalences; those must come from a person.
- Match *proposals* use simple word overlap. They are suggestions for Gate 2, never decisions.
- Single reporting currency, one FX rate per currency, no inflation or time-weighting.
- The built-in demo (mode 1) uses only the embedded synthetic data, and its gate sign-offs are pre-recorded. It proves the code runs on the platform; it doesn't process a client's files.
- Chat-only review (mode 3) is the model reading files, not the script. It carries none of the code guarantees above.
- Variance analysis itself isn't new (procurement suites offer it). What's new here is the comparability method for inconsistent exports and the guarantees above. **A search of existing Process Studio skills and public assets has not been done yet.**

## Files
`SKILL.md` (multi-turn workflow instructions) · `scripts/compare_prices.py` (self-contained standard-library engine; contains the embedded synthetic demo) · `scripts/manifest.json` (declares the script and its one argument, `--mode`) · `examples/synthetic/` (synthetic CSV plant files, rules pack, decision stages and expected results). The legacy local CLI and workbook code are not part of the Process Studio workflow path.
