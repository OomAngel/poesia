# Architecture

## Core principle

> LLM: semantic imagination, metaphor, ambiguity, emotional movement.
> Algorithms: metre, rhyme, phonetic pattern, measurable repetition.
> Human: taste, necessity, surprise, and whether the poem deserved to exist.

The `phonology/` package is the shared spine every other module depends on.
It must never call an LLM — it is the deterministic "ground truth" layer.

## Layering rules

1. **`phonology/`** has zero dependency on any other `poesia` package. It
   scans raw text and returns `ScanResult` / `RhymeKey` / `Stress` — pure
   data, computed deterministically.
2. **`evaluation/`** depends on `phonology/` plus the *embedding interface*
   from `memoria/` (`memoria.embedding_validation`, type-only
   `EmbeddingClient`). The metre/rhyme core is deterministic; semantic
   scoring (`theme_score`, `novelty_score`) is an **optional** enhancement
   that only activates when an `EmbeddingClient` is provided — without one it
   falls back to metre-only scoring (see `scorer.py`).
3. **`generation/`** depends on `phonology/`, `evaluation/`, `forms/`, and
   `memoria/` (retrieval: `brief_builder.py` pulls fragments, seeds,
   influences and graph paths from `memoria`). It is the *only* package
   allowed to talk to an LLM, via the `LLMClient` Protocol — no concrete SDK
   import leaks outside `generation/`.
4. **`forms/`** is pure data (`FormSpec` dataclasses) — no behavior, no
   dependencies on the above. Consumed by `generation/` and `evaluation/`.
5. **`eufonia/`** depends on `phonology/` only (it re-analyzes scan results,
   never re-derives phonemes itself).
6. **`galeria/`** depends on nothing from the phonology/generation spine
   directly — it takes already-generated poem text as input. It does read
   `memoria.records` (`InfluenceRecord`) for influence-based style anchoring.
   Its own `ImageBackend` Protocol (in `galeria/backends.py`) mirrors the
   `LLMClient` seam discipline: no `openai`/`replicate`/`diffusers` import
   outside `galeria/`.
7. **`armonia/`** depends on `phonology/` (for `Stress`/stress patterns via
   `prosody_to_rhythm.py`). Its own backend Protocols (`ScoreBackend`,
   `AudioSynthBackend`, `RecitationBackend`) are implemented by two classes:
   `MidiScoreBackend` (writes MIDI bytes in pure Python, no `music21`) and
   `EspeakRecitationBackend` (runs the `espeak-ng` binary). No `AudioSynthBackend`
   exists yet. A future `music21`/`pyfluidsynth`/MusicGen (`transformers`)/`piper`
   backend belongs in `armonia/backends.py`.
8. **`memoria/`** is self-contained: embeddings, GraphRAG and record types
   live here and are imported by `evaluation/`, `generation/` and `galeria/`
   through narrow, typed seams. `networkx` and `sentence-transformers` stay
   lazy-imported inside `graphrag.py` / `embeddings.py`.
9. **`training/`** is an ML-only module (not importable in a bare
   `pip install -e .` environment by design — its torch/transformers imports
   are try-guarded). It depends on `phonology/` for validating generated
   lines during training. Two scripts import it: `scripts/train_poetry_lora.py`
   (lazily) and `scripts/register_adapters.py` (`PoetryModelWrapper`, at module level).
10. **`config/`** depends on `forms/` (validating `FormSpec` choices) and is
    consumed by `cli.py`.

