# CU Food development

A Django application for CU food development, recipe costing, gate approvals and post-launch checks. The interface uses Mongolian labels, MNT amounts and the Asia/Ulaanbaatar time zone.

## Editing and gate approvals

The detail page opens with a product picture gallery in place of the duplicate responsibility sequence. Users can add pictures, view small thumbnails, open full-size images, and remove pictures. JPEG, PNG, WebP and GIF uploads are validated from their contents (10 MB and 25 million pixels maximum) and saved as normalized PNG images with separate thumbnails. Pictures remain with the development across gates. Picture changes follow the existing editing and approval reset rules; image viewing requires sign-in.

Every signed-in user can create a process and edit, add fields, upload files, and save at any active gate, including during review. Launch checkpoint fields and ingredient/supplier additions are also open to everyone. Calculated fields, historical gates, and completed processes retain their existing read-only behavior.

Anyone can submit a gate for review. Every stage requires separate approvals from **NPD Product Manager**, **Fresh Food Manager**, and **Head of Production**, in any order. **Merchandising Director** is additionally required only at **Gate 2 and Gate 3**; that role does not approve Gate 0, Gate 1 or Launch GO. Gate 3 completion therefore needs all four roles. Assign those exact groups to the responsible users through Django's user administration. The migration creates the groups; it does not grant approval rights to existing Product Developer users or administrators automatically. A user assigned multiple approval roles must explicitly approve each role separately.

Saving gate data during review clears approvals for that gate. Returning for changes also clears approvals. Existing in-progress reviews use the new stage-specific requirements. Previously recorded approvals remain valid for roles still required at that stage; Head of Production must also approve. Old director approvals do not replace production approval. Legacy per-gate access rows no longer control access and are removed from the administration interface.

## Run locally

The local demo uses SQLite and the pinned dependencies in `requirements-local.txt`. Detail-page reads do not hold a transaction. Detail-page writes acquire SQLite's writer reservation before reading form state (`BEGIN IMMEDIATE`), with a 30-second busy timeout, so concurrent saves wait instead of failing a deferred read-to-write upgrade. PostgreSQL retains the normal atomic transaction and row-lock behavior.

```powershell
python -m venv .venv
.venv\Scripts\python.exe -m pip install -r requirements-local.txt
.\start-demo.ps1
```

The script applies migrations, runs `seed_demo` and starts http://127.0.0.1:8000. On first use, choose a password for the `demo` administrator. Later runs preserve the database and existing password. Demo products, suppliers and prices are sample data.

To run an existing local database without seeding demo records:

```powershell
$env:CUFOOD_SQLITE = '1'
$env:DEBUG = '1'
python manage.py migrate
python manage.py runserver 127.0.0.1:8000
```

## Run with Docker Compose

