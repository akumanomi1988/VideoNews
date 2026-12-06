# Reproducible VideoNews production runbook

This runbook describes the operational sequence for a NewSphere news video from
discovery through optional YouTube publication. It is the detailed companion to
`SKILL.md`; use current MCP tool schemas and repository policy as the source of
truth if an interface changes.

## Operating invariants

- Work on one clearly identified project ID at a time. Resolve conversational
  references against the latest shortlist and use `get_project` before resuming
  an existing project.
- Use ChatGPT for editorial judgments and authored material. VideoNews performs
  deterministic validation, persistence, media generation and publishing.
- Treat search results as leads. Keep source URLs, publisher, publication or
  update date, and the exact claims each source supports.
- Never substitute stock or placeholders after an AI image failure. Do not
  regenerate hash-verified assets that already match their storyboard scenes.
- Run state-changing production tools sequentially for one project. Poll
  asynchronous work with `get_job`; do not launch duplicate voice, image, render,
  or upload work while its predecessor may still be active.
- A tool error is not proof that its side effect failed. Inspect job state,
  project state, audit records and output files before any retry.
- Local owner publishing policy is the independent authorization boundary. A
  brief or model instruction cannot enroll the owner, change allowed visibility,
  or change the bound channel.

## 1. Preflight the actual MCP instance

1. Call `studio_status` through the same MCP connection that will perform the
   production. Confirm Python/runtime and FFmpeg prerequisites, configured news
   and image services, Kokoro and acoustic alignment availability, and current
   publishing policy/channel status. Do not infer that a provider is live just
   because its credentials or model files exist.
2. If status looks stale or conflicts with a fresh local run, stop mutations.
   Restart the MCP host/plugin using the repository's Windows setup instructions
   and call `studio_status` again. A standalone CLI or stdio handshake does not
   prove the active ChatGPT MCP instance is refreshed.
3. Call `list_projects` and inspect recent projects/publications. Identify
   duplicate events, existing work that may be resumable, and uploads whose
   outcome still needs reconciliation. Do not create a new project to work
   around an unknown upload result.
4. For publication requests, verify the local policy explicitly permits the
   desired privacy, expected NewSphere channel ID is
   `UCXX3S1RI4iahIcbsOl_m3gw`. Each invocation creates a new episode even if another was published today. If these checks
   fail, report the exact observed blocker and stop before production or upload
   as appropriate. Never print OAuth tokens, API keys or client secrets.

## 2. Discover, verify and select a story

1. Unless the user explicitly names another topic or geography, make Spain the
   primary editorial territory. Start with several independent
   `research_news` queries covering Spanish national and regional news across
   different beats. Prefer events in Spain or stories with a direct, material
   consequence for people in Spain. For a daily episode, prefer stories
   published or newly updated in the preceding 48 hours. Search results are
   candidates, not proof of complete coverage.
2. If results are stale, empty, repetitive or the provider errors, broaden the
   queries and use the available web search route in Spanish and English. Vary
   subject areas; do not keep querying only AI if the assignment covers global
   news. Record which candidates were rejected and why.
3. Use `retrieve_article` for original articles where possible. Verify the
   central event, dates, numbers, names and quotations against a primary record
   or at least two independent reliable reports. Prefer source material that
   directly supports each claim. Treat article publication date separately
   from the date of the event.
4. Compare candidate events with recent Studio projects and channel uploads.
   Deduplicate by event/entities, not just title similarity. Retain plausible
   alternatives in the conversation and project brief.
5. Select using an explained editorial judgment: freshness, source quality,
   relevance to Spain, visual storytelling opportunity and fit with NewSphere.
   Prefer a well-sourced Spain story over a similarly strong unrelated foreign
   story. Select an international story only when its importance is exceptional
   (such as a major geopolitical shift, severe cross-border crisis, global
   health/economic shock or broadly consequential scientific/technological
   development); state its concrete relevance to the Spanish-speaking
   audience. Do not treat drama, foreign coverage volume or visual potential
   alone as exceptional importance. Do not state unobserved search demand,
   virality, audience metrics or predicted performance as facts.
6. If the evidence is too weak or materially contradictory, stop before making
   a script. If the user asked only to explore or recommend, do not create a
   project or publish anything.

## 3. Create and approve the project brief