**Conformance.** The layering above — the dependency matrix plus the lazy
heavy-import rule — is enforced by `tests/test_architecture_layers.py` (an
AST guardrail, the same pattern used in another of the author's repositories), so a PR that breaks the
seams fails CI instead of drifting silently.

## The seam discipline (why every backend is a Protocol)

Every place this project touches an external service or heavy dependency —
LLM inference, image generation, music synthesis — is crossed through a
typed `Protocol` with a `Stub*` implementation for offline testing. This is
deliberate, not incidental:

- It means `pip install -e "."` (no extras) gives you a fully importable,
  fully testable package — nothing crashes on missing dependencies until you
  actually call a method that needs one, and then it raises an actionable
  `RuntimeError` naming the exact extra to install.
- It means swapping `openai` for `replicate`, or a hosted LLM for
  `llama-cpp-python`, is a one-file change (the concrete backend), never a
  refactor of the calling code.
- It mirrors the seam discipline already proven useful in adjacent personal
  projects (typed ports for hardware/SDK boundaries).

## Generation loop (the actual algorithm)

```
1. Generate 16-64 candidate lines           (generation/candidate_generator.py)
2. Scan syllables, stress, rhyme            (phonology/{spanish,english}.py)
3. Reject formally impossible candidates    (evaluation/scorer.py)
4. Score semantic continuity and novelty    (evaluation/metrics.py — Phase 1)
5. Detect clichés and repeated patterns     (evaluation/metrics.py)
6. Keep the best few candidates             (evaluation/scorer.py, sorted)
7. Ask the LLM to repair one defect at a time (generation/llm_client.py .repair)
8. Rescan after every revision              (loop back to step 2)
9. Human chooses among surviving lines      (CLI output, human in the loop)
```

Implemented in `generation/constrained_loop.py::ConstrainedLoop.run`, one
line at a time, for `FormSpec.total_lines` iterations.

## Why this is not over-engineered for "just a personal poetry tool"

The four-module (-IA family) split isn't speculative scope creep — each
module maps to something the user explicitly asked for during scoping
(sound analysis, illustration, collections, music), and each stays
importable/testable independently because of the Protocol seam discipline
above. Nothing here requires standing up infrastructure (a database, a GPU,
an API key) to import the package and run its tests.

---

## The VerifIA pattern and how it compares

Merged from `docs/ARQUITECTURA.md` on 2026-10-05 (that file's layer map and three
invariants duplicated the sections above and were dropped). The star ratings are
the author's own assessment, not measurements.

> **VerifIA** (verificación + IA): an architecture where a deterministic verification layer
> constrains and validates a generative LLM, not the other way around.

### The VerifIA Pattern

```
User Input ──► Enrichment ──► LLM Generation ──► Deterministic Verification ──► Human Selection
                    │                │                   │
                    ▼                ▼                   ▼
              BriefBuilder    CandidateGenerator    Phonology + Scorer
              (context)       (creative)            (ground truth)
```

**Core principle:** The LLM is never trusted for structure. It generates candidates;
deterministic phonology validates them. This inverts the typical "LLM does everything"
pattern.

### Benchmark: VerifIA vs Other Architectures

| Dimension | **VerifIA** (PoesIA) | Hexagonal | Pipeline | LangChain-style | Microkernel |
|-----------|---------------------|-----------|----------|-----------------|-------------|
| **Testability** | ★★★★★ Phonology pure; LLM stubbed | ★★★★ Ports testable | ★★★ Linear flow | ★★ Heavy mocking | ★★★★ Core isolated |
| **Swapability** | ★★★★★ Protocol per backend, Registry | ★★★★ Adapters | ★★ Hard-coupled | ★★★ Chain composition | ★★★★★ Plugin API |
| **LLM independence** | ★★★★★ Never trust LLM for structure | ★★★ Doesn't address | ★★★ Doesn't address | ★ LLM is the core | ★★★ Doesn't address |
| **Safety/guardrails** | ★★★★★ Built-in: phonology rejects | ★ Neutral | ★ Neutral | ★★ Guardrails separate | ★ Neutral |
| **Cold start** | ★★★★★ `import poesia` instant | ★★★★ | ★★★★ | ★★★ Heavy imports | ★★★★ |
| **Adding a backend** | ★★★★★ `@register_llm(name)` | ★★★★ New adapter | ★★★ New stage | ★★★ New chain link | ★★★★★ New module |
| **Adding a metric** | ★★★★★ New ScorerProtocol impl | ★★★ New port | ★★ New pipeline stage | ★★★ New callback | ★★★★ New plugin |
| **Docker/MLflow** | ★★★ Optional, not required | ★★★ | ★★★ | ★★ Required | ★★★ |

### VerifIA vs Industry Patterns

### vs LangChain (agent-based)
LangChain chains LLM calls together. The LLM is the core; guardrails are add-ons.
VerifIA inverts this: **deterministic validation is the core, LLM is a plugin**.

```
LangChain: llm -> tool -> llm -> guardrail -> output
VerifIA:   validator <- llm <- validator <- llm <- validator
```

### vs Guardrails AI
Guardrails validates after LLM output. VerifIA validates **inside the generation loop** --
every line is checked before the next is generated. Catches errors earlier.

### vs Outlines (grammar-constrained)
Outlines constrains tokens at generation time. VerifIA validates after generation.
Both are compatible -- PoesIA supports Outlines as one of its backends.

### vs Traditional rule-based NLP
Rules for structure, LLM for creativity. The best of both worlds.

### Quantitative Comparison

| Metric | VerifIA | LLM-only | Rule-based |
|--------|:------------:|:---------:|:----------:|
| Forms supported | **5 + variable** | Unlimited (wrong) | Unlimited (rigid) |
| Rhyme detection | **phonology.rhyme_key()** | None | Perfect |
| Time to add new form | **~10 lines (FormSpec)** | Days prompt engineering | Hours |

Rows removed 2026-10-04 because nothing measured them for this pattern. "Syllable deviation
1.1" and "line count 100%" were the v2 LoRA adapter's results (`docs/ROADMAP.md`,
"Second run"), not results of the verification loop. The LLM-only figures (~3-5, ~60%)
had no source. Emotion (pysentimiento) and imagery (spaCy) scoring run in data-prep
scripts, not in `evaluation/scorer.py`.

