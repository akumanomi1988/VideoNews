---
name: news-video-workflow
description: Operate this repository's VideoNews AI Studio MCP workflow for sourced NewSphere news research, Rubber Hose illustrated video production, QA, recovery, and owner-authorized YouTube publishing.
---

# Repository-local VideoNews workflow

This skill belongs to this checkout. Before operating VideoNews, read the
canonical plugin instructions and the repeatable production runbook:

1. `chatgpt-plugin/skills/news-video-workflow/SKILL.md` — intent handling,
   editorial decisions, project contract, tools and publication rules.
2. `chatgpt-plugin/skills/news-video-workflow/references/reproducible-production-runbook.md`
   — exact preflight-to-delivery sequence, recovery checks and the observed
   production reference.
3. Before drafting any narration, read and apply
   `chatgpt-plugin/skills/news-video-workflow/references/script-direction.md`,
   including its editorial line, NewSphere voice, entertainment edit, reusable
   hook, beat-map and script prompt. NewSphere gives the correct sourced facts
   and then its own declared opinion (`editorial_stance`). The opinion is right
   of centre: liberal-conservative, belonging to no party, with the central
   government scrutinised first and the facts never bent. It looks for broken
   promises, contradictions, who pays, figures that do not add up, double
   standards and unanswered questions, answers the best counter-argument and
   closes with a verdict marked as opinion, aimed at decisions and public conduct,
   never at vulnerable groups or victims. Narration should be dynamic,
   passionate, conversational and ironic when it fits; rewrite numerical
   catalogues and flat exposition before generating voice. Follow its retention
   structure for the format: the video title read aloud as the first sentence
   (`working_title`, checked as `opening_reads_title`; daily brief: then "Esto es
   NewSphere." and a one-line menu; single story: "Bienvenidos a NewSphere."
   before it; Short: the title-hook and nothing else), the sharpest supported
   tension by ~20 seconds, the first hard fact by ~40, and a closing with the
   polarizing question and the only like/subscribe request (`early_cta` false).
   The daily default is a three-story `DAILY_BRIEF` plus at least two 9:16
   Shorts; pick stories people already argue about (conflict, named public
   figures, breaking events, technology, games, space) over statistics
   explainers. Read the visual and production-standard guidance when
   those stages are part of the request.
4. Before saving titles, descriptions or tags, read and apply
   `chatgpt-plugin/skills/news-video-workflow/references/packaging-seo.md`:
   provocative, sourced title (subject + fact + conflict or verdict) within 90
   characters that the opening reads aloud, a thumbnail that says one
   provocative thing (never a list of labels), description opening lines that
   repeat the subject, 10-15 natural Spanish tags and 2-3 `hashtags`. Fix the
   flags in the returned `packaging_diagnostics`.
5. Before storyboarding, also read
   `chatgpt-plugin/skills/news-video-workflow/references/visual-direction.md`.
   It governs scene illustrations and deterministic GraphicsEngine charts:
   graphics share the RUBBER_HOSE palette and inked paper feel, use a layout
   that explains the data, and animate only from verified acoustic cues. For music,
   use only an intact, catalog-verified track with explicit commercial rights;
   when one fits, start very quietly (`music_level=0.06`, `ducking=10`), otherwise
   record no music. Generate narration with `provider="auto"`. Studio checks
   local Voicebox, then the private LAN, then local Kokoro. For current NewSphere
   videos it prefers the Spanish male Voicebox profile Nuno and excludes Guille/
   Guillermo and Dani from automatic selection; it falls back to `em_alex` if
   Voicebox is unavailable. Report the actual provider, profile and route.

Use the MCP tools exposed by this repository's configured VideoNews server.
Start with `studio_status`, then operate one project ID sequentially. Confirm
actual tool results, persisted state and real artifacts; a local handshake is
not proof of a live ChatGPT connection. Never invent news, timing, provider
success, QA evidence or upload results. Do not bypass owner publishing policy,
and do not retry an upload with an uncertain outcome.

For the full step-by-step sequence, read the repository's
`chatgpt-plugin/skills/news-video-workflow/references/reproducible-production-runbook.md`.
The notes below capture failure modes that changed what a successful run means.

Follow the user's requested control level: exploration/recommendation stops
before production, creation stops before publication unless explicitly asked,
and create-and-publish proceeds only when the current local owner policy and
quality gates allow it.

## Operational lessons from real Windows production

For automation and legacy-cap removal, see `docs/AUTOMATED_PRODUCTION.md`.
The maintained autonomous task prompt is
`chatgpt-plugin/skills/news-video-workflow/references/autonomous-production-task.md`.
Use the checkout's current guidance for each run rather than relying on an older
installed plugin copy. Read script direction for writing, visual direction for
storyboarding and the production standard for release; do not load unrelated
global skills as another source of VideoNews policy.