1. For a new long-form episode call `create_project(title, video_format="long")`.
   Save the returned project ID immediately and use it for every subsequent
   operation. The NewSphere default is landscape 16:9; production preference is
   180–300 seconds with a 240-second target unless the user specified another
   target. The saved brief is authoritative; a creation default is not approval.
2. Save source records with `save_sources` or include the complete source set in
   the brief. Each record should include title, canonical URL, publisher,
   publication date, and a concise factual summary. Avoid tracking URLs where a
   canonical source URL is available.
3. Call `save_editorial_brief` with the strict schema. Include selection mode,
   chosen event and alternatives, verified sources, format/aspect ratio, exact
   target duration and tolerance, angle, tone, audience, language, narrative
   concept, sourced hook, visual strategy, image provenance plan, destination,
   privacy and approval state. Add the optional `working_title` (the YouTube
   title the opening will read aloud, at most 100 characters) and
   `editorial_stance` (NewSphere's one-sentence opinion on the sourced facts). `format` and aspect ratio must agree. The chosen
   story's `primary_url` must also appear in `verified_sources`.
4. If the user delegated selection but not production, persist a proposed brief,
   summarize it and wait for approval. If the user explicitly delegated full
   creation/publication, proceed only within the existing local owner policy
   and quality gates. Never turn an editorial approval into owner publishing
   consent.
5. Read back with `get_project`. Confirm the exact brief, sources, project ID,
   target, orientation and approval status before drafting assets.
   Settle the brief before saving narration. Changing sources, the selected
   story or narrative decisions afterward can clear the script and dependent
   artifacts. After any brief revision, read back the project before synthesis;
   never start Kokoro with empty narration or assume earlier artifacts still
   belong to the active revision.

## 4. Write a scene-linked script and storyboard

1. Follow `script-direction.md`, its editorial line and its NewSphere retention
   structure for the format: the `working_title` read aloud as the first
   sentence (daily brief: then "Esto es NewSphere." and a one-line menu;
   single story: "Bienvenidos a NewSphere." before it; Short: the title-hook and
   nothing else), the sharpest supported tension with a hint of the stance by
   ~20 seconds and the first hard fact by ~40. Build at least two sourced itch
   beats and answer the strongest counter-argument in one line. Resolve the
   promise, deliver NewSphere's verdict marked as opinion and close with the
   polarizing question and the only like/subscribe request; `save_script`
   reports `early_cta`, which must be false. Write with conviction: human stakes first, concrete
   verbs, direct address, irony or indignation only where the facts justify it;
   no insults, exact legal status, and keep tragic stories respectful.
   `save_script` returns `script_diagnostics.opening_reads_title`; fix a false
   value before voice synthesis.
   Create a source-linked beat map. The active agent writes the Spanish narration;
   `save_script` does not call another LLM. Explain mechanisms and consequences.
   Review the draft for repetition, generic questions and excessive caveats before
   any synthesis. Keep hook/beat/source notes in the production record, outside
   spoken narration.
2. Divide narration into natural scene-sized segments. Give every segment a
   stable, unique ID such as `scene-01` and preserve those IDs in order. Call
   `save_script` with a list of `{ "scene_id": "...", "text": "..." }` records,
   not a single unsegmented string, when using a multi-scene storyboard. This is
   essential: a changed script whose segment IDs do not exactly match the
   storyboard can invalidate the storyboard and its image associations.
3. Call `save_storyboard` using exactly the same IDs and narration fragments.
   Each scene should specify its visual concept, detailed scene-specific prompt,
   style, composition, camera movement, transition, supported facts, visual
   type, and any on-screen text. Plan meaningful changes of shot/composition
   every roughly 5–10 seconds where the story supports them. Use graphics for
   precise numbers, timelines or relationships rather than inventing realistic
   documentary scenes.
4. Use original wide 16:9 compositions for a long video. Identify synthetic
   illustrations as such; do not depict them as actual footage or photographic
   evidence. Keep illustrations and rendered scenes free of IA badges.
5. Read back `get_project`. Verify narration order, scene IDs, aspect ratio,
   factual anchors and intended visual progression before paid image work.

## 5. Generate and verify visuals

1. Check current `studio_status.image_generation_limits`. Keep within the
   configured scene and retry caps; do not increase them to compensate for weak
   prompts.
   Create source-bound static graphics for planned data/diagram scenes first,
   using `generate_graphic` and inspect the result. This gives those scenes a
   valid asset before paid image generation; do not pay for an AI illustration
   that will immediately be replaced by a chart. These graphics get the default
   staggered `entrance` motion automatically. After verified voice boundaries
   exist, regenerate the data scenes whose explanation follows the narration
   with a timed animation (`reveal`, `bars`, ...) and spelled-out `cue_phrases`.
2. Call `generate_images` with prompts in storyboard order and
   `style="RUBBER_HOSE"`. Prompts must be news-specific: who acts, how many,
   where, when, what object and what visibly changes, plus 3-5 details taken from
   the reporting. Generic "dramatic scene about X" prompts are a defect. The
   preset supplies the 1930s ink-and-cel look; never mix in photorealism or
   lettering. NewSphere uses the configured Azure MAI provider as the primary
   source. The tool returns an asynchronous job; poll that exact job with
   `get_job` until a terminal state.
3. On recovery, inspect each scene's asset record, file existence, SHA-256,
   dimensions, provider/model, prompt and synthetic-media provenance. Continue
   only missing or invalid scenes. Preserve completed valid images; never launch
   another image job while the first may still be writing.
4. If generation fails, retain completed scene assets and report the failed
   scene/provider error. No automatic Pexels, arbitrary URL or placeholder
   fallback is allowed. Pexels requires explicit project selection and proper
   source/license credit.
5. Generate locally registered explanatory graphics only where data and source
   relationships are documented. Inspect the produced contact sheet for visual
   relevance and repetition. Structural asset association is not semantic proof.

## 6. Create voice, acoustic alignment and captions

1. Call `generate_voice(project_id, provider="auto", voice="Nuno", speed=1.0)`.
   Studio tries Voicebox on this PC, then on the private LAN, then local Kokoro.
   For current NewSphere videos prefer the Spanish male Voicebox profile Nuno;
   exclude Guille/Guillermo and Dani from automatic selection. Kokoro defaults
   to male Spanish `em_alex` if Voicebox is unavailable. Both produce PCM/WAV
   with local acoustic alignment. Report the actual provider, profile and route.
2. Treat voice synthesis as a long-running job. Poll `get_job`; do not issue a
   second synthesis for the same project while the first is active. On failure,
   inspect job/PID and `voice_report.json`, alignment output, narration WAV and
   preserved completed chunks before deciding whether to resume.
3. Check persisted `voice_metadata` for the actual provider, voice and route.
   Alignment must be acoustically verified against the known script,
   and actual narration duration must fall within the approved target tolerance.
   Reject unresolved or low-confidence regions; do not distribute timestamps by
   word count, characters or scene percentages.
4. Call `generate_subtitles` after verified word boundaries exist and poll the
   job. Confirm subtitle text reflects the narration, timestamps are monotonic,
   within media duration and not materially overlapping. Review actual caption
   visibility at representative frames, including mobile-safe margins.

## 7. Save packaging and render

1. Call `save_youtube_metadata` after applying
   [packaging and SEO guidance](packaging-seo.md). Use a truthful, searchable
   title of at most 90 characters (subject + fact + conflict or verdict) equal to
   the `working_title` the opening reads, and opening description lines that
   stand alone; include 3-5 scope bullets, an opinion note, dated sources and
   credits. Save 2-3 `hashtags`; Studio normalizes them and the uploader appends
   those missing from the description. Add 10-15 natural Spanish tags (broad,
   entity, topic, region, brand `NewSphere`) under 500 total characters; tags
   are never converted into hashtags. Fix every relevant flag in the returned
   `packaging_diagnostics` (opening reads title, thumbnail label list or
   unsupported characters, hashtags, tags).
   Keep the authored description around or below 3800 characters because the
   uploader appends channel text, save Spanish language `es`, category, three
   title candidates and two thumbnail concepts, and keep metadata Unicode intact
   without claims beyond sources.
2. Plan a strong thumbnail composition in the storyboard and name the selected
   source scene using `thumbnail_scene_id`. After metadata is saved and images
   exist, call `create_thumbnail` with `thumbnail_layout="rubber_hose"` for
   the cream ink card and one provocative idea in 2-5 CAPS words (claim,
   verdict, conflict or pointed question; never `A - B - C` labels and only
   supported characters). `overlay` and `framed` remain
   valid for specific cases. It creates a 1280×720 thumbnail from a selected
   project scene and authored text. Poll the job and read back the stored
   thumbnail path. Saving metadata again can clear the generated thumbnail path,
   so if metadata changes, re-create/verify the thumbnail before QA and
   publishing.
3. If a licensed music track is not explicitly selected and validated, render
   without music and record that reason. Never infer a commercial license from
   a filename or a track's presence on disk. No music is preferable to
   unauthorized music.
4. Save the final metadata before rendering: the renderer draws the YouTube
   title as the opening NEWSPHERE headline card over the read title. If the
   title changes after rendering, `review_video` reports the stale headline and
   the video must be rendered again. An editorial callout anchored in the first
   ~2.5 s of narration leaves no room for the headline and fails the render;
   anchor it later.
5. Call `render_preview`, poll the job and inspect the preview/contact sheet.
   Then call `render_video` and poll it to completion. Use the normal Studio
   renderer; do not produce a shortcut video outside project services.
6. Confirm final artifact exists, is readable and has expected 16:9 dimensions,
   H.264 video, AAC audio, expected duration, non-silent narration and no
   clipping. Use `ffprobe`/the review report, not only requested render options.

## 8. QA and editorial release gate

1. Call `review_video(project_id)` after the final render and metadata/thumbnail
   are settled. Fix critical deterministic failures and rerun only the affected
   stage, followed by review.
2. Inspect actual representative frames/contact sheet for scene relevance,
   continuity, subject crop, legibility, black intervals and visual defects.
   Cross-check important narration claims against their cited sources. The
   automated gate cannot prove factual truth, semantic image match, natural
   pronunciation or that a human finds the edit compelling. Report those as
   reviewed or still requiring human review; never label them automatically
   verified.
3. Do not publish with missing sources, unsupported factual claims, unresolved
   alignment, assets, incorrect aspect/duration/codec, incomplete metadata,
   invalid thumbnail, failed decode, silence/clipping or another critical QA
   blocker. Owner policy does not override QA.

## 9. Publish once and verify from YouTube

1. Publish only when the user's request explicitly asks for publication and
   current local policy permits the brief's exact visibility. A project asking
   for public publication is insufficient if local owner consent/policy does
   not permit it.
2. Call `publish_youtube(project_id, privacy_status=...)` once. Do not call
   Google's insert API directly. The official Studio path validates channel,
   hash-bound idempotency, metadata, thumbnail and QA, then records
   its audit.
3. Verify the returned ID with read-only YouTube verification: channel ID,
   title, privacy, language, processing state and thumbnail evidence. Distinguish
   successful upload from completed processing; do not say playback is ready
   until YouTube reports processing complete. Read `get_project` again to
   confirm persisted ID, URL/state, privacy and verification.
   Compare metadata with the uploader's actual transformations: it normalizes
   tags and can append its configured footer/tag line to the description. Check
   preserved source links and Unicode; a deliberate suffix is not a missing
   description. `videos.list` does not provide a `hasCustomThumbnail` boolean:
   combine the successful thumbnail-set result with returned thumbnail details.
   `publish_youtube` returns `thumbnail_status` (`set`, `failed` or
   `not_requested`). The uploader already retries a freshly inserted video for
   about five minutes. If it still reports `failed`, the video is published:
   call `retry_youtube_thumbnail(job_id)`, which only sets the thumbnail on the
   verified upload and never inserts another video.
   `publish_youtube` also returns `captions_status` for the Spanish caption
   track built from the verified word boundaries (cues of up to 12 words):
   `set`, `not_authorized` or `failed`. Captions never block or undo a verified
   publication. `not_authorized` means the owner has not granted the captions
   scope yet; report the command in `captions_warning`
   (`.\.venv\Scripts\python.exe -m scripts.youtube_captions --authorize`) and
   never open a consent browser from an unattended run. After authorization or
   a `failed` status, call `upload_youtube_captions(job_id)`; it is idempotent
   per caption file and never uploads video. It also backfills captions on
   earlier published projects.
   Report synthetic-media API status only if returned; distinguish the submitted
   YouTube declaration from any value read back through the API.
4. Confirm retry idempotency with a safe project read or the supported Studio
   call that returns the existing publication. Never make a second insert for a
   project that has an uncertain `uploading`, `upload_unknown` or
   `upload_verification_failed` state.
5. If a response fails, inspect the exact error stage, persisted status and
   audit. A proven metadata/thumbnail preflight failure before the YouTube
   insert is different from an unknown network outcome. Only the repository's
   owner-local `recover_upload_preflight_failure` method can recover a
   hash-matched, audit-proven preflight attempt; it is intentionally not an MCP
   tool. If insert may have started, reconcile by read-only lookup only when a
   video ID is unambiguous. Never retry on guesswork.

## 10. MCP/job recovery procedure

When a tool returns an error after starting a task:

1. Call `get_job` using the returned job ID. If there is no ID, inspect
   `list_projects`/`get_project` and the official job store for the active
   project; do not start work until you know whether a worker is active.
2. Compare persisted job state with worker PID/liveness and expected output
   artifacts. `running` plus a dead worker is an orphan, not success. Confirm no
   other process owns the same stage before recovery.
3. Read stage-specific reports and files. Preserve valid image hashes, voice
   chunks, alignment, subtitles, preview and rendered video. Resume the smallest
   missing stage using the Studio's supported operation.
4. If Windows console output raises Colorama/encoding `OSError`/`Errno 22` after
   the tool's work, treat it as an ambiguous transport/response error: inspect
   job and project artifacts first. Never assume the operation failed, and
   never issue another non-idempotent publication call unless the official
   recovery rules prove no insert request occurred.
5. Record any recovery step and its evidence in the project/report. Do not hide
   a local recovery path or imply that a failed MCP response proves successful
   ChatGPT connectivity for another invocation.

## Observed replay reference — 4 November 2026

The following is the measured reference run in this repository, not a promise
that future providers or news results will match it:

- Project: `1fe6fa9cf951479fae5702cdb9fc02fa`.
- Story: the 2026 US midterm result and what a divided Congress changes
  institutionally. Sources saved on 4 November 2026: Associated Press, Reuters
  (via Investing.com), and RTVE. The script explained congressional powers and
  limits rather than claiming a single cause for voter behavior.
- Eight storyboard scenes had eight hash-recorded Azure MAI `MAI-Image-2e`
  synthetic illustrations. Previously completed, valid image files were
  recovered from the earlier image job; they were not regenerated.
- Narration used Kokoro ONNX CPU, `em_alex`, 559 words. The voice report records
  acoustically verified Whisper/CTranslate2 alignment and a 221.816-second
  narration. Word boundaries were used for subtitles.
- Final MP4: `output/studio/1fe6fa9cf951479fae5702cdb9fc02fa/video.mp4`,
  1920×1080, H.264/AAC, 221.816 seconds. A 1280×720 custom thumbnail is recorded.
  No music track was selected, so the episode used narration without music.
- The persisted YouTube API verification records channel
  `UCXX3S1RI4iahIcbsOl_m3gw`, public visibility, language `es`, HD definition,
  custom thumbnail present and processing `succeeded`. Video ID:
  `g5iz2gzKcAQ` (`https://www.youtube.com/watch?v=g5iz2gzKcAQ`).
- During the run, a script save with unstable/mismatched scene IDs could clear
  storyboard and asset links. Recovery used the original stable scene IDs and
  preserved valid Azure assets. Future runs should save narration as
  scene-linked segments from the outset.
- An initial subtitle alignment failed on an overly short sentence fragment.
  The narration was rewritten into complete spoken sentences, then synthesized
  and acoustically aligned. A first draft also missed the long-form minimum;
  the supported script was expanded with sourced explanation and then duration
  was rechecked. These were repaired before publication; they are not reasons
  to pad future scripts.
- The first upload attempt surfaced a Windows `Errno 22` during metadata
  preflight. The exact stage was checked; it was before the insert request. The
  hash-bound owner-local recovery path was used before the single confirmed
  upload. Future operators must follow the current recovery checks above and
  must not infer preflight safety from `Errno 22` alone.

Use this run as an example of sequence, evidence and recovery—not as a reusable
topic, script, image set, approval, publishing authorization or default story.