### Named Layers (-IA family)

```
                PoesIA (core generation)
  EufonIA | GalerIA | MemorIA | ArmonIA | ImagIA
  (sound) | (image) | (RAG)   | (music) | (imagery: galeria/imagery.py, not a scorer)
  ---------------------------------------------------------
                 VerifIA (phonology + scorer)
  ---------------------------------------------------------
  CronologIA  |  AnalogIA  |  More to come
  (MLOps)     |  (A/B)     |

```

### Where VerifIA Falls Short

| Weakness | Why | Mitigation |
|----------|-----|------------|
| No LLM-as-judge | Don't ask Groq to rate itself | Manual review |
| No streaming | Line-by-line blocks UI | Not needed for CLI |
| Single language | Python only | Fine for personal |
| Training not automated | CI (`.github/workflows/ci.yml`) runs the tests on 3.13; `train.yml` needs a self-hosted GPU runner that does not exist | Manual train loop |

---

## Package survey

### Phonology / prosody

| Package | Language | Role | Assessment |
|---|---|---|---|
| `rantanplan` | ES | metric scansion, ~45 stanza types | Not installable on Python 3.13 (pins spacy 2.2.4); `phonology/spanish.py` only tries a lazy import |
| `silabeador` | ES | syllabification + stress | Installed by the `spanish` extra |
| `fonemas` | ES | phonological transcription | Used for rhyme validation; pinned in `environment.yml` |
| `pronouncing` + `cmudict` | EN | rhyme, phonemes, stress | Simplest English combo |
| `prosodic` | EN (+ FI) | full metrical parsing, feet | Foot-level scansion |
| `phonemizer` | multi | phoneme via eSpeak NG | Best multilingual layer |
| `epitran` | multi | IPA transcription | Consistent IPA across languages |
| `gruut` | multi | G2P without eSpeak binary | Lighter fallback |
| `g2p_en` | EN | neural G2P backoff | CMUdict OOV words |
| `pyphen` | multi | hyphenation | Cheap syllable count check |
| `CLTK` | Latin/Greek | classical metrical scansion | The `classical` extra resolves to cltk 2.x on 3.13, which has no scansion; porting the cltk 1.x scanners is open |

### Linguistic / semantic

| Package | Role |
|---|---|
| `spaCy` | lemmatization, POS, dependency parsing (ES+EN) |
| `sentence-transformers` | semantic similarity, reranking |
| `wn` / NLTK WordNet | semantic relations |
| `wordfreq` | lexical-frequency prior |
| `python-datamuse` | interactive rhyme/near-rhyme discovery |
| `markovify` | Dropped from `lexical-extra`: no integration point in the evaluator/rhyme pipeline |

### LLM generation / constrained decoding

| Package | Role |
|---|---|
| `transformers` | local inference, custom LogitsProcessor |
| `llama-cpp-python` | C++ inference, GBNF grammars |
| `guidance` / `outlines` | constrained generation (regex/schema) |

The backends the CLI can select (`--llm`) are registered in `generation/registry.py`:
`stub`, `groq`, `gemini`, `openai`, `auto`, `route`, `ollama`, `lora`, `llama_cpp`,
`outlines`, `mlflow`, `cloudflare`.

### Illustration (GalerIA)

Image backends and providers (hosted, Pollinations, Cloudflare, procedural, local) are
documented in `docs/IMAGE_GENERATION_PROVIDERS.md`; the `illustration` and
`illustration-local` extras in `pyproject.toml` list the packages.

### Music (ArmonIA)

| Package | Tier | Role |
|---|---|---|
| `music21` | symbolic | stress pattern to rhythm, MusicXML/MIDI |
| `pretty_midi` / `mido` | symbolic | raw MIDI manipulation |
| `pyfluidsynth` + .sf2 | audio | render MIDI to audio |
| MusicGen via `transformers` | AI generation | local text to music (`audiocraft` pins torch 2.1; not installable) |
| `piper-tts` | TTS | fast local TTS; the `recitation` extra (works on 3.13) |
| Coqui `coqui-tts` | TTS | local TTS (heavier); blocked until it supports transformers 5 (upstream #558) |
| eSpeak NG (system binary) | TTS | the recitation backend implemented in code (`EspeakRecitationBackend`) |

Implemented in code today: `MidiScoreBackend` (pure-Python MIDI) and
`EspeakRecitationBackend`. The Python packages above are extras; no backend uses them yet.

### Graph RAG storage

| Option | Tradeoff |
|---|---|
| `networkx` (in-memory) | Zero infra, fast, does not scale past personal corpus |
| `neo4j` | Real graph DB, adds infra dependency. Rejected: NetworkX + JSON chosen (`docs/ROADMAP.md` Phase 3A and non-goals) |