- **Treat `studio_status` as instance-specific.** If the active MCP reports a
  missing token, stale settings, or unavailable capability while a fresh local
  Studio check disagrees, do not call the system healthy and do not mutate the
  project until you identify the instance/config difference. The local
  `VideoNewsStudio` method is an acceptable recovery path only when the active
  host is demonstrably stale and the Studio's own method is used. Report that
  recovery; never imply it was a ChatGPT Desktop MCP call.
- **Read the actual tool contract before calling it.** For `generate_images`,
  use the `StylePreset` enum key `RUBBER_HOSE` for NewSphere art, not a display
  label. Write news-specific prompts (who acts, how many, where, when, object,
  visible change, 3-5 sourced details); the preset supplies the 1930s hand-inked
  look. Public figures named in the reporting may be drawn as recognisable
  editorial caricatures in that idiom (exaggerated identifying features, never a
  photorealistic likeness); private individuals, bystanders, minors and victims
  stay anonymous. Stage invented scenes as real moments: blocking, eyelines,
  motivated practical light, believable props and depth, not a stagey diorama. Use `thumbnail_layout="rubber_hose"` with a loud, alarming 2-4 word CAPS bait hook (honest; see packaging-seo.md). A
  rejected style is a preflight failure; check
  `list_assets` before retrying so completed paid assets are not regenerated.
- **Windows MCP workers must not emit Colorama output.** Colorama may wrap the
  host's protocol stream; `print()` can raise `OSError: [Errno 22]` before a
  provider call or after its side effect. Use structured job results/logging.
  If this error occurs, inspect `get_job`, PID/heartbeat, project JSON and file
  hashes before deciding whether to resume. Do not infer provider failure from
  the tool error alone.
- **Kokoro alignment failures are transcript-specific.** Read
  `alignment_failure.json`; very short sentence fragments can have low acoustic
  confidence. Rewrite only the problematic sentence naturally, preserve the
  exact scene IDs/order with `save_script`, confirm valid assets remain linked,
  and rerun voice once. Never invent word times or start concurrent synthesis.
- **Packaging is part of the brief, not a label at the end.** Apply
  `packaging-seo.md`: settle the title as `working_title` before the script,
  because the narrator reads it right after the welcome and the renderer draws
  it as the opening headline card; save metadata before rendering. Keep the
  title within 90 characters, make thumbnail and opening promise the same thing,
  put the entity and topic in the first description lines, keep 10-15 natural
  Spanish tags under 500 characters, and save 2-3 `hashtags` (the uploader
  appends those missing from the description; tags never become hashtags).
  `review_video` blocks long-form release when the opening does not read the
  title, the rendered headline is stale, or the thumbnail text is a label list
  or uses unsupported characters. Never use invented urgency, fake exclusives,
  keyword stuffing or claimed metrics.
- **Use unmarked illustrations and exports.** Keep IA badges out of images,
  thumbnails and renders. Set the YouTube declaration according to
  the packaging guidance, independently from internal asset provenance.
- **Metadata preflight is not an upload.** The uploader currently accepts base
  language codes such as `es`; use `language: "es"` for YouTube metadata even
  when the narration/brief uses `es-ES`. Saving metadata clears the stored
  thumbnail path, so recreate the thumbnail and rerun `review_video` afterward.
  If metadata/thumbnail validation fails before `videos.insert`, verify the
  project remains `draft` and has no `upload_started` audit before correcting
  and retrying the official Studio publish method.
- **Each explicit skill execution requests a new production.** Do not block
  because another video was published today. Check recent projects for topic
  duplication and unresolved uploads, not for a one-video-per-date quota.
  Preserve channel/visibility consent and per-project upload idempotency.
  Upload volume is unlimited; an earlier upload today never blocks a new run. Resume the current run after interruption rather than
  creating another project for the same invocation.
- **Do not equate a successful render with editorial release.** Inspect the
  actual contact sheet, check source support claim by claim, and distinguish
  this judgment from automated QA. Do not publish if the story, visuals,
  metadata, duration, aspect ratio, codecs, audio or subtitle timing has a
  critical defect.
- **Verify the upload by reading YouTube.** Call the official Studio
  `publish_youtube` once. Then use read-only YouTube Data API lookup to verify
  exact channel ID, title, public privacy, upload/processing state, duration,
  definition, tags/language, source credits and thumbnail. Verify local project
  state and audit. If the insert outcome is uncertain, never call publish again;
  reconcile only an unambiguous matching video ID. A returned thumbnail URL is
  evidence of a thumbnail, but does not by itself prove the API's synthetic
  media flag; report that flag only if observed.
- **Captions follow the verified upload.** `publish_youtube` reports
  `captions_status`. On `not_authorized`, tell the owner to run
  `.\.venv\Scripts\python.exe -m scripts.youtube_captions --authorize` once from
  the Windows console; never open a consent browser in an unattended run. After
  that grant, or on `failed`, call `upload_youtube_captions(job_id)`; it never
  uploads video and can backfill earlier published projects.
