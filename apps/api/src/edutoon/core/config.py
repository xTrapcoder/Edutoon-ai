"""Application settings.

All configuration is read from the environment (or a local ``.env`` file).
Required variables have no default: if any are missing, :func:`get_settings`
raises a single error that names *every* missing variable at once, rather
than failing on the first one.
"""

from __future__ import annotations

from functools import lru_cache
from typing import Literal

from pydantic import Field, ValidationError, model_validator
from pydantic_settings import BaseSettings, SettingsConfigDict

from edutoon.domain.render_animation import DEFAULT_FADE_IN_MS, DEFAULT_FADE_OUT_MS, MAX_FADE_MS
from edutoon.domain.tts_voice import en_in_label_problem


class Settings(BaseSettings):
    model_config = SettingsConfigDict(
        env_file=".env",
        env_file_encoding="utf-8",
        case_sensitive=True,
        extra="ignore",
    )

    # --- Required (no defaults) ------------------------------------------------
    ENVIRONMENT: str
    DATABASE_URL: str
    DATABASE_DIRECT_URL: str
    REDIS_URL: str
    STORAGE_ENDPOINT_URL: str
    STORAGE_ACCESS_KEY_ID: str
    STORAGE_SECRET_ACCESS_KEY: str
    BUCKET_UPLOADS: str
    BUCKET_ASSETS: str
    BUCKET_SEGMENTS: str
    BUCKET_OUTPUTS: str
    CLERK_JWKS_URL: str
    CLERK_ISSUER: str
    OPENAI_API_KEY: str
    ANTHROPIC_API_KEY: str

    # --- Optional (with defaults) -------------------------------------------------
    LOG_LEVEL: str = "INFO"
    APP_BASE_URL: str = "http://localhost:3000"
    API_BASE_URL: str = "http://localhost:8000"
    MAX_UPLOAD_BYTES: int = 52_428_800

    # Roles and invitations (migration 0019). Nobody becomes a user by signing in: an identity
    # needs a pending invitation, or to be the first administrator below.
    #
    # ADMIN_BOOTSTRAP_EMAILS is a comma-separated allow-list that does exactly two things: the
    # migration promotes the *existing* users with these addresses to administrator (everyone else
    # becomes an employee), and, while the organisation has no active administrator at all, a
    # verified sign-in with one of these addresses is provisioned as the first one. It is never
    # consulted once an administrator exists. Leave it empty after the first administrator is in.
    ADMIN_BOOTSTRAP_EMAILS: str = ""
    # Used only to ask Clerk to email an invitation. Optional: without it an invitation is still
    # recorded and the administrator passes on the sign-up link themselves. Never logged.
    CLERK_SECRET_KEY: str = ""
    CLERK_API_BASE_URL: str = "https://api.clerk.com"
    # Where Clerk sends an invited person to sign up; empty means APP_BASE_URL + "/sign-up".
    CLERK_INVITATION_REDIRECT_URL: str = ""
    INVITATION_TTL_DAYS: int = Field(default=7, ge=1, le=60)

    # How callers are identified (migration 0025; ``domain.anonymous_session``).
    #
    # ``anonymous`` (the owner's decision for the current release, 2026-11-03): nobody signs in.
    # Each
    # visitor is given a private session (``POST /v1/auth/anonymous``) and owns only their own
    # projects; they are never an administrator. Clerk tokens are still accepted, so a person who
    # holds one keeps their role. ``clerk``: the original behaviour - every request needs a verified
    # Clerk token for an invited user, and no anonymous session can be created or used.
    # Switching back is this one setting (and the web app's NEXT_PUBLIC_AUTH_MODE); nothing is
    # rebuilt.
    AUTH_MODE: Literal["clerk", "anonymous"] = "anonymous"
    # No sign-in is for one person's own machine. Anywhere else (``ENVIRONMENT`` other than
    # ``development`` or ``test``) anonymous mode is refused at start-up, so a company deployment
    # cannot be left open by forgetting ``AUTH_MODE=clerk``. This switch is the deliberate
    # exception: a public site with no sign-in, behind the limits below.
    ANON_ALLOW_OUTSIDE_DEVELOPMENT: bool = False
    # A public site with no sign-in can be used by anyone to spend compute, so every limit below is
    # enforced by the API, not the web app. New sessions per client address per hour, and for the
    # whole site per day (0 turns creation off: an emergency switch).
    ANON_SESSIONS_PER_IP_PER_HOUR: int = Field(default=30, ge=1)
    ANON_SESSIONS_PER_DAY: int = Field(default=5000, ge=0)
    # Projects one visitor may hold at the same time.
    ANON_MAX_PROJECTS: int = Field(default=10, ge=1)
    # Visitors not seen for this long are removed, with their projects, by
    # ``scripts/purge_anonymous_users.py``.
    ANON_IDLE_RETENTION_DAYS: int = Field(default=30, ge=1)
    # The local workspace (2026-11-04). Empty (the default) switches it off. Set to the email of an
    # EXISTING signed-in account, a browser on this very machine that holds an anonymous session
    # works as that account's projects instead of as a new empty visitor - so projects made before
    # sign-in was switched off are reachable at the one normal address. It applies only when
    # ENVIRONMENT is ``development``, the caller is the loopback address and the request carries no
    # proxy-forwarding header (behind a proxy every caller would look local), and it never grants
    # more than a visitor may do: no administration, no training screens. See
    # ``domain.anonymous_session.local_workspace_applies``.
    LOCAL_WORKSPACE_OWNER_EMAIL: str = ""

    # The product offers exactly four ways to make a video: PDF -> video, keywords -> video, and
    # PDF + keywords -> video (owner's decision, 2026-10-27), and pasted text -> video again
    # (owner's decision, 2026-11-16, ``source_type: text``). A scanned PDF is still a PDF (its pages
    # are read by local OCR), and instructions are an optional field of the two PDF modes.
    #
    # Keywords -> video (``source_type: topic``) has no document to verify against, so its lesson
    # rests on the language model's general knowledge: its claims are recorded ``general_knowledge``
    # (never ``supported``, never cited), the video says so aloud in its first sentence and the UI
    # labels it (``domain.general_knowledge``). Every other rule still applies to it: the script
    # may only say what its claims say, and the sentence-level support check judges the narration
    # against them. Set false to refuse the mode.
    KEYWORD_ONLY_PROJECTS_ENABLED: bool = True
    # A PowerPoint deck project (``source_type: pptx``, the deterministic deck engine) is dormant:
    # off by default, refused with a 422 that says so; existing deck projects keep working.
    PPTX_PROJECTS_ENABLED: bool = False
    # Free-text instructions on a PDF project (``domain.instructions``): an optional field of the
    # PDF modes. Set false to refuse them.
    INSTRUCTIONS_ENABLED: bool = True
    # The most pages one uploaded PDF may have (owner's decision, 2026-10-30: strictly 50). A PDF
    # over it is refused at upload, before it is stored, and never truncated. Independent of
    # MAX_UPLOAD_BYTES. The cap is part of the rule, so a larger value is refused at start-up.
    MAX_PDF_PAGES: int = Field(default=50, ge=1, le=50)
    # Local text recognition (OCR) for scanned or image-only PDF pages (``providers.ocr``): nothing
    # leaves this machine. A page whose own text layer has next to nothing is read by OCR, but only
    # when the PDF has at most OCR_MAX_PAGES such pages - recognition costs seconds a page, and
    # reading part of a scan silently would be worse than saying it is too long. OCR_RENDER_SCALE
    # is how large a page is drawn for recognition (1.0 = 72 dpi); lower is faster, less accurate.
    OCR_ENABLED: bool = True
    OCR_MAX_PAGES: int = Field(default=30, ge=1, le=200)
    OCR_RENDER_SCALE: float = Field(default=2.0, ge=1.0, le=4.0)
    # The most slides one uploaded PowerPoint deck may have (hidden ones included; they are counted
    # before any text is read). A lesson covers at most MAX_SCRIPT_SECTIONS topics of a few slides.
    MAX_DECK_SLIDES: int = Field(default=100, ge=1)
    EMBEDDING_MODEL: str = "text-embedding-3-small"
    LLM_MODEL: str = "claude-sonnet-5"

    # How a provider call is made safe to repeat and safe to wait for (pre-API readiness). Every
    # one is optional: an ``.env`` written before it boots unchanged.
    #
    # PROVIDER_RETRY_* is the one policy for repeating a call that failed *transiently* (a rate
    # limit, a timeout, a dropped connection, a 5xx) - ``providers.retry``. ``ATTEMPTS`` counts the
    # first try (``1`` disables retrying); the wait doubles from ``BASE`` up to ``MAX`` seconds.
    # A bad request, a rejected key or an exhausted quota is never retried.
    #
    # EMBEDDING_MAX_* are the size of one embeddings request. The defaults are the provider's own
    # hard ceilings for ``text-embedding-3-small`` (2048 inputs, 300 000 tokens); lower them to make
    # each request smaller, never higher. ``domain.embedding_batches`` explains the token estimate.
    #
    # LLM_THINKING is how extended thinking is configured on every Anthropic request: ``disabled``
    # sends ``thinking: {"type": "disabled"}`` (required, because a forced tool call cannot be
    # combined with thinking and the current model thinks adaptively when it is omitted); ``omit``
    # leaves the parameter out, for a model that rejects a disabled value. LLM_TIMEOUT_SECONDS
    # bounds one attempt at a call.
    LLM_THINKING: Literal["disabled", "omit"] = "disabled"
    LLM_TIMEOUT_SECONDS: float = Field(default=300.0, ge=10)
    #
    # Which backend answers the language-model and embedding calls. ``cloud`` (the default, and what
    # every deployment before this setting used) is Anthropic and OpenAI. ``local`` is an Ollama
    # server on this machine or network: free to run, no key, nothing leaves the machine
    # (``providers.ollama``). OPENAI_API_KEY and ANTHROPIC_API_KEY stay required settings but a
    # local backend never sends them anywhere - leave the placeholders. LLM_MODEL,
    # SCRIPT_LLM_MODEL and EMBEDDING_MODEL then name Ollama models (``ollama pull <name>``); use the
    # same model for the first two so Ollama does not swap models in memory between jobs.
    # OLLAMA_NUM_CTX is the context window requested for every call: Ollama's own default is small
    # and silently cuts a long prompt, so a call whose prompt fills it is refused, never trusted.
    # OLLAMA_DISABLE_THINKING sends ``think: false`` for a model that thinks by default (it is
    # rejected by a model that does not think, so it is off by default). EMBEDDING_MAX_INPUT_TOKENS
    # is the largest single embedding input (a byte-length bound, see ``domain.embedding_batches``);
    # lower it to fit a local embedding model with a smaller context.
    AI_BACKEND: Literal["cloud", "local"] = "cloud"
    OLLAMA_BASE_URL: str = "http://localhost:11434"
    OLLAMA_NUM_CTX: int = Field(default=16384, ge=2048, le=131_072)
    OLLAMA_TIMEOUT_SECONDS: float = Field(default=900.0, ge=10)
    OLLAMA_DISABLE_THINKING: bool = False
    EMBEDDING_MAX_INPUT_TOKENS: int = Field(default=8192, ge=4, le=8192)
    # OLLAMA_EMBED_ON_CPU runs the (small) local embedding model on the CPU. Measured 2026-10-29 on
    # a 4 GB GPU: with both models on the GPU, every claim's embedding evicted the language model
    # and the next judge call reloaded it (4.4 GB, ~5-7 s, prompt cache lost) - 203 loads in one
    # day's log. On the CPU the embedding model never competes for GPU memory. Vectors are the same
    # model's; only where it runs changes.
    OLLAMA_EMBED_ON_CPU: bool = True
    #
    # The in-process spend guard (``services.spend_guard``; the application has no billing, so
    # the provider consoles' own spend limits are the real ceiling - set them before any real
    # testing). MAX_PROVIDER_CALLS_PER_JOB is a tripwire against a runaway loop, not a budget: no
    # legitimate job comes near it (the largest, a full-length script, is bounded by
    # ``domain.script_duration.max_provider_calls``, 65 at the defaults), and a job that reaches it
    # stops before making the next call. MAX_PROVIDER_JOBS_PER_PROJECT_PER_HOUR bounds how many
    # paid jobs (indexing, topic and claim extraction, script and storyboard generation) one
    # project may start in an hour, and MAX_MANUAL_CLAIM_VERIFICATIONS_PER_PROJECT_PER_HOUR how
    # many claims typed in by hand (each one an embedding and a model call) - both refuse with a
    # 429 before anything is started.
    MAX_PROVIDER_CALLS_PER_JOB: int = Field(default=2000, ge=1)
    MAX_PROVIDER_JOBS_PER_PROJECT_PER_HOUR: int = Field(default=30, ge=1)
    MAX_MANUAL_CLAIM_VERIFICATIONS_PER_PROJECT_PER_HOUR: int = Field(default=120, ge=1)
    PROVIDER_RETRY_ATTEMPTS: int = Field(default=3, ge=1, le=8)
    PROVIDER_RETRY_BASE_DELAY_SECONDS: float = Field(default=2.0, ge=0)
    PROVIDER_RETRY_MAX_DELAY_SECONDS: float = Field(default=30.0, ge=0)
    EMBEDDING_MAX_INPUTS_PER_REQUEST: int = Field(default=2048, ge=1, le=2048)
    EMBEDDING_MAX_REQUEST_TOKENS: int = Field(default=300_000, ge=8192, le=300_000)

    # Script Generation Engine (SG-2). ``SCRIPT_LLM_MODEL`` is the model that
    # writes scripts: the worker builds a second LLM client bound to it for the
    # ``generate_script`` job, and the API queues a script for it. Claim judging
    # and topic extraction keep using ``LLM_MODEL``. The script records the model
    # its job actually ran with. Segment and claim caps bound a single
    # generation's size and cost; words-per-minute converts a segment's word count
    # into an estimated spoken duration.
    SCRIPT_LLM_MODEL: str = "claude-sonnet-5"
    MAX_SCRIPT_SEGMENTS: int = 12
    # Sentence-level support check of every script segment against the verified claims it may rest
    # on (``domain.narration_support``): a sentence no claim supports is rewritten once, then taken
    # out. One small model call per sentence (two when it carries a cause or requirement cue), so a
    # long script spends minutes on it - the price of not reading unsupported sentences aloud. Off
    # only to measure, or for a model too weak to judge.
    SCRIPT_SUPPORT_CHECK_ENABLED: bool = True
    # The model that judges each sentence; empty means the script's own model (SCRIPT_LLM_MODEL).
    # A smaller one (e.g. qwen2.5:3b-instruct) is faster, but it is a yes/no judgement that decides
    # what the learner hears, so change it only after ``scripts/check_support_judge.py --eval
    # --model ...`` shows it is as accurate on fair paraphrases and on unsupported additions
    # (measured 2026-10-28: see docs/requirements-checklist-2026-10-27.md, R8).
    SUPPORT_CHECK_LLM_MODEL: str = ""
    # When the writer cannot produce wording a topic's claims support (even after rewrites and
    # removals), read the topic's verified claims out as they stand instead of failing the whole
    # script. Off to get the old behaviour: the generation fails.
    SCRIPT_FALLBACK_TO_CLAIMS: bool = True
    # When the model keeps writing scene text the narration does not contain (even after its
    # rewrites), give the segment one bullet scene made only of the narration's own words
    # instead of leaving it without scenes. Off to get the old behaviour: the segment fails.
    STORYBOARD_FALLBACK_TO_TEXT: bool = True
    # A script that does not already end in a closing is given a fixed one that names the
    # topics it covered (domain.script_closing). The writer's own summary is often removed by
    # the support check, which left lessons ending abruptly. Off to leave the script as the
    # writer and the checks produced it.
    SCRIPT_FIXED_CLOSING: bool = True
    # A script that does not begin by naming its subject gets a short fixed opening made of the
    # accepted topic titles (domain.script_opening).
    SCRIPT_FIXED_OPENING: bool = True
    MAX_CLAIMS_PER_GENERATION: int = 40
    # How many words a minute of narration holds - what a script's length is planned and estimated
    # with. Matches the narration voice's measured pace with its default style and pauses (138 a
    # minute on a four-sentence passage, lower on short ones; scripts/measure_narration_pace.py,
    # 2026-10-28), so a script sized for a target fills about that target once spoken. It was 150
    # while the voice spoke at its trained speed with no added pauses (160 words a minute).
    SCRIPT_WORDS_PER_MINUTE: int = 135
    # How many words a minute a *PowerPoint deck* lesson is planned at (``domain.deck_plan``). A
    # deck's length comes from the words it is given, so the pace has to be the real pace of the
    # narrator. Piper's ``en_GB-cori-medium`` at its defaults was measured at 163 words a minute
    # on a real deck lesson (145 to 180 by section) and 132 on a longer-worded sample, so the pace
    # depends on the words: 160 here, an estimate that the measured narration then replaces. The
    # model-written scripts above keep their own, older estimate.
    DECK_SPEECH_WORDS_PER_MINUTE: int = Field(default=160, ge=60, le=240)

    # Topic extraction (Phase 5). Every one is optional: an ``.env`` written
    # before Phase 5 boots unchanged. ``TOPIC_INPUT_BUDGET_CHARS`` bounds how
    # much of the uploaded material one extraction call is shown - and so its
    # cost; the rest bound the size of the outline the model may return. They
    # are the single home of the numbers ``domain.topic.TopicLimits`` is built
    # from (the domain never reads configuration itself). ``ge=1`` rejects a
    # nonsensical value at start-up rather than mid-job.
    TOPIC_INPUT_BUDGET_CHARS: int = Field(default=48_000, ge=1)
    # Since 2026-10-27 an extraction reads the *whole* document, part by part
    # (``domain.topic_batches``): each part ("window") is at most
    # ``TOPIC_INPUT_BUDGET_CHARS`` of passage text and one model call, whose
    # answer holds at most ``MAX_TOPICS_PER_EXTRACTION`` topics. Neither bounds
    # the document any more - a longer one is simply more windows. What bounds
    # one project is ``MAX_TOPICS_PER_PROJECT`` (the merged inventory, a
    # resource ceiling on what one review page and one script plan handle) and
    # ``TOPIC_EXTRACTION_MAX_WINDOWS`` (the calls one extraction may make; at
    # the default budget that is about 2.9 million characters, far beyond
    # ``MAX_PDF_PAGES``). A document over either is refused or reported, never
    # cut silently. ``TOPIC_SEEDS_PER_WINDOW`` is how many of the user's
    # keywords one call is asked to answer for.
    MAX_TOPICS_PER_EXTRACTION: int = Field(default=40, ge=1)
    MAX_TOPICS_PER_PROJECT: int = Field(default=400, ge=1)
    TOPIC_EXTRACTION_MAX_WINDOWS: int = Field(default=60, ge=1)
    TOPIC_SEEDS_PER_WINDOW: int = Field(default=25, ge=1)
    # The most keywords one project may be given (web: ``MAX_KEYWORDS``). A resource ceiling on the
    # review page, not a topic cap: keywords are read in batches of ``TOPIC_SEEDS_PER_WINDOW``.
    MAX_USER_KEYWORDS: int = Field(default=500, ge=1)
    MAX_TOPIC_DEPTH: int = Field(default=3, ge=1)
    MAX_TOPIC_TITLE_CHARS: int = Field(default=120, ge=1)
    MAX_TOPIC_SUMMARY_CHARS: int = Field(default=400, ge=1)
    MAX_TOPIC_KEYWORDS: int = Field(default=8, ge=1)
    MAX_TOPIC_KEYWORD_CHARS: int = Field(default=40, ge=1)
    MAX_TOPIC_EVIDENCE: int = Field(default=6, ge=1)

    # How long an extraction may sit ``running`` with no worker holding it before
    # it is treated as abandoned by a crashed worker and failed, so the project's
    # topic edits are not blocked for ever. A live job is never failed by this:
    # its worker holds the job's row lock (see ``jobs.fail_stale_running``), so
    # this is only the backstop. It must comfortably exceed the longest a model
    # call can take - the SDK's 600 s read timeout over its three attempts is
    # about 30 minutes - hence the default; lower it only if the client's timeout
    # is lowered too. ``ge=60`` rejects a value short enough to race a healthy
    # worker starting the job.
    TOPIC_EXTRACTION_STALE_AFTER_SECONDS: int = Field(default=3600, ge=60)

    # Candidate claim extraction (Phase 6). Turns each *accepted* topic into a
    # handful of candidate factual claims, then runs each through the existing
    # Evidence Engine unchanged. Every one is optional: an ``.env`` written
    # before Phase 6 boots unchanged. ``CLAIM_INPUT_BUDGET_CHARS`` bounds how
    # much of a topic's own cited material one topic's extraction call is
    # shown - deliberately far smaller than ``TOPIC_INPUT_BUDGET_CHARS``,
    # since it is per topic, not per document. They are the single home of the
    # numbers ``domain.claim_extraction.ClaimCandidateLimits`` is built from.
    CLAIM_INPUT_BUDGET_CHARS: int = Field(default=12_000, ge=1)
    MAX_CLAIMS_PER_TOPIC: int = Field(default=10, ge=1)
    MAX_CLAIM_TEXT_CHARS: int = Field(default=300, ge=1)

    # Mirrors ``TOPIC_EXTRACTION_STALE_AFTER_SECONDS``: how long an
    # ``extract_claims`` job may sit "running" with no worker holding it
    # before it is treated as abandoned and failed.
    CLAIM_EXTRACTION_STALE_AFTER_SECONDS: int = Field(default=3600, ge=60)

    # Duration-aware, topic-scoped script generation (Phase 7). Every one is
    # optional: an ``.env`` written before Phase 7 boots unchanged. Replaces the
    # single whole-project ``compose_script`` call with one outline call plus one
    # call per topic "section" (further split if a topic's own budget would make
    # a single call too large) - see ``domain.script_duration`` for the pure
    # allocation/splitting maths these bound, and ``services.scripts`` for how
    # they are spent. ``MAX_CLAIMS_PER_GENERATION`` (above) still bounds the
    # *whole* script's claim count; ``MAX_CLAIMS_PER_SECTION`` bounds one
    # section's call.
    #
    # ``MIN_SECTION_DURATION_MS`` is the floor every accepted topic's section
    # receives before evidence-proportional duration is added on top. It is the
    # *preferred* floor - the depth each topic ought to get when the target has
    # the time. When too many topics are accepted for every one to get it, the
    # service falls back to ``ABSOLUTE_MIN_SECTION_DURATION_MS`` and flags the
    # generation as "concise coverage" (``services.scripts``).
    #
    # ``ABSOLUTE_MIN_SECTION_DURATION_MS`` is the shortest a section may ever
    # run and still make sense - below this the narration becomes a line of
    # text, not a lesson. A generation whose topics cannot each receive even
    # this is refused with a clear remedy. Added 2026-10-27 for the owner's
    # "dynamic topic count" rule; 10 s matches the shortest coherent
    # lesson-section measured on real narrations.
    #
    # ``MAX_SECTION_DURATION_MS`` is a *per provider call* ceiling, not a cap on
    # a topic's total budget: a topic allocated more than this is split into
    # several ordered sub-sections (same ``topic_id``), never one huge call.
    MIN_SECTION_DURATION_MS: int = Field(default=30_000, ge=1)
    ABSOLUTE_MIN_SECTION_DURATION_MS: int = Field(default=10_000, ge=1_000)
    MAX_SECTION_DURATION_MS: int = Field(default=300_000, ge=1)

    # How many accepted topics one generation may cover - bounds worst-case
    # provider-call count and cost independently of how many topics a project
    # happens to have accepted. Enforced at enqueue time (a clear validation
    # error, never a silent drop of the excess topics). This is a *resource*
    # ceiling, not a quality one - the quality floor is MIN_SECTION_DURATION_MS
    # (and its ABSOLUTE_MIN sibling below). It was 20 until 2026-10-27, when
    # per the owner's "dynamic topic count" rule it was raised so a project with
    # many topics can be covered concisely rather than refused outright.
    MAX_SCRIPT_SECTIONS: int = Field(default=60, ge=1)

    # How many of a topic's own supported claims one section's provider call may
    # see - the oldest-first, deterministically chosen subset when a topic has
    # more than this many (never random, never borrowed from another topic).
    MAX_CLAIMS_PER_SECTION: int = Field(default=15, ge=1)

    # How far the WPM-based ``estimated_duration_ms`` may sit from
    # ``project.target_duration_ms`` (a fraction of the target) before exactly
    # one bounded correction pass re-generates every section with a rescaled
    # word budget. The script is accepted after that pass whatever the result -
    # duration is a target for a not-yet-real TTS estimate, never a hard gate
    # (only structural/provenance failures reject a script).
    SCRIPT_DURATION_TOLERANCE: float = Field(default=0.15, gt=0, lt=1)
    # Whether a script still more than ``SCRIPT_DURATION_TOLERANCE`` over its target after writing
    # (and the correction pass) is brought back to the target by leaving out whole passages - never
    # a topic's last explanation or its definition (``domain.script_ceiling``). When every topic is
    # down to its last explanation the script stays longer than asked and its result says so.
    SCRIPT_FIT_TO_TARGET: bool = True
    # The most words a complete script may hold (owner, 2026-11-06). A hard limit, enforced by code
    # before a script is saved (``domain.script_words``): the lesson is planned for the shorter of
    # the target and this many words' length, whole passages are left out if the writer overshoots,
    # and a script still over it is failed, never saved as ready. 500 words is about 3 min 42 s.
    MAX_SCRIPT_WORDS: int = Field(default=500, ge=10)
    # A selected topic the support check left under MIN_TOPIC_EXPLANATION_MS is given back its own
    # unnarrated verified claims, read out as they stand, up to the minimum (domain.topic_floor);
    # one with none left stays short and is reported. False leaves it short (still reported).
    SCRIPT_TOP_UP_TO_FLOOR: bool = True
    # Topic selection (owner's rule, 2026-10-29): every topic in a lesson gets at least
    # MIN_TOPIC_EXPLANATION_MS of estimated narration - a real explanation (20 s, the coverage
    # report's "full" threshold, plus 15 %: real narration runs a little under its estimate). When
    # the accepted topics cannot all have it within the target, the lesson explains those that fit
    # (the user's own keyword topics first, then the best evidenced) and reports the others.
    # False restores the earlier rule: every accepted topic, concisely or in shared sections.
    TOPIC_SELECTION_ENABLED: bool = True
    MIN_TOPIC_EXPLANATION_MS: int = Field(default=23_000, ge=1_000)

    # The evidence-per-minute guard (``domain.evidence_sufficiency``): the most narration one
    # *supported* claim is allowed to carry, in seconds. A script is refused, before any paid call,
    # when the project's target is longer than its verified claims can honestly fill at this rate -
    # the alternative is padding the script with repeated or invented facts. Conservative on
    # purpose (about 75 words a claim); re-tune it against the first real-provider evaluation,
    # never to make an unsupported target pass.
    EVIDENCE_SECONDS_PER_CLAIM: int = Field(default=30, ge=1, le=3600)

    # How many bounded correction passes a generation may run when the
    # assembled script lands outside ``SCRIPT_DURATION_TOLERANCE`` - each pass
    # re-generates every section once with a rescaled word budget. ``0``
    # disables correction outright (the first pass's result is always
    # accepted); there is no automatic retry beyond this: a script is accepted
    # after its last permitted pass whatever the remaining difference.
    MAX_SCRIPT_CORRECTION_ATTEMPTS: int = Field(default=1, ge=0)

    # How bounded continuity context (previous/next section) is capped, in
    # characters, when built into a section's prompt - deliberately far smaller
    # than a whole script, so passing it never approaches a single huge call.
    CONTINUITY_CONTEXT_CHARS: int = Field(default=600, ge=1)

    # Mirrors TOPIC_EXTRACTION_STALE_AFTER_SECONDS / CLAIM_EXTRACTION_STALE_AFTER_SECONDS:
    # how long a generate_script job may sit "running" with no worker holding it (the
    # handler releases its row lock immediately, same as topic/claim extraction) before it
    # is treated as abandoned by a crashed worker and failed.
    SCRIPT_GENERATION_STALE_AFTER_SECONDS: int = Field(default=3600, ge=60)

    # Local narration synthesis with Piper (Phase 8). Every one is optional: an .env
    # written before Phase 8 boots unchanged. Piper is entirely local, open-source and
    # free to run - no company API key is needed for any of this.
    #
    # PIPER_VOICES_DIR holds the downloaded .onnx/.onnx.json voice files
    # (make voices / scripts/download_piper_voices.py); never committed to git.
    #
    # Piper has no genuine Indian-English voice in its catalogue (see
    # apps/api/README.md, "Text-to-speech"). PIPER_VOICE_EN_IN is therefore, by
    # default, the identical catalogue id as PIPER_VOICE_EN_GB, and
    # PIPER_EN_IN_IS_TEMPORARY_SUBSTITUTE records that fact explicitly rather than
    # letting it be inferred - domain.tts_voice, the API and the frontend all read
    # this flag so an en-IN segment's audio is always labelled as the temporary
    # substitution it is, never silently presented as Indian English.
    PIPER_VOICES_DIR: str = "var/piper-voices"
    PIPER_VOICE_EN_GB: str = "en_GB-cori-medium"
    #
    # The English (India) voice is the genuine Indian-English en_IN-navgurukul_spicor-medium
    # (domain.tts_voice.KNOWN_VOICES; AGPL-3.0; `scripts/download_piper_voices.py`). The owner
    # listened to it against the British voice and accepted its licence on 2026-10-31, so it is
    # the default. An English (India) project is never narrated by a British voice: with a
    # stand-in configured, narration is refused (domain.tts_voice.narration_voice_problem), and
    # start-up refuses a label that disagrees with the voice (en_in_label_problem).
    PIPER_VOICE_EN_IN: str = "en_IN-navgurukul_spicor-medium"
    PIPER_EN_IN_IS_TEMPORARY_SUBSTITUTE: bool = False

    # How Piper speaks. Trained, ``en_GB-cori-medium`` speaks about 160 words a minute with
    # 240-460 ms between sentences - reported as too fast to follow (2026-10-27). Since 2026-10-28
    # the default is 15% slower (length 1.15, Piper's own duration model - not a stretch of the
    # audio) with 400 ms added between sentences and 600 ms at the end of each passage: about 138
    # words a minute, 570-680 ms between sentences (measured: scripts/measure_narration_pace.py).
    # PIPER_LENGTH_SCALE: 1.1 is about 10% slower, 0.9 faster; PIPER_NOISE_SCALE and
    # PIPER_NOISE_W_SCALE are how much the pitch and the rhythm of each sentence may vary (higher
    # is livelier, too high is unsteady).
    # Anything other than the trained values is part of the narration's fingerprint, so changing
    # one re-narrates rather than mixing two ways of speaking in one video.
    PIPER_LENGTH_SCALE: float = Field(default=1.15, gt=0.5, le=2.0)
    PIPER_NOISE_SCALE: float = Field(default=0.667, ge=0, le=1.5)
    PIPER_NOISE_W_SCALE: float = Field(default=0.8, ge=0, le=1.5)
    # Silence inserted between sentences of one passage, and at the end of every passage (so the
    # next one - often the next topic - does not start on the last word). Piper itself writes each
    # sentence's audio straight after the last one; these are real pauses in the recording, never a
    # stretch of the speech. Part of the narration's fingerprint, like the values above; 0 turns
    # each off.
    PIPER_SENTENCE_PAUSE_MS: int = Field(default=400, ge=0, le=2_000)
    PIPER_SEGMENT_END_PAUSE_MS: int = Field(default=600, ge=0, le=3_000)

    # Safety caps on one synthesis job, all generous defaults - never required, never
    # meant to bind in ordinary use. MAX_TTS_CHARS_PER_CALL bounds one internal Piper
    # invocation (domain.script_audio splits a segment's text into chunks at sentence
    # boundaries under this, then concatenates their audio - never exposed as separate
    # segments). MAX_TTS_CHARS_PER_SEGMENT and MAX_TTS_CHARS_PER_SCRIPT are refused at
    # enqueue/synthesis time before any audio is generated, the same "cheap check
    # first" discipline as script generation's own MAX_SCRIPT_SECTIONS.
    MAX_TTS_CHARS_PER_CALL: int = Field(default=1000, ge=1)
    MAX_TTS_CHARS_PER_SEGMENT: int = Field(default=8000, ge=1)
    MAX_TTS_CHARS_PER_SCRIPT: int = Field(default=200_000, ge=1)

    # How many segments may synthesise at once. Piper is CPU-bound and fast (see
    # apps/api/README.md for measured real-time factors); 1 keeps a synthesis job's
    # resource use predictable and avoids contending for the same worker process.
    MAX_CONCURRENT_TTS: int = Field(default=1, ge=1)

    # How long a single segment's synthesis (all of its internal chunks) may run
    # before it is treated as failed - comfortably above the worst real measurement
    # (see apps/api/README.md), never expected to bind for Piper's typical text
    # lengths.
    TTS_SEGMENT_TIMEOUT_SECONDS: int = Field(default=120, ge=1)

    # Mirrors the other STALE_AFTER_SECONDS settings: how long a synthesise_voice job
    # may sit "running" with no worker holding it (same released-lock-immediately
    # shape as generate_script) before it is treated as abandoned and failed.
    SYNTHESIS_STALE_AFTER_SECONDS: int = Field(default=3600, ge=60)

    # Scene / Storyboard layer (Phase 9). Every one is optional: an .env written before
    # Phase 9 boots unchanged. Turns each segment's measured narration audio
    # (script_segment_audio.measured_duration_ms - the sole narration-completeness gate,
    # see domain.storyboard_timing) into an ordered set of fixed-template scenes. The
    # six templates and their per-slot character limits are a fixed contract
    # (domain.storyboard_template), not configuration.
    #
    # MIN_SCENE_DURATION_MS is the shortest a single scene may run; a segment too short
    # to give even one scene this floor is never squeezed into an under-length scene
    # (domain.storyboard_timing.effective_scene_count) - it is handled as the documented
    # degenerate case instead. MAX_SCENES_PER_SEGMENT caps how many scenes one segment's
    # single provider call may propose.
    MIN_SCENE_DURATION_MS: int = Field(default=1500, ge=1)
    MAX_SCENES_PER_SEGMENT: int = Field(default=6, ge=1)

    # Worst-case size bounds, enforced at enqueue time before any provider call
    # (never merely documented) - the same "cheap check first" discipline as script
    # generation's MAX_SCRIPT_SECTIONS. MAX_SCENES_PER_SCRIPT bounds a whole script's
    # scene count; MAX_STORYBOARD_SEGMENTS bounds how many segments (and so provider
    # calls - exactly one per segment, never one per scene) one storyboard generation
    # may cover.
    # (1200 scenes is a scene-count ceiling, not a time limit: it is exactly the worst case of the
    # two limits below it, 200 segments of at most 6 scenes, so it never binds on its own. The check
    # counts the most a script *could* need - every segment at its maximum - not what a writer will
    # propose: a 25-minute, 72-section deck lesson counted 432, which the earlier 300 refused. It is
    # enforced with a clear message, never by dropping scenes.)
    MAX_SCENES_PER_SCRIPT: int = Field(default=1200, ge=1)
    MAX_STORYBOARD_SEGMENTS: int = Field(default=200, ge=1)

    # Mirrors the other STALE_AFTER_SECONDS settings: how long a generate_storyboard job
    # may sit "running" with no worker holding it before it is treated as abandoned by a
    # crashed worker and failed.
    STORYBOARD_STALE_AFTER_SECONDS: int = Field(default=3600, ge=60)

    # Video rendering (Phase 10). Every one is optional: an .env written before Phase 10
    # boots unchanged. FFMPEG_BINARY / FFPROBE_BINARY name the executables (looked up on
    # PATH unless given as a full path). RENDER_VIDEO_ENCODER picks the H.264 encoder:
    # ``libx264`` (software; the default) or ``h264_nvenc`` (NVIDIA hardware) - the encoder
    # is part of every render chunk's fingerprint, so switching it re-renders rather than
    # ever mixing two encoders in one video. Choosing an encoder does not settle H.264 or
    # AAC patent licensing, which is a separate business/legal decision
    # (apps/api/README.md, "Video rendering").
    #
    # MAX_RENDER_DURATION_MS is the longest video one render may produce (10 minutes today;
    # the chunked design itself does not depend on it). It is the single source of truth for
    # "the longest video this product can make end to end", so it is also the longest *target* a
    # script will be written for (``services.scripts``) - writing, narrating and storyboarding a
    # script that then could not be rendered would spend money on a dead end - and the web app
    # mirrors it as the longest length it offers. The database and the API schema still accept 1
    # to 60 minutes (``domain.generation_settings``): the ceiling is a verified capability, not a
    # data limit, and raising this number is the whole of lifting it once the long-video work
    # (the scene ceiling below, all-or-nothing generation, real-provider runs) is done.
    #
    # RENDER_WORK_DIR is where a render's scratch files live ("" = the operating system's
    # temporary directory); before a render is queued the free space there must cover the
    # estimate plus RENDER_MIN_FREE_DISK_MB. RENDER_CONCURRENCY is how many chunks one job
    # renders at once.
    FFMPEG_BINARY: str = "ffmpeg"
    FFPROBE_BINARY: str = "ffprobe"
    RENDER_VIDEO_ENCODER: Literal["libx264", "h264_nvenc"] = "libx264"
    MAX_RENDER_DURATION_MS: int = Field(default=600_000, ge=1_000)
    RENDER_WORK_DIR: str = ""
    RENDER_MIN_FREE_DISK_MB: int = Field(default=1024, ge=0)
    RENDER_CONCURRENCY: int = Field(default=2, ge=1, le=16)

    # Scene transitions (Phase 11). Between two scenes of the same topic the cut is straight;
    # at a topic boundary (and at the start and end of the video) a scene fades in over
    # RENDER_FADE_IN_MS and out over RENDER_FADE_OUT_MS. Milliseconds, 0 to 1500; 0 is a
    # straight cut. The defaults are shorter than the fixed 450 / 300 ms Phase 10 used, to
    # spend fewer frames on a blank or dim screen. Each fade length is part of the
    # fingerprint of the scenes that fade, so changing one re-renders only those scenes.
    RENDER_FADE_IN_MS: int = Field(default=DEFAULT_FADE_IN_MS, ge=0, le=MAX_FADE_MS)
    RENDER_FADE_OUT_MS: int = Field(default=DEFAULT_FADE_OUT_MS, ge=0, le=MAX_FADE_MS)
    # The presenter: a small teacher figure drawn beside the content of every landscape scene, in a
    # gutter of its own at the right (the content is laid out narrower beside it, never under it).
    # It points at the content as each scene's content comes in, then rests, and blinks; it is not
    # lip-synced. Off by default: it changes every frame's layout (and so every chunk's
    # fingerprint), and needs the owner's approval of how it looks (providers.renderer.presenter).
    RENDER_PRESENTER_ENABLED: bool = False

    # Mirrors the other STALE_AFTER_SECONDS settings: how long a render_video job may sit
    # "running" with no worker holding it before it is treated as abandoned by a crashed
    # worker and failed. Chunks it had already finished are kept and reused by the retry.
    RENDER_STALE_AFTER_SECONDS: int = Field(default=3600, ge=60)

    # Mirrors the other STALE_AFTER_SECONDS settings, for a build_evidence (indexing) job. Every
    # STALE_AFTER_SECONDS is measured from the job's last sign of life (its start, or the last
    # progress it reported), so a job that keeps reporting is never reclaimed however long it runs.
    INDEXING_STALE_AFTER_SECONDS: int = Field(default=3600, ge=60)

    @model_validator(mode="after")
    def _no_sign_in_only_on_a_development_machine(self) -> Settings:
        if (
            self.AUTH_MODE == "anonymous"
            and self.ENVIRONMENT not in ("development", "test")
            and not self.ANON_ALLOW_OUTSIDE_DEVELOPMENT
        ):
            raise ValueError(
                f"AUTH_MODE=anonymous (no sign-in) is refused when ENVIRONMENT={self.ENVIRONMENT}. "
                "Set AUTH_MODE=clerk for invited users only."
            )
        return self

    @model_validator(mode="after")
    def _en_in_voice_is_labelled_for_what_it_is(self) -> Settings:
        problem = en_in_label_problem(
            self.PIPER_VOICE_EN_IN, is_temporary_substitute=self.PIPER_EN_IN_IS_TEMPORARY_SUBSTITUTE
        )
        if problem is not None:
            raise ValueError(problem)
        return self

    @model_validator(mode="after")
    def _section_duration_bounds_are_consistent(self) -> Settings:
        if self.MAX_SECTION_DURATION_MS < self.MIN_SECTION_DURATION_MS:
            raise ValueError(
                "MAX_SECTION_DURATION_MS must be >= MIN_SECTION_DURATION_MS "
                f"({self.MAX_SECTION_DURATION_MS} < {self.MIN_SECTION_DURATION_MS})."
            )
        if self.ABSOLUTE_MIN_SECTION_DURATION_MS > self.MIN_SECTION_DURATION_MS:
            raise ValueError(
                "ABSOLUTE_MIN_SECTION_DURATION_MS must be <= MIN_SECTION_DURATION_MS "
                f"({self.ABSOLUTE_MIN_SECTION_DURATION_MS} > {self.MIN_SECTION_DURATION_MS})."
            )
        return self


class MissingSettingsError(RuntimeError):
    """Raised when one or more required settings are absent from the environment."""

    def __init__(self, missing: list[str]) -> None:
        self.missing = missing
        joined = "\n".join(f"  - {name}" for name in missing)
        super().__init__(
            "Missing required environment variables:\n"
            f"{joined}\n\n"
            "Set them in the environment or copy .env.example to .env."
        )


@lru_cache
def get_settings() -> Settings:
    try:
        return Settings()  # type: ignore[call-arg]
    except ValidationError as exc:
        missing = sorted(
            {
                str(error["loc"][0])
                for error in exc.errors()
                if error["type"] == "missing" and error["loc"]
            }
        )
        if missing:
            raise MissingSettingsError(missing) from exc
        raise