Install and start [Docker Desktop](https://docs.docker.com/desktop/setup/install/windows-install/) with Linux containers, or use Docker Engine with the Compose plugin on Linux. From this project directory, run:

```powershell
docker compose up --build -d
docker compose logs -f web
```

Open http://127.0.0.1:8000 after migrations finish. Press Ctrl+C to leave the log stream; the containers keep running. Compose starts the Django app on Python 3.12 and a PostgreSQL 17 database, waits for the database health check, and applies migrations before starting the app.

Create your first administrator in a separate terminal:

```powershell
docker compose exec web python manage.py createsuperuser
```

The database starts empty apart from Django and workflow configuration. If you want sample products and a demo administrator instead, run `docker compose exec web python manage.py seed_demo` and choose a password when prompted.

Database records and uploaded files live in the `postgres_data` and `media_data` Docker volumes. This creates a separate PostgreSQL database; it does not import the local `db.sqlite3` or existing `.store/media` files. To stop the stack while preserving its data:

```powershell
docker compose down
```

`docker compose down --volumes` deletes the stack's database and uploads. Rebuild with `docker compose up --build -d` after changing application code or dependencies; source files are copied into the image.

No `.env` file is required for local use. To customize settings, copy `.env.example` to `.env` and edit `DB_NAME`, `DB_USER`, `DB_PASSWORD` and `SECRET_KEY`. Compose reads `.env` for substitution and always connects the app to the `db` service on port 5432. Set `WEB_PORT=8001` in `.env` if host port 8000 is already in use, then open http://127.0.0.1:8001. Database initialization settings apply when the database volume is first created; editing credentials later does not change the existing PostgreSQL account.

For `https://lime.cumongol.mn`, set `ALLOWED_HOSTS=lime.cumongol.mn,10.10.90.34,localhost,127.0.0.1`, `CSRF_TRUSTED_ORIGINS=https://lime.cumongol.mn`, and `APPLICATION_BASE_URL=https://lime.cumongol.mn` in the server's `.env`. After deploying the updated code and Compose file, run `docker compose --profile email up -d --build web email_worker` to recreate the web and email services with those settings. A container restart alone does not reload changed Compose environment variables. The existing HTTPS proxy must preserve the browser's Host header. Trusted origins allow forms submitted through that HTTPS origin even when the Django upstream receives HTTP.

This Compose setup is for local development: it uses Django's development server, `DEBUG=1` and local default credentials, exposes the website only on this computer, and keeps PostgreSQL off host ports. Production requires the deployment changes described below. Containers have not been built or started in this workspace because Docker is not installed.

Useful checks against the running PostgreSQL stack:

```powershell
docker compose config --quiet
docker compose exec web python manage.py check
docker compose exec web python manage.py test
```

The database readiness check follows [Docker's Compose startup guidance](https://docs.docker.com/compose/how-tos/startup-order/). PostgreSQL 17 uses `/var/lib/postgresql/data` for its persistent volume, as documented by the [official PostgreSQL image](https://hub.docker.com/_/postgres).

## Workflow and access

| Stage | Purpose | Submitter | Required approvals |
| --- | --- | --- | --- |
| Gate 0 | Idea, product brief and target costing | Any signed-in user | NPD Product Manager, Fresh Food Manager, Head of Production |
| Gate 1 | Concept, tasting, recipe and feasibility | Any signed-in user | NPD Product Manager, Fresh Food Manager, Head of Production |
| Gate 2 | Production and launch readiness | Any signed-in user | The three core roles plus Merchandising Director |
| Launch GO | Day 7, Day 14 and Day 30 quality and APSD checks | Any signed-in user | NPD Product Manager, Fresh Food Manager, Head of Production |
| Gate 3 | Performance review and lessons | Any signed-in user | The three core roles plus Merchandising Director; completes the development |

The core approval roles are NPD Product Manager, Fresh Food Manager and Head of Production. Merchandising Director is an additional required approver only at Gate 2 and Gate 3. Editing remains available during review; saving changes clears the current approvals. Only these approvers can return a submitted gate for changes, with a reason. Completed developments and other-gate views remain read-only. Administrator status does not bypass any required role approval.

Authenticated users can browse developments, comment, download and upload files, and create suppliers and ingredients. Django administration permissions remain separate from process editing.

## Gate inputs and costing

Draft inputs are optional, but supplied numbers, dates and choices must be valid. Gate 0 requires product name, new/improvement, category, subcategory, product role, customer segment, at least one daypart, shelf price, CU margin, rebate, vendor margin, target APSD, producer, new supplier status, new raw material status before submission or approval. Product fields appear together as 1.1–1.6; planned launch date stays optional. The next section, Хэрэглэгч ба нотолгоо, contains customer segment (2.1), optional customer/occasion description (2.2), dayparts (2.3) and optional evidence rows with attachments (2.4). Selecting LTO for product role (1.5) reveals optional эхлэх and дуусах date fields. The end date cannot precede the start date; switching to another role clears the LTO dates on save. Required fields have an asterisk. Gate 3 complaint requirements are described below. Repeat rows may be partial. Gate 0's new/improvement route locks after its first submission. Product category is independently FF or ISF. Dropdowns use configured options and supported user-added choices.

The third Gate 0 section, Үнэ ба ашиг, contains competitor benchmark rows with a per-row image/price attachment column (3.1), required shelf price (3.2), configured VAT (3.3), required CU margin (3.4), required rebate including zero (3.5), required vendor margin (3.6), and calculated outputs (3.7–3.10). Drafts may omit these inputs, but submission and approval require all four pricing values.

The fourth Gate 0 section, Борлуулалтын зорилт, contains optional analog SKU rows with a current-SKU attachment column for each row (4.1), required target APSD (4.2), store scope (4.3), cluster (4.4), store count (4.5), cannibalisation rows (4.6), writeoff percentage (4.7) and calculated margin after writeoff (4.8 = 3.9 − 4.7). SKU attachments use G0-F4 storage and stay linked when rows are edited or renumbered. Earlier section-level uploads remain available in SKU file history. The margin updates while editing and is recalculated on the server; missing source values leave it blank.

The fifth Gate 0 section, Үйлдвэрлэл ба нийлүүлэлт, contains required producer (5.1), new supplier yes/no (5.2), new raw materials yes/no (5.3), optional seasonal price swing (5.4). MOQ (5.5), supplier capacity assessment (5.6) and supplier units/day capacity (5.7) are retired from the form; historical values remain stored. A No answer satisfies the required yes/no fields. Partial drafts remain allowed; submission and approval require 5.1–5.3.


Gate 0 uploads live in their corresponding rows: Хэрэглэгчийн нотолгоо for evidence (2.4), Жишиг бүтээгдэхүүний зураг, үнэ for each competitor (3.1), and current-SKU information for each analog SKU (4.1). The bottom upload cards are removed, and G0-F3 is retired from new uploads. Previously saved files remain downloadable, with unassigned evidence and competitor files shown in their section histories.

Gate 0 calculates target costs from shelf price, CU margin, rebate, vendor margin and configured VAT. VAT is configured through Target Costing Settings, with a 10% fallback. Missing source inputs leave the affected calculated values unknown.

```text
Price excluding VAT = shelf price / (1 + VAT / 100)
Maximum invoice price = price excluding VAT * (1 - CU margin / 100)
COGS limit = maximum invoice price * (1 - rebate / 100) * (1 - vendor margin / 100)
```

Gate 1's Жор ба өртөг section has repeatable trial records with individual files (1.1), recipe version (1.2), required ingredient rows (1.4), packaging cost (1.5), calculated COGS (1.6), Gate 0 section 3.10 limit (1.7), gap (1.8), status (1.9), manual COGS and reason (1.10), Amber/Red reason (1.11), action (1.12), and the inline supplier cost/quote file history (1.13). Drafts may be partial; submission and approval require at least one saved ingredient row with positive gross weight. Trial decisions are Үргэлжлүүлэх, Батлагдсан and Зогсоох.

Gate 1's Амт ба хэрэглэгч section contains required taster count of at least five (2.1), required internal tasting score from 1–5 (2.2), tasting record files (2.3), optional consumer test participant count (2.4), consumer liking from 1–9 (2.5), would-buy percentage (2.6) and consumer test result files (2.7). If participants are entered, 2.5 and 2.6 become required before submission or approval; a zero would-buy percentage is valid. Stars update as participants are entered or cleared. Partial draft saves remain available, and the G1-F1/G1-F2 file histories appear in this section.

Gate 1's Түүхий эд section contains the repeatable material records as 3.1, with a Түүхий эдийн техникийн тодорхойлолт file column on every row. Each file stays linked to its material through edits and row removals. G1-F4 uploads are stored with the existing file history; older uploads without a row link remain visible in the material section.

Gate 1's Үйлдвэрлэл section contains required production line (4.1), daily capacity (4.2), a required Yes/No constraint choice (4.3) and constraint details (4.4), required only for Yes. Missing capacity is prefilled from Gate 0 section 5.7 on display and remains editable; saving confirms the Gate 1 value before advancement. Confirmed values are not overwritten when Gate 0 changes. Historical constraint categories are preserved in the description for review.

Gate 1's Савлагаа section replaces the old packaging type field with required packaging selection (5.1). Unit price (5.2) is the canonical Food packaging cost and automatically updates the read-only 1.5 display and calculated COGS. Material (5.3) and size (5.4) use shared dropdowns with + Нэмэх, preserving older text values. Certificate status (5.5) is required; new-packaging supplier, MOQ and lead days are optional details under 5.6. G1-F7 mock-up files and their history appear as 5.7.

Gate 1's Хүнсний аюулгүй байдал ба хадгалалт section contains required prohibited-ingredient check (6.1), process flow/CCP requirements check (6.2), storage test result (6.3), actual-packaging check (6.4) and test date (6.5). The former Gate 0 safety fields now follow as required allergen selections (6.11), required high-risk ingredient selections (6.12), optional shelf life in hours (6.13) and optional technological risk notes (6.14). Existing safety values and added choices are migrated from Gate 0 to Gate 1. Gate 0 no longer displays or requires these fields. Test record/photo files (6.6), laboratory (6.7), test duration in days (6.8), result due date (6.9) and QA risk assessment files (6.10) are optional. G1-F5 and G1-F6 histories are displayed in the section, and partial draft saves remain allowed.

Gate 1's Нэвтрүүлэлтийн маркетинг section contains campaign name (7.1), key message (7.2), launch marketing idea (7.3) and its file history (7.4). Product photos also live in marketing, while COGS Excel uploads live in the recipe-cost section. All Gate 1 fields and uploads are shown in their sections once; no standalone bottom field or upload area is rendered. Empty field subsets remain empty rather than falling back to the whole form.

Gate 2's first section is Үйлдвэрлэл, with the subtitle Үйлдвэрт бүрэн хэмжээгээр ижил гарч байна уу? Its existing production fields retain 1.1–1.10; the signed technology-transfer file is required as 1.11, mass-trial file history is 1.12, and quality-standard file history is 1.13. These uploads appear only in this section. The separate unit-weight variation input is removed. Both submission and approval require the signed transfer document.

Gate 2's Эцсийн өртөг ба ашиг section groups the recipe editor (2.1), optional change reason (2.2), packaging cost (2.3), final COGS (2.4), target limit (2.5), COGS gap/status (2.6), required VAT-exclusive invoice price (2.7), actual CU margin (2.8), CU margin shortfall (2.9), actual supplier margin (2.10), invoice-price status (2.11), overall cost status (2.12) and required supplier quote history (2.13). Invoice status compares 2.7 against Gate 0 3.8 with the same configured Amber percentage as COGS. Overall status takes the worse result; missing inputs stay pending unless a known result is already Red. Red decisions follow the existing FFM → Merchandising Director approval route. The duplicate final recipe-version control and G2-F11 Excel upload are removed; historical files remain downloadable and internal recipe version tracking remains automatic.

Gate 2's Хүнсний аюулгүй байдал ба хадгалах хугацаа section contains required microbiological result (3.1), optional chemical result (3.2), required approved shelf life in hours (3.3), required laboratory report (3.4), optional shelf-life report (3.5) and required HACCP/CCP plan (3.6). File histories appear only in this section. Both submission and approval check the required fields and uploaded documents; partial drafts remain allowed. Historical approved shelf-life values in days are converted to hours without overwriting explicit hour values.

Gate 2's Шошго ба савлагаа section contains required declared allergens (4.1), repeatable nutrition rows per 100 g (4.2: kcal, protein, fat labeled Тослог, carbohydrate, sugar and salt), label check (4.3), final label design file (4.4) and final packaging specification file (4.5). At least one complete nutrition row and both uploads are required before submission or approval. Partial drafts are allowed; file histories appear only in this section.

Gate 2's Нэвтрүүлэлтийн бэлэн байдал section groups launch date (5.1), the read-only Gate 0 planned date (5.2), calculated delay in days (5.3), optional date-change reason (5.4), store count (5.5), first-order units (5.6), barcode (5.7), SKU-code request check (5.8), POS name/price check (5.9), first two weeks' ingredient/packaging readiness (5.10) and storage condition (5.11: 0–5 °C, −18 °C or room temperature). Fields 5.1 and 5.5–5.11 are required for submission and approval, with partial drafts allowed. Delivery schedule and the G2-F10 allocation-plan upload are removed. Historical files remain downloadable; historical temperatures from 0 to 5 °C and −18 °C map to their matching storage conditions.

Gate 2's Нэвтрүүлэлтийн маркетинг section contains the required promotion yes/no check (6.1), promotion type (6.2: discount, 1+1, bundle, tasting or other), budget in tugrik (6.3), start/end dates (6.4–6.5), optional channel checkboxes (6.6: store POP, social, CU app, other) and optional marketing-plan file history (6.7). Fields 6.2–6.5 become required when 6.1 is Yes; their stars update as the selection changes. Submission and approval enforce these requirements, while drafts may be partial. Channel selections persist as ordered child records. Recognized historical channel/type labels are migrated, and existing channel notes are retained.

Gate 2's 45 хоногийн зорилт section contains required target APSD (7.1), required 45-day write-off percentage (7.2), optional margin after write-offs (7.3) and optional target-change reason (7.4). Targets initially use Gate 0 values and remain editable; saved targets take precedence. Both submission and approval require 7.1 and 7.2, while partial drafts are allowed. The old same/changed selector and its field-locking behavior are removed.

The shared recipe editor is in Gate 1 section 1.4 and Gate 2 section 2.1. It stores gross ingredient quantities per finished product, captured price per kg, per-product packaging cost and label price. Gate 1 section 1.5 shows label price beside packaging cost; both contribute to calculated COGS and carry forward to Gate 2:

```text
Ingredient cost = gross grams / 1000 * price per kg
Unit COGS = sum(ingredient costs) + packaging per product + label price per product
```

Draft editors can add, update and remove lines and edit packaging. An omitted line price uses the ingredient catalog price; saved lines retain their captured prices. Each successful recipe or packaging save increments the recipe version and records an activity. The API and CSV export use the same unit-cost calculation. Legacy ingredient yield, batch size, batch yield, labor and overhead do not enter this calculation. Existing recorded weights are retained and treated as gross weights.

When recipe lines exist, recipe COGS takes precedence. Otherwise the comparison uses Gate 1's optional typed COGS, then nonzero packaging and label cost. Gate 2 uses the shared recipe and Gate 1 fallback. Derived values are recalculated server-side and cannot be overridden by posted read-only values.

Both Gate 1 and Gate 2 show COGS status against the Gate 0 limit:

- Green: COGS is at or below the limit.
- Amber: above the limit, within the configured percentage allowance (5% fallback).
- Red: above that allowance.
- Pending: required source values are missing or the limit is not positive.

Gate 1's `amber_band` and `send_to_director` fields remain stored and calculated, but are hidden in the frontend.

Gate 2 production fields 1.1–1.10 are required, marked with a red asterisk: drafts may be saved partially, but submission and final approval require every value. The weight target must lie within the limits. Section 5 copies the planned date from Gate 0 section 1.6 and calculates actual launch date minus planned date: positive means delayed, negative means earlier. ISF Manual is available only for ISF developments. Invoice-based margins are calculated from the available pricing inputs.

## Launch GO and Gate 3

Launch GO's Day 7, Day 14 and Day 30 checklists are editable immediately by every signed-in user, including during review, even when the launch timestamp is missing or in the future. Launch timestamps remain historical information and are retained across re-entry.

Day 7 contains fields 1.1–1.12 with the subtitle Төлөвлөгөөний дагуу эхэлж байна уу? Day 14 contains the same fields numbered 2.1–2.12 inside its own section. Day 30 follows directly below Day 14 with the same fields numbered 3.1–3.12 and the same required values before submission or approval. Check date (.1), sample weight in grams (.2), sample result (.3: Шаардлага хангасан / Залруулах шаардлагатай / Шаардлага хангаагүй) and complaint count (.9) are required before submission or approval; partial draft saves are allowed. Reason/action (.4) is required only for Шаардлага хангаагүй and optional for Залруулах шаардлагатай. Actual APSD (.5), read-only target APSD (.6), calculated achievement (.7), actual write-off/status (.8), optional customer satisfaction NPS percentage (.10, −100 to 100 with up to two decimal places), promotion-period check (.11) and quality report/photo history (.12) complete each section. NPS appears among the input fields before the upload area and is stored independently for each day. Write-off status compares against Gate 2 7.2: Green at or below target, Red above, Pending if either value is missing. Each day stores its own values and retains its separate L7F8, L14F10 or L30F11 file history.

Target APSD is read-only from Gate 2 section 7.1. Achievement is actual APSD / target APSD * 100: Green at 100% or above, Amber from 80% to below 100%, and Red below 80%. Missing or zero targets produce no percentage. Each day has one report/photo slot with upload history. Gate 2 quality standards remain available as reference documents.

Launch GO's Шийдвэр section follows the Day 30 checklist, with the subtitle Яаж үргэлжлүүлэх вэ? Decision 4.1 is required (Үргэлжлүүлэх / Засах / Зогсоох). Optional action rows 4.2 store what, who and a date; rows can be added, edited and removed, and each entered row must be complete. The decision must be saved before advancing to Gate 3. Saving a decision records it without automatically changing the stage. Every signed-in user may save it during preparation or review; historical and completed views remain read-only.

Anyone can submit Launch GO for review after completing required fields, without waiting for elapsed days. All three core role approvals are required to move from Launch GO into Gate 3, with no director approval at Launch GO. Gate 3 requires all three core approvals plus Merchandising Director for completion. Visiting the dashboard or detail page never advances the stage automatically. The retired `open_due_gate3` command is a harmless no-op for compatibility with existing scheduled calls.

Gate 3 opens with the Хугацаа section and subtitle Төлөвлөсөн хугацаандаа гарсан уу? Fields 1.1–1.4 show the planned date from Gate 0 1.6, actual launch date from Gate 2 5.1, calculated late days (zero for early/on-time launches) and the delay reason from Gate 2 5.4. These source and calculated fields are read-only; posted overrides are ignored.

Gate 3's **Борлуулалт ба ашиг** section asks *Зорилтоо биелүүлсэн үү?* Fields 2.1–2.8 contain actual 45-day APSD, target APSD from Gate 2 7.1, APSD difference/attainment/status, actual write-off %, target write-off from Gate 2 7.2, calculated margin after write-off (Gate 0 3.9 minus Gate 3 2.4), target margin from Gate 2 7.3, and out-of-stock store-days %. APSD status follows Launch GO: Green at 100% or above, Amber at 80% to below 100%, Red below 80%, and Pending for missing data or zero targets. Source fields and calculations are read-only and refresh from their source gates; APSD calculations update while typing. Gate 3 2.6 subtracts the actual 45-day write-off percentage from Gate 0 total margin including rebate, updating while typing and recalculating on load and save. Missing inputs remain blank. Negative profit is allowed. G3-F1 is retired from the upload slots; existing extract downloads remain available.

Gate 3's **Чанар ба хэрэглэгч** section asks *Хэрэглэгчид сэтгэл ханамжтай байна уу?* Field 3.1 combines Day 7 and Day 14 results from Launch GO. Field 3.2 is the complaint count over the first 45 days and is required before submission or approval; zero is valid. If the count is positive, both 3.3 (multiple complaint types: taste, foreign body, spoiled, weight, packaging, other) and 3.4 (whether complaints are closed) become required. Field 3.5 contains the optional G3-F3 complaint-register upload and its history, and 3.6 captures main customer comments. Partial drafts remain saveable. The CSAT control and G3-F2 sample-register upload are retired, with historical values and downloads retained. Recognized legacy complaint types are copied to the new relational selection records; original notes remain available for reference.

Gate 3's **Урамшуулал** section asks *Урамшуулал үр дүнтэй байсан уу?* and appears only when Gate 2 6.1 is Yes. Read-only 4.1 copies the promotion budget from Gate 2 6.3; editable 4.2 records incremental profit during the promotion in MNT; read-only 4.3 is the ratio 4.2 / 4.1 (not multiplied by 100). ROI updates while typing and is recalculated on the server; missing profit or a missing/zero budget leaves ROI blank. Negative incremental profit is allowed. Turning promotion off hides the section and preserves previously saved incremental profit.

Gate 3's **Шалтгаан ба сургамж** section asks *Яагаад ийм үр дүн гарсан, дараа нь юуг өөрөөр хийх вэ?* Field 5.1 is shown when any Gate 3 APSD, Gate 2 cost/invoice/overall status, or Launch GO APSD/write-off/sample result is Amber or Red. The diagnosis dropdown contains demand, price, quality, availability, supply, marketing and other. When a diagnosis is selected, field 5.2 appears and evidence is required before submission or approval. Field 5.3 contains repeatable lesson rows: type (Continue / Stop / Change), what, why, and tag (Ingredient / Format / Supplier / Issue). At least one complete row is required before submission or approval; partial drafts remain saveable. Users can add, edit and remove rows. Earlier lesson text is copied into rows during migration and retained in its original columns; migrated rows may need their why/tag completed for review. The Lessons page displays the saved rows and retains support for older lesson records.

Gate 3's **Шийдвэр ба шилжүүлэлт** section asks *Цаашид юу хийх вэ?* Required decision 6.1 is Expand, Continue unchanged, Improve or Remove. Expand requires a positive new-store count and an expansion date (6.2). Improve requires at least one complete action row with what, who and when (6.3). Remove requires a stop date and a plan for remaining raw materials and packaging (6.4). All five existing read-only handover checks remain unchanged and are grouped at 6.5. For Expand, Continue and Improve, 6.6 requires a handover-package description/reference (procedure form No. 13) and a G3-F4 file. Requirements are enforced on submission and every approval; drafts may be partial. Switching decisions preserves saved inactive plans. Saving a business decision does not complete the process; all four Gate 3 role approvals are still required.

Handover checks recognize Gate 2 values and relevant Gate 2 file records. The Recipes and Lessons pages expose the corresponding saved information.

Structured gate transitions retain action, actor, timestamp and linked audit events. Ordinary saves and uploads do not reset gate timing. Historical timestamps remain unknown when there is no recorded source.

## Database structure

Each process has one permanent `development_food.id` (`Food.pk`). Gate 0-3 use `development_gate0` through `development_gate3`, with that same `development_id` as both primary key and foreign key. Gate fields use individual typed columns; selections and repeating rows use child tables. Active gate records are not JSON payloads.

`development_launchcheckpoint` stores one row per `development_id` and `day` (7 or 14). Its foreign key was renamed from `food_id` to `development_id`. Check dates, results, actual APSD, actions and complaints use individual columns. Target APSD is read from Gate 2 and achievement percentages are calculated.

| Upload | Current storage |
| --- | --- |
| G0-F1 through G0-F4 | `development_gate0_files` |
| G1-F1 through G1-F9 | `development_gate1_files` |
| G1-F10 marketing idea | Latest reference in `development_gate1.marketing_idea_file`; versions in activities |
| G2-F1 through G2-F11 | `development_gate2_files` |
| G2-F12 ISF Manual | `development_activity` |
| G2-F13 quality standard, section 2.10 | Latest reference in `development_gate2.quality_standard_file`; versions in activities |
| G3-F3/G3-F4 (G3-F1/G3-F2 history retained) | `development_gate3_files` |
| Launch Day 7 / Day 14 / Day 30 reports | `development_activity`, slots `L7F8`, `L14F10` and `L30F11` |

Gate file tables store `development_id`, slot code, file path, original filename, uploader, upload time and an optional audit-event link. Direct gate file references also have filename, uploader and upload-time columns. Saving ordinary gate fields preserves these managed upload fields.

File contents remain under `.store/media/activities/<development_id>/`. Downloads require authentication. Dedicated gate file URLs and previous activity download URLs remain supported, including earlier versions.

The baseline schema excludes these unused Launch checkpoint columns: `sample_weight`, `sample_texture`, `sample_taste`, `sample_notes`, `sales_notes` and `complaints_details`.

When present, original gate JSON is retained in `development_gate_data_archive`, and the application reads its legacy values and conversion issues. The authorized test-data reset cleared the local developments, their related records, legacy archives and orphan records. Accounts, catalogs and workflow configuration were retained. New installations start with empty process and archive tables.

The application now has one migration, `development/migrations/0001_baseline.py`, generated from the current models. It includes workflow groups/access defaults, dropdown defaults and the VAT setting. Its replacement metadata recognizes databases with all 42 original migrations applied. Fresh databases create the final schema directly. Partially migrated legacy databases must finish the original migration history before using this baseline; see [migration baseline](docs/migration-baseline.md).

See [the database guide](docs/database.md) for relationships and SQL examples. Keep future incremental migrations and back up the database and media before schema changes. SQLite decimal snapshots have precision limits; use the application's Decimal calculations for full intermediate precision.

## Configuration and deployment

Gate approval and next-gate emails support SMTP with dynamic recipients from user personal information. See [email setup](docs/email-notifications.md) for SMTP variables, the required email worker, delivery retries and verification. Notifications are disabled until configured.

See [production handoff](docs/production-handoff.md) for the ordered developer and sysadmin steps, remaining release work and acceptance checks for the LAN-only Linux deployment.

The stack is Django 4.2.30 and Django REST Framework 3.15.2. PostgreSQL is the default database; its Psycopg driver is in `requirements.txt`. Local SQLite dependencies are in `requirements-local.txt`. The application uses server-rendered templates, static CSS/JavaScript, Django sessions and Django admin.

For PostgreSQL, create a separate application database and user, install `requirements.txt`, and set environment variables. See [PostgreSQL setup](docs/postgresql.md) for Linux installation and empty-database initialization. `.env.example` documents the settings; the application does not automatically load that file.

```powershell
Remove-Item Env:CUFOOD_SQLITE -ErrorAction SilentlyContinue
$env:DB_NAME = 'cu_food'
$env:DB_USER = 'cu_food'
$env:DB_PASSWORD = '<your database password>'
$env:DB_HOST = '127.0.0.1'
$env:DB_PORT = '5432'
$env:DEBUG = '1'
python -m pip install -r requirements.txt
python manage.py migrate
python manage.py createsuperuser
python manage.py runserver
```

For production, set `DEBUG=0`, a non-default random `SECRET_KEY`, explicit `ALLOWED_HOSTS` and the production database credentials. Run migrations and `collectstatic`, configure a WSGI server and static asset serving, and use HTTPS. Preserve authenticated application downloads for uploaded files. Start with an empty PostgreSQL database; do not run `seed_demo` or import `db.sqlite3`. Production hosting and live PostgreSQL execution have not been verified in this workspace. Upgrade Python and Django to supported versions and validate the application before production use; Django 4.2 security support ended in April 2026.

## Verification and API

```powershell
$env:CUFOOD_SQLITE = '1'
$env:DEBUG = '1'
python manage.py check
python manage.py makemigrations --check --dry-run
python manage.py test
```

Tests cover gate forms, costing, role and time restrictions, approval sequencing, Launch checkpoints, file histories, authenticated downloads, API responses, baseline schema creation and setup defaults. Automated checks in this workspace use SQLite.

Authenticated read endpoints:

- `GET /api/foods/`
- `GET /api/foods/<id>/cost/`


Application writes use CSRF-protected server-rendered forms.

```text
config/                 settings, URLs and WSGI
development/           models, forms, workflow, views and APIs
  migrations/           schema and historical data migrations
  management/commands/  seed_demo and open_due_gate3
templates/             server-rendered screens
static/                logo, styles and browser behavior
docs/                  database guide
```
