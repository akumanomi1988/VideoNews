# YouTube packaging, SEO and discovery (NewSphere)

Packaging exists to make the right Spanish viewer stop scrolling and click a
truthful video. NewSphere packaging is deliberately provocative: it names the
searchable subject and then adds the conflict, the contradiction or NewSphere's
verdict. Title, thumbnail, first description lines and the spoken opening must
make the same sharp promise, and the video must keep it. Controversy comes from
real facts and a declared opinion, never from invented claims, fake urgency or
accusations the sources do not support.

Read this before every `save_youtube_metadata` call.

## Hard limits of the current Studio uploader

- **Title:** stored 5-100 characters; `publish_youtube` truncates to 90. Write at
  most 90, and keep the load-bearing words inside the first ~55-60 so the mobile
  and search-result cut never hides the subject.
- **Description:** the uploader appends the channel description and a `#tag`
  line, then truncates the whole result at 5000 characters. Author at most about
  3800 characters so your sources and credits are never clipped.
- **Tags:** up to 30 are accepted, but the uploader lowercases them, strips
  punctuation, drops tags under 3 characters, de-duplicates, and keeps at most
  15 tags within 500 total characters. Author the final 10-15 directly; do not
  rely on truncation.
- **Hashtags:** save 2-3 in the `hashtags` field (`#Ceuta`, `#España`,
  `#NewSphere`). Studio normalizes each to a single token (`precio de la
  vivienda` becomes `#PrecioDeLaVivienda`) and the uploader appends the ones not
  already in the description as its last line. Tags are never turned into
  hashtags. YouTube shows the first three hashtags above the title.
- Accented characters, `ñ`, `¿` and `¡` survive normalization, so keep correct
  Spanish orthography. Punctuation such as `#` or `:` is stripped from tags.
- Category 25 (News & Politics) and language `es` are the defaults.

## Title

The title is also the spoken headline: the narrator reads it as the first
sentence (after "Bienvenidos a NewSphere." only in a single-story episode) and
the renderer shows it as the opening headline card. Write it as something that sounds good aloud.

Formula: **[searchable entity] + [hard fact or figure] + [conflict, contradiction
or verdict]**. Lead with the actor, place or institution people search (Sánchez,
PSOE, PP, Vox, Hacienda, BOE, AEMET, Renfe, Ceuta, Madrid, Andalucía...), keep
the load-bearing words inside the first ~55-60 characters, and finish with the
part that makes someone want to argue.

Good shapes:

- `Ceuta: 93.000 entradas y nadie asume responsabilidades en Interior`
- `Vivienda: el Gobierno prometió 184.000 pisos y no llega ni a la mitad`
- `¿Por qué pagas más luz si el precio baja? Alguien se queda la diferencia`
- `Hacienda te sube el IRPF sin tocar la ley: así funciona la trampa`
- `AEMET avisa y la Junta no activa el plan: lo que falló en la DANA`

Rules:

- Every factual element must be sourced. The judgment ("nadie asume", "la
  trampa", "no llega ni a la mitad") must follow from those facts and be
  developed and defended in the video.
- Questions, irony and opinion verbs are allowed; vague curiosity without a
  subject is not (`No te vas a creer lo que ha pasado`).
- Legal precision: `investigada`, `imputado`, `condenado` only when that is the
  sourced status. Never put a crime in a title as an opinion.
- Do not write in ALL CAPS, add emojis, or litter the title with a date bracket.
  `Última hora`, `urgente` or `exclusiva` only when literally true.
- One colon at most; no stacked clauses; no keyword lists.
- At most 90 characters (ideally 55-80).

Save three candidates of different kinds and state which is selected: direct
headline with conflict, consequence for the viewer, and contradiction/verdict.
Set the selected one as `working_title` in the brief before writing the script,
so the opening can read it. If the title changes after the voice is generated,
the opening no longer matches: update the script and re-voice, or keep the
title. `save_youtube_metadata` returns `packaging_diagnostics` with
`opening_reads_title`; `review_video` blocks NewSphere long-form release when it
is false or when the rendered headline card shows an outdated title.

**Daily brief titles.** Lead with the strongest, most disputed story and its
conflict, then name the other stories in a short tail only if it still fits in
90 characters: `Feijóo se come la rebaja del IRPF, Interior sabía lo de Ceuta y la luz
sube` (too long: cut the tail) becomes `Feijóo se come la rebaja del IRPF y Ceuta señala a
Interior`. The thumbnail sells the lead story only. The description lists every
story with its own short paragraph and sources, in order, so each is findable.

## Shorts

Each Short is its own project (`format: short`, 9:16, 1080x1920, 40-58 s) about
one story, usually one of the daily brief's stories.

- **Title = the hook the narrator says first**, at most 70 characters, a sourced
  claim with conflict: `Interior sabía lo de Ceuta y no movió un dedo`,
  `Feijóo prometió bajar el IRPF y ahora dice que no hay caja`. No emojis, no
  ALL CAPS, no `Última hora` unless literally true. `review_video` blocks a Short
  whose title words are not spoken in its first 20 words.
- **Description:** two lines that restate the claim and the stance, the sources
  with dates, the link to the published daily brief when it exists ("El análisis
  completo: <URL>"), and 2-3 `hashtags` including `#Shorts` and `#NewSphere`.
- **Tags:** 5-10 natural Spanish tags including NewSphere.
- **No custom thumbnail:** YouTube shows a frame of the Short; make the first
  scene a strong, readable image. Do not call `create_thumbnail` for a Short.
- **Burned-in captions** come from the normal subtitles stage; keep them.
- The same integrity rules apply: every fact sourced, opinion marked, exact
  legal status.

## Description

The first 1-2 lines are what a viewer sees before "más información". They must
stand alone, carry the main entity and topic phrase, and preview the answer.

Suggested structure (blank line between blocks):

1. **Opening 1-2 lines:** repeat the title's searchable words, the concrete stake
   and a hint of NewSphere's verdict. Roughly 100-150 characters, no greeting or
   subscription request. `packaging_diagnostics.description_opening_shares_title`
   flags an opening that drops the title's subject.
2. **Why now / what it changes:** a short paragraph with the current event, the
   date of the event, and the consequence closest to the viewer.
3. **What the video covers:** 3-5 short bullets, each a searchable phrase, so the
   scope is obvious and the page reads well on mobile.
4. **Opinion note:** one line saying the video contains NewSphere's opinion,
   clearly separated from the sourced facts (e.g. "Los hechos, con fuentes abajo;
   la opinión, nuestra").
5. **Sources:** publisher, event/publication date and canonical URL for each
   source, as required by the editorial standard.
6. **Credits:** original script, voice and visual production credits, and
   music status. Omit a blanket AI notice for clearly non-realistic art.
7. **Hashtags:** 2-3 in the `hashtags` field; Studio appends the ones missing
   from the text. You may also write them into the text yourself.

Write naturally around the real search terms; never stuff keywords or repeat a
phrase to hit a length. Do not put the tags block, credits or hashtags before the
opening summary.

Use `contains_synthetic_media: false` for clearly non-realistic illustrations and generic narration that does not impersonate a real person, when there is no other content requiring disclosure. Use `true` when [YouTube requires disclosure](https://support.google.com/youtube/answer/14328491), for example realistic synthetic scenes, altered footage of real events, cloned voices of other people or AI-generated music.

## Tags

Build 10-15 tags that mix, without duplicates:

- 1-2 broad Spanish terms (`españa`, `actualidad`, `política`, `economía`,
  `meteorología`).
- 2-4 named entities from the story (people, institutions, places, laws, brands).
- 2-4 specific topic phrases a viewer would search (`reforma constitucional`,
  `precio de la vivienda`, `alerta por lluvias`, `pensiones`).
- 1-2 region or beat terms (`andalucía`, `madrid`, `congreso`).
- The brand tag `NewSphere`.

Keep each tag 3-60 characters, natural Spanish, no hashtags, no misspellings, no
unrelated trending terms and no other channels' names. Total must stay under 500
characters. Prefer the words already used in the title and opening lines over
synonym padding.

## Thumbnail illustration and text

- Make the visual hook bold. Stage one instantly recognizable action with a
  close crop, a big silhouette, exaggerated Rubber Hose gestures or expressions,
  and strong contrast. Make the relevant prop large enough to read at phone
  size. Exaggerate the drawing, while keeping the events and claims factual.
- Plan two thumbnail concepts before generating visuals. For the selected
  concept, use a relevant storyboard scene and frame it so the key gesture and
  prop stay above the lettering. Set `thumbnail_scene_id` to that scene instead
  of relying on the default first image. Avoid generic desks and small collages.
- Write `thumbnail_text` as ONE complete, provocative idea: 2-5 words, at most
  30 characters, in CAPS, that says something about the story: a claim, a
  verdict, a conflict or a pointed question (e.g. `93.000 Y NADIE DIMITE`,
  `¿Y QUIÉN PAGA ESTO?`, `TE SUBEN EL IRPF`, `PROMETIERON 184.000`,
  `NO ES LEY`). It complements the title instead of repeating it.
- Never write a list of labels: `CEUTA - 93.000 - INVESTIGACIÓN` says nothing.
  Studio flags separators (` - `, `|`, `/`, `·`, `•`) as
  `thumbnail_label_list` and `review_video` blocks release.
- Use only plain letters, digits, accents, `¿?¡!.,:%€` and quotes. Other glyphs
  (`·`, `✓`, arrows, emojis) can render as empty boxes; Studio reports them in
  `thumbnail_unsupported_characters` and blocks release.
- Avoid calm descriptive labels (`Aprobado, pero no vigente`) and generic lines
  that fit any story (`¿Qué notarás tú?`, `TE AFECTA`).
- Provocation must stay honest (see integrity rules): the video has to deliver
  the promise within the first minute. No invented scandal, no false urgency, no
  "última hora" on non-breaking news, no blame the sources do not support.
  The punch comes from a real stake, a real contradiction or a declared opinion,
  never from fabrication.
- Vitality check before saving: read the text at phone size in one second. If it
  does not provoke a reaction (surprise, worry, doubt) rewrite it shorter and
  harsher. Pair it with an exaggerated expression or oversized prop.
- Example for a housing-policy story: a caricatured minister cuts a ribbon on
  an oversized, half-built block while a queue of anonymous tenants waits
  outside, with `PROMETIERON 184.000` on the card. The title names the plan and
  the sourced shortfall; the video argues the verdict and gives the
  Government's best defence one line.
- Use `thumbnail_layout="rubber_hose"` for the branded look: 1930s cream ink card,
  thick black lettering with a warm offset shadow, source scene in the same
  Rubber Hose style. `overlay` remains valid for a classic lower-third card and
  `framed` for scenes that must not be cropped.
- Never use a full sentence in `thumbnail_text`. In Spanish, plain numerals and
  `¡`/`¿` punctuation read better at small size.
- For tragic stories, choose a respectful tension (weather, distance, empty
  objects), no grinning caricatures and no disaster spectacle.
- A public figure named in the story may carry the thumbnail as a recognisable
  Rubber Hose caricature (exaggerated identifying features, honest expression).
  Keep private people anonymous and never fake a reaction the sources do not
  support.
- Never fabricate a document, headline, figure or official seal; never imply an AI
  illustration is photographic evidence.
- Check the 1280×720 export at phone size. The focal gesture and text must both be
  readable without zooming. Adjust the art selection or shorten the copy if
  either gets lost.

## Integrity rules (non-negotiable)

- Every packaging claim must be supported by the saved sources; label hypotheses
  and examples as such.
- Opinion in packaging is NewSphere's verdict on sourced facts, and the video
  must argue it. It targets decisions, institutions and public conduct, never
  groups of people, victims or private individuals.
- Never invent audience size, search volume, virality, view counts or expected
  performance. SEO choices are editorial judgment, not measured data.
- Do not manufacture urgency, countdowns or "última hora" for a non-breaking
  story.
- Keep the uploader's footer in mind: it appends the channel text and the
  selected hashtags that are not already in the description.

## Pre-save checklist

- Title at most 90 characters (ideally 55-80): searchable subject + fact +
  conflict or verdict; saved as `working_title` before the script and read aloud
  right after the welcome (`opening_reads_title` true).
- Thumbnail text is one provocative idea, not a label list, with supported
  characters only.
- Opening description lines are understandable alone and contain the main entity
  and topic phrase.
- 3-5 scope bullets, opinion note, sources with dates and URLs, credits and 2-3
  hashtags present; authored description around or below 3800 characters.
- 10-15 tags covering broad, entity, topic, region and brand; under 500 total.
- Three title candidates and two thumbnail concepts saved; selection stated.
- Read back the saved metadata and its `packaging_diagnostics` before generating
  the thumbnail and running QA; fix every flagged item that applies.
