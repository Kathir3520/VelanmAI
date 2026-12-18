# Round 2 changes: My Farm, crop follow-ups, professional UI

Read this whole file before starting. Work through it top to bottom without stopping for approval.
Keep everything from the earlier spec that this file does not change (4 tabs, Ask, Weather, Mandi, Disaster Claim, safety rules, free/open-source only, Tamil + English).

## 0. Safety first: don't lose any work
1. If anything from the previous task is unfinished, finish it first. Then run `git status` and commit everything with the message "checkpoint before round 2".
2. Never run `git reset --hard`, `git checkout -- .`, `git clean`, or delete the database or data files. Never overwrite files in `data/` without first copying the old ones to `data/_old_samples/`.
3. Work in small steps. **Commit after each section below** (R2-1, R2-2, …) with a clear message.
4. Keep a checklist at the top of `PROGRESS.md` under "Round 2". Tick each item as it's done. If your session or usage limit ends mid-way, the next session must be able to read PROGRESS.md and continue from the first unticked item.
5. Run the existing tests after each section. Don't move on with failing tests.

## R2-0. Data packs (only if present; don't wait for missing ones)
- If `farm_data_real/` exists: follow `farm_data_real/IMPORT_INSTRUCTIONS_FOR_CLAUDE_CODE.md`.
- If `tn_district_soil/` (or a folder containing `SOIL_IMPORT_FOR_CLAUDE_CODE.md`) exists: follow that file.
- If `data/paddy_doctor/` exists: build the DINOv2-small photo matcher (up to 200 images/class, hold out 20/class for testing). Map the classes: blast→blast, brown_spot→brown_spot, bacterial_leaf_blight→blb, dead_heart→stem_borer, normal→healthy. If the match is weak, say "not sure, ask the agriculture officer". Make sure `data/paddy_doctor/` is in .gitignore.
- Voice notes, own leaf photos and village soil values are **not** provided yet. Leave them listed in NEEDS_FROM_YOU.md and don't block on them.

## R2-1. My Farm starts empty: "Add crop" only
- Remove all pre-added or demo crops from My Farm for a normal user. The first screen shows an empty state: a short line ("Add your first crop to get a daily plan" / "உங்கள் முதல் பயிரைச் சேர்த்து தினசரி திட்டம் பெறுங்கள்") and one primary **Add crop** button.
- The demo can still load a demo crop, but only through the hidden demo controls (logo long-press), never by default.
- Farm details (district → village, acres) are asked inside the Add crop flow the first time, then remembered for the next crop.

## R2-2. Add crop flow with search suggestions
Use a bottom sheet / full-screen step flow with one question per screen and a back button:

1. **Which crop?** A search box with live suggestions as the user types.
   - Match `name_en`, `name_ta` and `aliases` (Tanglish, e.g. "nel", "ulundu", "kadalai") with rapidfuzz on the backend, or a small fuzzy match on the frontend. Typing Tamil or English letters both work.
   - Show suggestions instantly from the first letter: crop photo thumbnail + Tamil name + English name.
   - Before typing, show a "Best for your land now" row (from season + district soil + suitability engine) and then all crops A–Z.
   - Mark crops with `support_level=basic` with a small, neutral "basic plan" label. Paddy has the full plan.
2. **Where?** District → village (skip if already saved).
3. **How much land?** Acres. Also accept cents and convert them.
4. **Already planted?** Two big choices:
   - **Not yet: new farmer path.** Ask the planned sowing date (default: today), then show the suitability card, shopping list (no pesticides pre-bought) and the plan.
   - **Yes: existing farmer path.** Ask when it was sown or transplanted: a date picker, or "about how many days ago", or "pick the stage" from `crop_stages.csv` with stage photos/names. Then show the current stage, **missed tasks** (with catch-up advice from `if_missed` / `late_until_day`) and the next 7 days.
5. **Done**: the crop appears in My Farm as a card.

## R2-3. Crop card with a real photo
- Each added crop shows a card: crop photo, Tamil + English name, acres, village, current stage, "Day N", and the next task with its due day.
- Photos: one real photo per crop in `crops.csv`, stored locally in `frontend/public/crops/<crop_id>.jpg` (also used in the search suggestions).
  - Get them from **Wikimedia Commons** (free licence only: CC0, CC-BY, CC-BY-SA). Resize to 400 px wide and compress to under 60 KB each.
  - Record each file's source URL, author and licence in `frontend/public/crops/CREDITS.md`, and show "Photo: Wikimedia Commons" in the About page.
  - If no good photo is found, use a neutral placeholder. Never use AI-generated images.

