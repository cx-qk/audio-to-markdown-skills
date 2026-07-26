---
name: transcribe-media
description: Convert audio or video into Markdown with local FFmpeg and OpenAI Whisper, then minimally correct the transcript until it is readable without polishing or rewriting the speaker's expression. Use for MP3, WAV, M4A, MP4, MOV, MKV, WebM, long recordings, Chinese, English, mixed-language speech, ASR typo repair, broken sentence repair, and full-transcript readability correction.
---

# Transcribe Media

Produce a readable transcript, not a polished article. Preserve what the speaker said and change only the smallest span required to repair transcription errors or broken logic.

## Non-negotiable correction target

Use this priority order:

1. Preserve the speaker's meaning.
2. Preserve the speaker's wording, order, oral tone, uncertainty, and level of detail.
3. Make every sentence readable with the smallest possible edit.
4. Prefer an awkward but readable sentence over a smoother rewritten sentence.

“Readable” means a reader can follow the sentence once without guessing where clauses begin or what obvious ASR errors mean. It does not mean elegant, concise, professional, or reorganized.

## Forbidden edits

- Do not summarize, condense, embellish, formalize, or rewrite a paragraph in new language.
- Do not replace the speaker's words with synonyms merely because they sound better.
- Do not reorder arguments, examples, sentences, or timestamp blocks.
- Do not remove repetition that the speaker intentionally used for emphasis.
- Do not add facts, names, causal relations, conclusions, or missing speech from context alone.
- Do not “correct” the speaker's opinion or factual claim.
- Do not insert editorial markers such as `[听不清]`, `[inaudible]`, `[无法确认]`, correction notes, confidence labels, or reviewer comments into the final transcript.
- If a span cannot be repaired with confidence, leave the original wording unchanged. An unchanged rough sentence is preferable to a guess or a visible marker.
- Do not treat global search-and-replace, a terminology dictionary, or a cleanup script as the AI proofreading pass.
- Do not deliver text that still contains newly created duplicates such as `你的 GPT 或者你的 GPT`.

## Workflow

### 1. Inspect and transcribe locally

- Resolve the requested media files and probe duration and streams with `ffprobe`.
- Check `ffmpeg`, `ffprobe`, Python, `openai-whisper`, PyTorch, CUDA, and cached models.
- Keep all generated files outside the source directory.
- Default to `<workspace>/transcripts` for deliverables and `<workspace>/.transcription-work` for chunks and checkpoints.
- Prefer a cached `large-v3-turbo` model after a short CUDA sample succeeds. Fall back to `medium`, then `small`, only when required.
- Use `--language auto` unless the user specifies a language. Support Chinese, English, and mixed Chinese-English speech.
- Add a domain prompt only from user-provided or clearly established context.

Run the bundled script:

```powershell
& <python-with-whisper> scripts/transcribe_media.py <media-path> `
  --output <workspace>\transcripts `
  --work <workspace>\.transcription-work `
  --model large-v3-turbo `
  --language auto
```

- Pass multiple files in one invocation so the model loads once.
- Keep 30-minute chunks and JSON checkpoints for long media.
- Resume with the same arguments after interruption.
- Treat `<name>.raw.md` as immutable evidence, never as the final result.

### 2. Prepare the correction pass

- Read every timestamped block; sampling is not sufficient.
- For a long transcript, process ordered batches of 20–40 blocks. Include the previous and next block as read-only context so sentences crossing a boundary remain understandable.
- Maintain a glossary of confirmed names, products, organizations, acronyms, and repeated ASR corrections.
- Treat glossary replacements as candidates. After applying one, reread the complete sentence and remove any duplicate or contradiction created by the replacement.
- Save corrected batches under the work directory, then assemble them in original timestamp order.

### 3. Apply the minimal-edit ladder to every sentence

Stop as soon as the sentence becomes readable:

1. **Punctuation only** — add sentence boundaries, commas, question marks, spacing, and capitalization.
2. **Obvious ASR word repair** — replace a clear homophone, wrong proper noun, malformed acronym, or foreign-language hallucination.
3. **Small grammar repair** — insert, delete, or move only the minimum function word, pronoun, measure word, or repeated token needed to restore the sentence's logic.
4. **Duplicate repair** — remove only accidental ASR repetition or repetition created by terminology replacement.
5. **Audio recheck** — if the sentence is still unreadable, extract that timestamp with FFmpeg and re-transcribe the short slice using its surrounding context and confirmed glossary.
6. **Uncertain audio** — if the short-slice result still does not support a reliable local repair, leave the original span unchanged. Do not add a marker and do not rewrite the paragraph to hide uncertainty.

Use the smallest-edit test before accepting any change:

- If punctuation alone works, do not change words.
- If one word works, do not rewrite a clause.
- If one clause works, do not rewrite the paragraph.
- If the intended wording cannot be supported, keep the original wording instead of inventing or marking it.

### 4. Readability review after each batch

Read the corrected batch without looking at the raw version first, then compare it with the raw version.

Fail the batch if any of these remain:

- A sentence cannot be understood on one linear reading.
- A long spoken run has no usable sentence boundaries.
- A term replacement creates duplicated words or contradictory grammar.
- Obvious ASR debris, malformed acronyms, or unrelated foreign scripts remain.
- A pronoun, conjunction, or object is missing and a minimal local fix is supported.
- Meaning, sequence, tone, or detail changed beyond what readability required.
- A paragraph was replaced by a summary or newly authored explanation.

### 5. Whole-document gate

- Confirm every raw timestamp block was reviewed and the final timestamps remain ordered.
- Check term consistency, but never use consistency as permission to overwrite context-specific wording.
- Search for repeated adjacent words, duplicated clauses, very long unpunctuated runs, foreign-script hallucinations, and replacement characters. Repair only what the evidence supports; leave unresolved original wording unchanged and never add placeholders.
- Compare representative raw/final pairs from the beginning, middle, end, and every low-confidence region.
- Reopen any failed block and repeat the minimal-edit ladder.
- Write `<name>.md` only after all batches pass. Keep `<name>.raw.md` for traceability.
- Deliver the corrected `.md` as the primary result unless the user asks for raw output or checkpoints.

## Correction examples

### Allowed: minimum change to become readable

Raw:

> 然后呢我们再通过这个关键词去采集最新的这个爆款笔记把这件笔记同时再去投给GPT

Corrected:

> 然后呢，我们再通过这个关键词去采集最新的爆款笔记，把这些笔记同时再投给 GPT。

The edit adds punctuation, removes one redundant `这个`, and changes `这件` to `这些` only because the noun is plural.

### Required: repair a replacement-created duplicate

After terminology replacement:

> 你的 GPT 或者你的 GPT 会根据这些词……

Corrected:

> 你的 GPT 会根据这些词……

Do not preserve a duplicate merely because each source token was replaced correctly.

### Forbidden: stylistic rewrite

Do not rewrite the first example as:

> 系统将结合关键词与爆款样本，自动生成高质量内容策略。

That is smoother, but it changes the speaker's wording and level of meaning.

### Uncertain: recheck, then preserve the original if necessary

Raw:

> 它来给你射出这个那个GPT

Do not guess a polished replacement. Re-transcribe the matching audio slice. If the wording still cannot be supported, keep the raw sentence unchanged. Do not insert any editorial marker into the transcript.

## Failure handling

- If FFmpeg cannot decode the media, inspect its streams and report the exact codec or container issue.
- If CUDA fails, test a shorter slice or a smaller cached model before considering CPU.
- If no model is cached, state the model and download size before downloading.
- If a run stops, preserve and resume valid chunks and JSON checkpoints.
- If the correction pass does not fit in one context window, finish it batch by batch; do not claim a full review after checking only samples.

## Bundled script

Use `scripts/transcribe_media.py` for probing, FFmpeg chunking, local Whisper transcription, checkpointing, and raw Markdown assembly. Perform the semantic minimal-edit pass as agent work; deterministic replacement scripts may assist discovery but cannot approve final sentences.