## R2-4. Tap a crop to open its daily schedule
The crop detail page shows:
- **Today**: the tasks due today, each with a tick box, a Listen (speaker) button and a short "why".
- **Missed**: overdue tasks with catch-up advice (existing farmer path), or "Nothing missed".
- **Next 7 days**: grouped by day.
- **Stage timeline**: a horizontal progress bar with stages from `crop_stages.csv`, current stage highlighted.
- **Alerts** for this crop: weather and pest check tasks.
- Ticked tasks are saved. Weather rules can move a task (e.g. "rain expected, do it tomorrow") and must say why.
- Crops with basic support show the stage timeline plus general stage tips, with a clear note: "Detailed daily plan available for paddy; basic plan for this crop."
- Keep all the earlier My Farm logic (alerts with Listen / Investigate / Ask about this / OK-Later, pesticide check tasks, schemes card). This is a layout change, not a logic rewrite.

## R2-5. Crop health follow-up reminders (new feature)
Goal: when a farmer asks in **Ask** about a disease or pest problem in their crop, the app remembers it and checks back after 2–3 days.

- **Detecting it:** after each Ask answer, run a small classifier step (LLM with a strict JSON output, temperature 0) to decide if the user described a **health problem in their own crop** (disease, pest, yellowing, spots, wilting, etc.). Output: `{is_crop_problem: bool, crop: str|null, problem_summary_ta: str, problem_summary_en: str}`. General questions ("what is blast?") are **not** problems.
- **Saving it:** a new DB table `followups` with: `id, chat_id, crop, problem_summary_ta, problem_summary_en, created_at, due_at (created_at + 2 days, using the demo clock), status (pending | shown | answered | dismissed), last_reply, outcome (better | same | worse | null)`. Don't create duplicates for the same chat + crop within 2 days.
- **Showing it:** when `due_at` has passed, show a reminder card at the **top of My Farm**, above other alerts:
  "2 நாட்களுக்கு முன் உங்கள் நெல் இலைப் புள்ளிகள் பற்றி கேட்டீர்கள். இப்போது பயிர் எப்படி இருக்கிறது?" / "2 days ago you asked about leaf spots on your paddy. How is the crop now?"
  - Buttons: **Reply** (main), **Dismiss**.
  - Quick chips: **Better / Same / Worse**.
- **Reply:** opens Ask **in the same chat thread** as the original question, with a system-inserted line showing the original problem. The farmer types or speaks a reply. The AI continues from that chat's history:
  - If **worse**, ask for a photo, then suggest the agriculture officer / KVK and the dose only through the existing dose engine.
  - If **better**, give a short "keep checking" note.
  - Mark the followup `answered` and store the outcome.
- **Rule:** Ask answers must still **not** use My Farm data (crops, acres, village). The follow-up only links back to the **same Ask chat**. My Farm only displays the reminder card.
- **Demo:** the existing "skip day" demo control must make the follow-up appear after 2 skips. Add it to the demo script and `demo_check`.
- All texts in `ta.json` / `en.json`. Add tests: problem detected → followup created; general question → none; due date passed → card shown; reply → status answered.

## R2-6. Professional UI (much smaller, cleaner, less "AI-looking")
The current icons and text are too big. Make it look like a real, professional mobile app:
- **Type scale (mobile):** body 15 px (Tamil 15 px with line-height 1.55), secondary text 13 px, card titles 16 px semibold, page titles 20 px semibold. No text above 22 px except numbers in a stat (max 28 px).
- **Icons:** one outline icon set only (lucide-react), 20 px in lists/cards, 22 px in the bottom tab bar, stroke 1.75. **No emojis anywhere** in the UI.
- **Layout:** 16 px page padding, 12 px gap between cards, cards with 1 px border (`#E5E7EB`) and 12 px radius, very light or no shadow. No gradients, no glowing or colourful blobs, no big illustration headers.
- **Colour:** neutral background `#FAFAF5`/white, text `#1F2937`, secondary `#6B7280`. Primary green `#1B5E20` used only for main buttons, active tab and progress. Amber `#F9A825` only for warnings. Red only for the Disaster Claim button and danger.
- **Buttons:** height 44 px (tap target stays ≥ 44 px), 15 px text, one primary button per screen.
- **Bottom tab bar:** 4 tabs, 22 px icons + 11–12 px labels. The Disaster Claim button becomes a compact red pill (icon + "Claim / இழப்பீடு") in the top bar, not a huge floating button.
- **Copy:** short, plain, human wording. Remove AI-sounding phrases ("I'm your smart AI assistant!", "Let's get started on your journey"). Don't mention "AI" on screens except in the About page.
- Check every screen at 360×800 and 390×844 in both Tamil and English. Long Tamil words must wrap, not overflow.
- Take screenshots of each main screen after the change and save them in `docs/screenshots/round2/`.

## R2-7. Finish
1. Run all tests and `demo_check --times 2`. Update the demo script for the new flows (empty My Farm → add paddy as an existing farmer → see missed tasks + today → Ask about leaf spots → skip 2 days → follow-up card → reply).
2. Update README.md (new flows, demo steps) and NEEDS_FROM_YOU.md.
3. Commit. **Don't push.**
4. Report in simple words: what changed, the test results, timings, anything that didn't work, and what's still needed from me.
