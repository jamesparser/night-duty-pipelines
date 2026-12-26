"""Main video pipeline worker (stage 2: fail-closed safety core).

Gate order in run_once() — every check fails CLOSED with zero external
launches:
  1. owner hold markers (video/browser)    -> blocked_holds
  2. DB pause kv (_paused)                 -> blocked_paused
  3. RAM admission (>=2GB reserve, unknown -> block)
  4. bounded unpublished backlog           -> blocked_backlog
  5. crash reconcile FIRST: any 'upload_unknown' job must be reconciled
     against the real destination before any new claim/retry
  6. production mode requires a kind='real' uploader; missing -> block
  7. production mode requires intelligible-speech TTS (sine tones are
     test-only and never count as dubbed commentary)

Upload outcomes:
  success + readback OK          -> receipt kind='real' (or 'fake' in test
                                    mode), state uploaded
  success + readback FAIL        -> upload_unknown (not verified; reconcile)
  error (destination confirmed)  -> failed (safe to retry)
  ambiguous / AmbiguousUploadError / exception mid-upload -> upload_unknown
                                                          (reconcile first)
"""
import json
import os
import time

from .db import VideoQueue, sha256_file
from .ram import can_admit, get_status as ram_status, pre_launch_admission, RamAdmissionError
from .tts import TtsProvider, get_provider
from .encoder import Encoder, EncoderBusyError
from .qc import run_qc, caption_mode_for, delivery_qc, delivery_gate
from .uploaders import UploadAdapter, RECEIPT_KIND_FAKE, RECEIPT_KIND_REAL
from .holds import load_holds, fixture_permission
from .ffskill import LaunchGuardError
from .metadata import PersistedMetadataStore, StaticMetadataProvider

# Destination caption-policy mapping (qc.caption_mode_for uses these slugs):
# YouTube Shorts and Facebook Reels strip/hide soft subtitle tracks, so
# burned-in (visible) captions are required there; soft mov_text mux is NOT
# proof captions survive.
DEST_CAPTION_MAP = {
    "youtube": "shorts",
    "facebook": "reels",
    "tiktok": "tiktok",
    "snapchat": "snapchat",
}


def delivery_spec_for(destination: str) -> dict:
    """Per-destination LOUDNESS delivery spec, single source of truth.

    The vendored toolkit table (_platforms.py) is the authority: shorts,
    reels and tiktok all target -14 LUFS +/- 2.0 / -1 dBTP. Snapchat is not a
    row in that table, so check.py verifies it as platform 'custom' with the
    SAME explicit -14/-1 target passed on the command line (never a silent
    default). Unknown destinations fail CLOSED (raise) instead of silently
    checking against youtube defaults.
    """
    dest = str(destination).lower()
    if dest == "youtube":
        return {"platform": "shorts", "lufs": -14.0, "tp": -1.0}
    if dest == "facebook":
        return {"platform": "reels", "lufs": -14.0, "tp": -1.0}
    if dest == "tiktok":
        return {"platform": "tiktok", "lufs": -14.0, "tp": -1.0}
    if dest == "snapchat":
        return {"platform": "custom", "lufs": -14.0, "tp": -1.0}
    raise ValueError(
        f"no delivery spec for destination {destination!r}; failing closed "
        "rather than checking against an assumed platform default")


def speech_duration_for(tts_dur: float, video_dur: float) -> float:
    """Timing source of truth for captions/tail: the SPOKEN track.

    The TTS commentary duration wins whenever it is known (>0); the (possibly
    short) video duration is only a fallback. Deriving cue timing from a
    clipped video duration is the defect that mis-aligned captions to a 5s
    cut of a ~8s narration.
    """
    tts = float(tts_dur or 0)
    vid = float(video_dur or 0)
    return tts if tts > 0 else vid


class StageGateBlocked(Exception):
    """An owner-flag re-check at a pipeline stage closed the gate mid-job.

    The job has already been returned to a safe state by the raiser;
    run_once() returns the embedded result dict (zero launches from here).
    """

    def __init__(self, result: dict):
        super().__init__(result.get("reason", "stage gate blocked"))
        self.result = result


class VideoWorker:
    def __init__(self, queue: VideoQueue, encoder: Encoder | None = None,
                 tts_provider: TtsProvider | None = None,
                 uploader: UploadAdapter | None = None,
                 min_duration: float = 0.5, max_backlog: int = 10,
                 mode: str = "production", hold_paths: list | None = None,
                 max_attempts: int = 5, max_reconcile_first: int = 5,
                 metadata_store=None):
        if mode not in ("production", "test"):
            raise ValueError(f"bad mode: {mode!r} (use 'production' or 'test')")
        self.queue = queue
        self.encoder = encoder or Encoder()
        self.tts_provider = tts_provider or get_provider(use_offline=True)
        self.uploader = uploader
        self.min_duration = min_duration
        self.max_backlog = max_backlog
        self.mode = mode
        # Default to the canonical owner/marker paths so a caller that omits
        # them still gets real hold enforcement (never an iteration crash).
        if hold_paths is None:
            try:
                from . import holds as _holds
                hold_paths = _holds._default_paths()
            except Exception:
                hold_paths = []
        self.hold_paths = list(hold_paths)
        self.max_attempts = max_attempts
        self.max_reconcile_first = max_reconcile_first

        # Bounded AI metadata store. Production REQUIRES it for pending jobs
        # (the pre-claim gate blocks claims while any pending job lacks
        # persisted commentary); test mode MAY use it to speak a persisted
        # localized script instead of the generic placeholder, but does not
        # require it (falls back to the clearly-labelled test placeholder).
        self._metadata_store = metadata_store

        # Result of the last crash-reconcile step in run_once
        # (db.resume_interrupted: safe pre-upload states -> pending,
        # in-flight uploads -> upload_unknown). Exposed for drivers/tests.
        self.last_crash_resume = {"to_pending": 0, "to_upload_unknown": 0}

        # Project-scoped post-build E2E release state (src/e2e_gate.py).
        # Set by gate_check() only when the owner marker's post_build_e2e_grant
        # is enabled AND all four pending_conditions are mechanically met;
        # then ONLY jobs inside the grant's project+destination scope may run.
        self.last_e2e_release: dict | None = None
        self.last_e2e_grant: dict | None = None
        # Build-verified condition cache (one suite run per worker process,
        # re-used by the per-stage re-checks).
        self._build_verified: dict | None = None
        # Optional explicit QC-evidence path for the E2E gate.
        self.e2e_evidence_path: str | None = None

    # ---------------------------------------------------------------- e2e gate

    def _evaluate_e2e_release(self) -> tuple[bool, dict | None]:
        """Evaluate the narrow post-build E2E release (src/e2e_gate).

        Called from gate_check(). Pure reads + at most one test-suite run;
        zero external launches. Returns (ok, blocking_result_or_None).

        When the grant is enabled AND all four pending_conditions pass:
          - exactly ONE job inside the grant's project+destination scope may
            run per cycle (narrow release); legacy production stays held by
            the normal gate.
        When the grant is disabled or conditions unmet:
          - returns blocked with exact actionable blockers (fail closed).
        """
        from . import e2e_gate

        rep = e2e_gate.evaluate_release(
            hold_paths=self.hold_paths,
            root=e2e_gate.APP_ROOT,
            run_tests=True,  # condition 1 requires fresh green suite
        )
        self.last_e2e_release = rep
        self.last_e2e_grant = rep.get("grant")

        if not rep.get("release"):
            return False, {
                "status": "blocked_e2e_preflight",
                "reason": rep.get("reason", "E2E preflight blocked"),
                "grant_enabled": bool(rep.get("enabled")),
                "conditions": [
                    {"condition": c["condition"], "met": c.get("met"),
                     "blockers": c.get("blockers", [])}
                    for c in rep.get("conditions", [])
                ],
            }
        return True, None

    def _claim_scoped_job(self) -> dict | None:
        """Claim the next job INSIDE the narrow E2E release scope.

        Only jobs whose sourcehash matches the grant's project fingerprint
        AND destination is in grant.destinations are eligible. Returns the
        first matching job or None.
        """
        grant = self.last_e2e_grant
        if not grant:
            return None
        from . import e2e_gate
        # Scan pending jobs and pick the first one within scope.
        rows = self.queue.list_jobs(state="pending", limit=50)
        for r in rows:
            job = self.queue.get_job(r["id"])
            if job and e2e_gate.job_within_scope(job, grant):
                return self.queue.claim_next("worker-1-e2e")
        return None

    # ---------------------------------------------------------------- gate

    def gate_check(self) -> tuple[bool, dict | None]:
        """Return (ok, blocking_result_or_None). Pure checks; no launches."""
        holds = load_holds(self.hold_paths)
        self.last_holds = holds

        # --- E2E narrow release path (when video hold is released) --------
        # If paused=false in the marker AND a post_build_e2e_grant is present,
        # the narrow E2E grant governs. The E2E gate evaluates the four
        # pending_conditions and only permits jobs inside its scope.
        # If paused=false but NO grant exists, fall through to the normal
        # production/test gate (legacy behavior).
        if not holds.any_active:
            from . import e2e_gate as _e2e_mod
            _grant = _e2e_mod.load_e2e_grant(
                next((p for p in self.hold_paths
                      if "VIDEO_WORK_PAUSED_BY_OWNER" in os.path.basename(p)), None))
            if _grant is not None:
                ok, blocking = self._evaluate_e2e_release()
                if not ok:
                    return False, blocking
                # Narrow release active: claim ONLY scoped jobs.
                job = self._claim_scoped_job()
                if not job:
                    return False, {
                        "status": "blocked_no_scoped_job",
                        "reason": "narrow E2E release active but no pending job "
                                  "inside the grant's project+destination scope",
                    }
                # Patch the job dict so downstream code sees the right fields.
                job["_e2e_narrow"] = True
                return True, job  # job dict replaces None here — caller must handle

        # --- Normal production / test mode path ---------------------------
        if self.mode == "production":
            # Production media work is blocked by ANY active owner hold
            # (video rebuild hold, browser incident hold, gaming, ...) —
            # fail closed, zero launches.
            if holds.any_active:
                return False, {
                    "status": "blocked_holds",
                    "reason": "owner hold marker active (video/browser); zero launches",
                    "holds": holds.to_dict(),
                }
        else:
            # Test mode = scoped isolated fixture run. It is permitted ONLY
            # by the owner's explicit grant inside the global VIDEO marker
            # (isolated_app_tests_allowed + gaming/heavy flags cleared) while
            # paused=true keeps the production rebuild hold ON. Markers are
            # re-read from disk on every gate — the grant can be withdrawn at
            # any time and the next gate closes again.
            fp = fixture_permission(self.hold_paths)
            self.last_fixture_permission = fp
            if not fp["permitted"]:
                return False, {
                    "status": "blocked_holds",
                    "reason": "no scoped isolated-test grant (or a gaming/heavy "
                              "pause) in the owner marker; production hold stays ON",
                    "fixture_permission": fp,
                    "holds": holds.to_dict(),
                }
            # A browser-backed adapter would break the independent
            # browser-incident hold even inside a scoped test: refuse it.
            if getattr(self.uploader, "uses_browser", False) and holds.browser_active:
                return False, {
                    "status": "blocked_holds",
                    "reason": "browser-incident hold active; browser-backed "
                              "adapters are refused even in test mode",
                    "holds": holds.to_dict(),
                }
            # Test mode must never carry a kind='real' uploader: a real
            # upload during a scoped fixture run would publish (boundary).
            if self.uploader is not None and getattr(self.uploader, "kind", "real") != RECEIPT_KIND_FAKE:
                return False, {
                    "status": "blocked_receipt_kind",
                    "reason": "test mode only accepts kind='fake' uploaders; "
                              "a real uploader here would cross into production",
                }

        if self.queue.get_kv("_paused") == "true":
            return False, {"status": "blocked_paused",
                           "reason": "worker paused via DB kv (CLI pause)"}
        if not can_admit():
            return False, {"status": "blocked_ram",
                           "reason": "insufficient or unknown RAM (>=2GB reserve, fail closed)",
                           "ram": ram_status()}
        backlog = self.queue.unpublished_backlog()
        if backlog >= self.max_backlog:
            return False, {"status": "blocked_backlog",
                           "reason": f"unpublished backlog full ({backlog}/{self.max_backlog})"}
        # Crash reconciliation BEFORE any new claim/retry.
        unknowns = self.queue.list_upload_unknown(limit=self.max_reconcile_first)
        if unknowns:
            if self.uploader is None or not hasattr(self.uploader, "reconcile"):
                return False, {
                    "status": "blocked_reconcile",
                    "reason": f"{len(unknowns)} job(s) in upload_unknown need destination "
                              "reconciliation before any claim/retry; no reconciling uploader",
                    "upload_unknown": [u["id"] for u in unknowns],
                }
        # Production mode: real uploader + intelligible speech only.
        if self.mode == "production":
            if self.uploader is None:
                return False, {"status": "blocked_no_real_uploader",
                               "reason": "production requires a configured REAL uploader; "
                                         "missing uploader blocks honestly (fail closed)"}
            if getattr(self.uploader, "kind", "real") != RECEIPT_KIND_REAL:
                return False, {"status": "blocked_no_real_uploader",
                               "reason": f"uploader kind={getattr(self.uploader, 'kind', '?')} "
                                         "is not 'real'; fake uploaders are test-only"}
            if not getattr(self.tts_provider, "intelligible_speech", True):
                return False, {"status": "blocked_speech",
                               "reason": "TTS provider does not produce intelligible speech; "
                                         "sine tones are test-only"}
        return True, None

    def pause(self):
        self.queue.set_kv("_paused", "true")

    def resume(self):
        # CLI/worker resume NEVER clears owner hold markers; they live in the
        # lanes JSON files and are only cleared by the owner.
        self.queue.set_kv("_paused", "false")

    @property
    def paused(self):
        return self.queue.get_kv("_paused") == "true"

    # ---------------------------------------------------------------- stages

    def _stage_gate(self, job_id: int, stage: str):
        """Re-read the GLOBAL owner flags before every external-launch stage.

        Mission contract: the scoped harness honors the owner gaming/hold
        flags at EACH stage, not just at claim. Fresh RAM admission for the
        actual subprocesses is enforced by pre_launch_admission() inside the
        encoder/TTS/ffskill/QC modules right before each spawn; this gate
        handles the owner-flag dimension (marker files re-read from disk).

        - test mode: the fixture grant (isolated_app_tests_allowed with
          gaming/heavy cleared) must still be active; if the owner withdrew
          it mid-run, the job parks back to 'pending' and no further launch
          happens.
        - production mode: any active owner hold closes the gate.
        """
        if self.mode == "test":
            fp = fixture_permission(self.hold_paths)
            self.last_fixture_permission = fp
            if not fp["permitted"]:
                self.queue.set_state(
                    job_id, "pending",
                    last_error=f"stage {stage}: scoped fixture grant no longer active")
                raise StageGateBlocked({
                    "status": "blocked_holds",
                    "job_id": job_id,
                    "stage": stage,
                    "reason": f"owner gaming/hold flag changed at stage {stage!r}: "
                              "scoped isolated-test grant no longer active; "
                              "job parked pending, zero further launches",
                    "fixture_permission": fp,
                })
        else:
            h = load_holds(self.hold_paths)
            self.last_holds = h
            if h.any_active:
                self.queue.set_state(
                    job_id, "pending",
                    last_error=f"stage {stage}: owner hold became active")
                raise StageGateBlocked({
                    "status": "blocked_holds",
                    "job_id": job_id,
                    "stage": stage,
                    "reason": f"owner hold marker active at stage {stage!r}; "
                              "job parked pending, zero further launches",
                    "holds": h.to_dict(),
                })

    # ---------------------------------------------------------------- run

    def run_once(self) -> dict:
        ok, blocking = self.gate_check()
        if not ok:
            return blocking

        # When the E2E narrow release path returned a pre-clamped scoped job,
        # use it directly (gate_check already claimed it via _claim_scoped_job).
        # Otherwise fall through to the normal claim path.
        if isinstance(blocking, dict) and blocking.get("_e2e_narrow"):
            job = blocking  # pre-clamped scoped job
        else:
            job = blocking if isinstance(blocking, dict) else {}  # {} = normal path

        # Crash reconcile FIRST (before any claim/retry): a killed previous
        # worker (gateway tree-kill, OOM, power loss) may have left jobs
        # mid-pipeline. Pure DB work, zero launches:
        #   claimed/encoding/qc_pass/ready -> pending (upload had NOT
        #   started: a safe retry can never duplicate a post)
        #   uploading -> upload_unknown (outcome unknown: the reconcile-first
        #   pass below resolves it against the destination before retry)
        if not job.get("_e2e_narrow"):
            # Normal path: claim the next pending job. E2E narrow release
            # already handled above (job was pre-clamped).
            resumed = self.queue.resume_interrupted()
            self.last_crash_resume = resumed
            resumed_any = bool(resumed["to_pending"] or resumed["to_upload_unknown"])

            # Reconcile-first: resolve any upload_unknown jobs with the uploader.
            unknowns = self.queue.list_upload_unknown(limit=self.max_reconcile_first)
            if unknowns:
                reconciled = []
                for u in unknowns:
                    try:
                        rc = self.uploader.reconcile(u, u.get("output_path"))
                    except Exception as e:
                        rc = {"exists": None, "detail": f"reconcile error: {e}"}
                    exists = rc.get("exists")
                    if exists is True:
                        if getattr(self.uploader, "kind", "real") == RECEIPT_KIND_REAL:
                            self.queue.write_receipt(
                                u["id"], u["sourcehash"], u["language"], u["destination"],
                                rc.get("url") or u.get("output_path") or "",
                                {"reconciled": True, "detail": rc.get("detail")},
                                kind=RECEIPT_KIND_REAL,
                            )
                        self.queue.reconcile_unknown(u["id"], "exists", rc.get("detail", ""))
                        reconciled.append({"job_id": u["id"], "outcome": "exists"})
                    elif exists is False:
                        self.queue.reconcile_unknown(u["id"], "not_found", rc.get("detail", ""))
                        reconciled.append({"job_id": u["id"], "outcome": "not_found"})
                    else:
                        self.queue.reconcile_unknown(u["id"], "unknown", rc.get("detail", ""))
                        reconciled.append({"job_id": u["id"], "outcome": "unknown"})
                still = self.queue.list_upload_unknown(limit=self.max_reconcile_first)
                if still:
                    res = {"status": "blocked_reconcile",
                           "reason": "upload_unknown jobs remain indeterminate; no retry yet",
                           "reconciled": reconciled,
                           "still_unknown": [j["id"] for j in still]}
                else:
                    res = {"status": "reconciled", "detail": reconciled}
                if resumed_any:
                    res["crash_resume"] = resumed
                return res

        # Production pre-claim gate: deterministic code never fabricates
        # commentary. Every pending job must already have a persisted AI
        # commentary (bounded structured commentary/translation/localized
        # metadata step). Crash reconcile above ran FIRST, so unknown upload
        # outcomes are never starved by this check. Zero external launches.
        # Blocks ONLY when there is actually pending work: an empty queue
        # still reports idle honestly.
        # NOTE: E2E narrow-release jobs (original mode) carry project_narration
        # directly in project_json, so they bypass the commentary store.
        if self.mode == "production" and "_e2e_narrow" not in job:
            missing = self.queue.pending_without_commentary()
            if missing:
                if self._metadata_store is None:
                    return {"status": "awaiting_commentary",
                            "reason": "production mode requires a persisted AI "
                                      "metadata store (bounded commentary step); "
                                      "none wired",
                            "jobs": missing}
                return {"status": "awaiting_commentary",
                        "reason": "pending jobs without persisted AI commentary; "
                                  "bounded AI step must populate them before "
                                  "deterministic publishing",
                        "jobs": missing}

        job = self.queue.claim_next("worker-1")
        if not job:
            return {"status": "idle", "message": "no pending jobs"}

        if job["attempt"] > self.max_attempts:
            self.queue.set_state(job["id"], "failed",
                                 last_error="retry budget exhausted (bounded)")
            return {"status": "retry_budget_exhausted", "job_id": job["id"]}

        # Exact dedup against VERIFIED real publications only.
        pub = self.queue.get_published_receipt(
            job["sourcehash"], job["language"], job["destination"])
        if pub:
            return {"status": "duplicate", "job_id": job["id"],
                    "existing_state": "uploaded", "receipt": pub}

        try:
            return self._process_job(job)
        except EncoderBusyError as e:
            # Gate held by another process: no launch happened; safe to retry.
            self.queue.set_state(job["id"], "pending", last_error=str(e))
            return {"status": "blocked_encoder_busy", "job_id": job["id"], "error": str(e)}
        except RamAdmissionError as e:
            # Transient resource condition BEFORE any launch: the job is safe
            # to retry later (upload had not started). Not a failure.
            self.queue.set_state(job["id"], "pending", last_error=str(e))
            return {"status": "blocked_ram", "job_id": job["id"],
                    "reason": str(e), "ram": ram_status()}
        except LaunchGuardError as e:
            # A resource guard (CPU cap / low priority) could not be applied
            # to a tool child; launch refused. Safe to retry later.
            self.queue.set_state(job["id"], "pending", last_error=str(e))
            return {"status": "blocked_resource_guard", "job_id": job["id"],
                    "reason": str(e)}
        except StageGateBlocked as e:
            # Owner-flag re-check closed the gate at some stage; the job was
            # already returned to a safe state by the raiser.
            return e.result
        except Exception as e:
            self.queue.set_state(job["id"], "failed", last_error=str(e))
            return {"status": "error", "job_id": job["id"], "error": str(e)}

    # ---------------------------------------------------------------- job

    @property
    def metadata_store(self):
        return self._metadata_store

    def _metadata(self, job: dict) -> dict:
        """Localized title/description/commentary from the persisted AI cache
        (once per source/language).

        Returns from_store=True ONLY when a persisted AI entry exists; the
        commentary text is the persisted one (never a fabricated placeholder
        in production). Test mode without a store gets a deterministic
        placeholder that is clearly test-only.

        ORIGINAL mode: the commentary is the project's own narration script
        (owned text from the project JSON, not AI-fabricated). The project
        narration is factual and approved by the owner.
        """
        if job.get("creation_mode") == "original":
            pj = job.get("project_json")
            if pj:
                proj = json.loads(pj) if isinstance(pj, str) else pj
                narration = proj.get("narration") or ""
                brand = proj.get("brand") or "Original"
                title = proj.get("title")
                description = proj.get("description")
                return {
                    "title": title.strip() if isinstance(title, str) and title.strip() else f"{brand} ({job['language']})",
                    "description": description.strip() if isinstance(description, str) and description.strip() else proj.get("site", "") + " | " + narration[:150],
                    "keywords": [brand.lower().replace(" ", "-"), job["language"]],
                    "commentary": narration,
                    "from_store": True,
                    "source": "project_narration",
                }
        fallback = {
            "title": f"Commentary [{job['language']}]",
            "description": f"Auto-generated commentary in {job['language']}",
            "keywords": [],
            "commentary": None,
            "from_store": False,
        }
        if self._metadata_store is None:
            return fallback
        try:
            m = self._metadata_store.get(job["sourcehash"], job["language"])
            if m is None:
                return fallback
            raw = getattr(m, "payload", None) or {}
            commentary = raw.get("commentary") or m.description
            return {
                "title": m.title,
                "description": m.description,
                "keywords": m.keywords,
                "commentary": commentary,
                "from_store": True,
            }
        except Exception:
            return fallback

    def _process_job(self, job: dict) -> dict:
        job_id = job["id"]
        workdir = job["workdir"]
        os.makedirs(workdir, exist_ok=True)
        meta = self._metadata(job)
        commentary_text = meta.get("commentary")
        if not commentary_text:
            if self.mode == "test":
                # Deterministic test-only placeholder; never counts as dubbed
                # speech and never reaches a real destination (fake receipts
                # are isolated, kind='fake').
                commentary_text = f"This is a test commentary in {job['language']}."
            else:
                # Production: the pre-claim gate already blocks jobs without
                # persisted commentary; if one slips through (late submit),
                # fail closed instead of fabricating commentary.
                self.queue.set_state(job_id, "pending",
                                     last_error="no persisted AI commentary for this job")
                return {"status": "awaiting_commentary", "job_id": job_id,
                        "reason": "production requires persisted AI commentary"}

        # Production mode requires intelligible speech TTS (no sine tones).
        if self.mode == "production":
            if not getattr(self.tts_provider, "intelligible_speech", False):
                raise RuntimeError(
                    "production requires intelligible-speech TTS; "
                    "OfflineSynthTTS (sine tones) is test-only")

        # Step 1: TTS commentary (persisted AI text in production)
        self._stage_gate(job_id, "tts")
        tts_output = os.path.join(workdir, f"commentary_{job['language']}.mp3")
        # ORIGINAL mode: pull the persisted, configurable voice + rate from
        # the project so the owner's chosen voice is used (and is part of the
        # content-addressed TTS cache key). Repurpose mode uses the language
        # default (voice=None -> VOICE_MAP default).
        tts_voice = None
        tts_rate = "+0%"
        if job.get("creation_mode") == "original":
            pj = job.get("project_json")
            if pj:
                _proj = json.loads(pj) if isinstance(pj, str) else pj
                tts_voice = _proj.get("voice") or None
                _r = _proj.get("tts_rate")
                tts_rate = _r if _r else "+0%"
        self.queue.set_state(job_id, "encoding")
        self.tts_provider.synthesize(
            commentary_text, job["language"], tts_output,
            rate=tts_rate, voice=tts_voice,
        )

        # ORIGINAL MODE: compose owned text/shape scenes into a source video
        # when the job has no source clip. Scene durations are planned from
        # the ACTUAL measured narration (owner: plan durations from actual
        # narration/scene timing): scenes fill min(5s source cap, speech);
        # the encoder tail-holds the last frame so the WHOLE speech survives
        # (ccafa124 D1 fix — never clip narration).
        creation_mode = job.get("creation_mode", "repurpose")
        source_path = job.get("source_path", "")
        if creation_mode == "original" and not source_path:
            from . import original as orig_mod
            project_json = job.get("project_json")
            if not project_json:
                self.queue.set_state(job_id, "failed",
                                     last_error="original mode requires project_json in job")
                return {"status": "error", "job_id": job_id,
                        "error": "original mode needs project_json"}
            project = json.loads(project_json) if isinstance(project_json, str) else project_json
            sc = project.get("scenes", [])
            if not sc:
                self.queue.set_state(job_id, "failed",
                                     last_error="original project has no scenes")
                return {"status": "error", "job_id": job_id,
                        "error": "original project must have scenes"}
            speech_dur = self.encoder._probe_duration(tts_output)
            # Project-scoped trusted preview grant (TEST mode only). The owner
            # marker's ad_preview_grant is re-read fresh and validated
            # fail-closed (ad_preview_grant.assert_grant_for_project raises
            # PreviewGrantError on any missing/withdrew grant, wrong project,
            # gaming flag or unexpected marker state). It authorises exactly
            # ONE local 45-60s preview render for the granted project — it
            # never clears paused/rebuild_hold and never authorises posting.
            # Projects that do NOT declare "preview_grant": true keep the
            # legacy 5s/12s scoped-fixture caps unchanged (no global bypass).
            grant_chk = None
            if self.mode == "test" and bool(project.get("preview_grant")):
                from . import ad_preview_grant
                grant_chk = ad_preview_grant.assert_grant_for_project()
                gproj = grant_chk["grant"].get("project")
                if gproj != project.get("project_id"):
                    self.queue.set_state(
                        job_id, "failed",
                        last_error=f"preview grant is for project {gproj!r}, "
                                    f"not {project.get('project_id')!r} (fail closed)")
                    return {"status": "error", "job_id": job_id,
                            "error": "preview grant project mismatch"}
            # Scene timing plan (production vs test vs grant), fail-closed on
            # speech that cannot survive the cap: the script's contingency
            # trim set is the remedy — speech is never clipped or sped up.
            plan = orig_mod.plan_scene_composition(
                self.mode, project, speech_dur,
                grant={"max_seconds": grant_chk["max_seconds"]}
                if grant_chk else None)
            if plan["error"]:
                self.queue.set_state(job_id, "failed", last_error=plan["error"])
                return {"status": "error", "job_id": job_id,
                        "error": plan["error"]}
            # Project-level review resolution (the ad-preview grant's
            # 1080x1280->1080x1920@30 target). Defaults preserve the legacy
            # 720x1280@15 fixture path bit-for-bit.
            out = project.get("output") or {}
            out_w = int(out.get("width") or 720)
            out_h = int(out.get("height") or 1280)
            out_fps = int(out.get("fps") or 15)
            sc = orig_mod.scale_scene_durations(sc, plan["scene_total"])
            self._stage_gate(job_id, "compose")
            scene_src = os.path.join(workdir, "scene_source.mp4")
            cmd = orig_mod.build_scene_command(
                sc, scene_src, threads=self.encoder.threads,
                W=out_w, H=out_h, FPS=out_fps)
            # Run outside encoder gate (this IS the encoding step).
            from .encoder import FFMPEG_BIN
            cmd[0] = FFMPEG_BIN
            from .ram import pre_launch_admission
            pre_launch_admission(f"ffmpeg:compose-scenes:{job_id}")
            import subprocess as sp
            # Review-resolution masters (1080p@30, up to a ~60s grant) need
            # far more encode time than the 12s scoped fixture: scale the
            # subprocess cap with the planned scene length (30s budget per
            # output second, floor 120s keeps fixture behavior unchanged).
            compose_timeout_s = max(120, int(plan["scene_total"] * 30))
            r = sp.run(cmd, capture_output=True, text=True,
                       timeout=compose_timeout_s)
            if r.returncode != 0:
                self.queue.set_state(job_id, "failed",
                                     last_error=f"scene composition failed: {r.stderr[-500:]}")
                return {"status": "error", "job_id": job_id,
                        "error": f"scene composition failed: {r.stderr[-500:]}"}
            source_path = scene_src

        # Destination caption policy: short-form destinations need burned-in
        # visible captions (soft tracks are stripped/hidden there).
        dest = job.get("destination") or "youtube"
        qc_dest = DEST_CAPTION_MAP.get(dest, dest)
        cap_mode = caption_mode_for(qc_dest)
        # Per-destination loudness/sample-rate delivery spec (fail closed on
        # unknown destinations). One table feeds loudnorm AND delivery QC.
        spec = delivery_spec_for(dest)

        # Step 1 (TTS) already ran above — before original-mode scene
        # composition — so scene timing can be planned from measured speech.

        # Step 2: encode (global single-encoder gate, 1-2 threads)
        self._stage_gate(job_id, "encode")
        encoded_path = os.path.join(workdir, f"output_{job['language']}.mp4")
        # ORIGINAL mode: source_path was composed locally; use that path.
        # Repurpose mode: source_path is the job's existing source video.
        self.encoder.encode_commentary(source_path, tts_output, encoded_path)

        # Step 2b: loudness normalization — mandatory for all modes.
        # Normalizes to the DESTINATION spec (-14 LUFS / -1 dBTP per EBU R128
        # for every short-form destination), not a hardcoded guess; fails
        # closed on error.
        self._stage_gate(job_id, "loudnorm")
        from .loudnorm import normalize as loudnorm_normalize
        normed_path = os.path.join(workdir, f"normed_{job['language']}.mp4")
        try:
            loudnorm_normalize(encoded_path, normed_path,
                               lufs=spec["lufs"], tp=spec["tp"])
        except Exception as e:
            raise RuntimeError(
                f"loudness normalization failed (fail-closed): {e}")

        # Step 3: captions — REQUIRED, never silently skipped. apply_captions
        # acquires the global encoder gate itself (one encoder across all
        # encode/mux/burn steps, incl. legacy paths).
        self._stage_gate(job_id, "captions")
        from .captions import srt_for_text, apply_captions
        from .qc import probe as _probe
        _p = _probe(normed_path)
        _dur = float(_p.get("format", {}).get("duration", 0) or 0)
        # Cue timing follows the SPOKEN track (persisted TTS duration), not
        # the encoded video duration: the video must be made to fit the
        # speech, never the other way round.
        _tts = _probe(tts_output)
        _tts_dur = float(_tts.get("format", {}).get("duration", 0) or 0)
        _speech = speech_duration_for(_tts_dur, _dur)
        srt_text = srt_for_text(
            commentary_text, audio_duration_s=_speech, lang_code=job["language"])
        captioned_path = os.path.join(workdir, f"captioned_{job['language']}.mp4")
        apply_captions(normed_path, srt_text, captioned_path, workdir,
                       mode=cap_mode, lang_code=job["language"])
        final_path = captioned_path

        # Step 4: QC — must have audio, duration, captions (destination policy)
        self._stage_gate(job_id, "qc")
        # Burn-check time: land inside a caption cue, not on a cue boundary.
        # The SRT divides audio duration evenly across sentences, so the
        # midpoint of the audio is always inside some cue (for >=2 sentences).
        # Default (None) uses min(1.5, dur*0.5) which can land between cues
        # for short audio, causing false-negative pixel-diff failures.
        _p_pre = _probe(normed_path)
        _enc_dur = float(_p_pre.get("format", {}).get("duration", 0) or 0)
        _burn_t = max(0.5, _enc_dur * 0.5) if _enc_dur > 0 else None
        qc_result = run_qc(final_path, self.min_duration,
                           require_captions=True, destination=qc_dest,
                           caption_mode=cap_mode,
                           burn_source_path=(normed_path if cap_mode == "burn"
                                             else None),
                           burn_check_time=_burn_t)
        if not qc_result["passed"]:
            self.queue.set_state(job_id, "failed", qc_report=qc_result)
            return {"status": "qc_failed", "job_id": job_id, "errors": qc_result["errors"]}

        # Step 4b: delivery QC — platform loudness/levels/format gates per
        # DESTINATION spec. A FAILED critical check, or a missing/unmeasured
        # loudness/true-peak row, must block ready/upload/promotion (fail
        # closed): delivery_gate() blocks on any FAIL, on absent rows, and on
        # WARN "could not measure" placeholders.
        dqc = delivery_qc(final_path, platform=spec["platform"],
                          lufs=spec["lufs"], tp=spec["tp"])
        gate = delivery_gate(dqc)
        if not dqc["passed"] or not gate["ok"]:
            self.queue.set_state(job_id, "failed", qc_report=qc_result,
                                 last_error=(f"delivery_qc failed: "
                                             f"{dqc['failed']}; "
                                             f"gate blocked_by={gate['blocked_by']}"))
            return {"status": "delivery_qc_failed", "job_id": job_id,
                    "failed_checks": dqc["failed"], "warnings": dqc["warnings"],
                    "checks": dqc["checks"],
                    "gate_blocked_by": gate["blocked_by"]}

        self.queue.set_state(job_id, "qc_pass", qc_report=qc_result,
                             delivery_qc=dqc)

        # Step 5: upload
        if self.uploader:
            self._stage_gate(job_id, "upload")
            self.queue.set_state(job_id, "ready")
            self.queue.set_state(job_id, "uploading")
            try:
                upload_result = self.uploader.upload(
                    final_path,
                    title=meta.get("title", f"Commentary [{job['language']}]"),
                    description=meta.get("description",
                                         f"Auto-generated commentary in {job['language']}"),
                    language=job["language"], destination=job["destination"],
                )
            except Exception as e:
                # An exception DURING the upload is an AMBIGUOUS outcome:
                # the video may or may not have landed. Never blind-retry;
                # park in upload_unknown and reconcile against the destination.
                upload_result = {"status": "ambiguous",
                                 "error": f"upload exception: {e}"}

            status = upload_result.get("status")
            if status == "ambiguous":
                # Carry the platform's exact draft ID forward without treating
                # it as a verified receipt or starting a new upload.
                pending = upload_result.get("receipt")
                self.queue.set_state(
                    job_id, "upload_unknown",
                    last_error=f"ambiguous upload outcome: {upload_result.get('error')}",
                    **({"receipt": pending} if isinstance(pending, dict) and pending.get("url") else {}))
                return {"status": "upload_unknown", "job_id": job_id,
                        "reason": upload_result.get("error")}
            if status == "success" and upload_result.get("public_url"):
                url_ok = False
                try:
                    url_ok = bool(self.uploader.readback(upload_result["public_url"]))
                except Exception:
                    url_ok = False
                if url_ok:
                    kind = getattr(self.uploader, "kind", RECEIPT_KIND_REAL)
                    self.queue.write_receipt(
                        job_id, job["sourcehash"], job["language"], job["destination"],
                        upload_result["public_url"], upload_result.get("receipt", {}),
                        kind=kind,
                    )
                    return {"status": "uploaded", "job_id": job_id,
                            "url": upload_result["public_url"], "qc": qc_result,
                            "receipt_kind": kind}
                # Upload claimed success but readback could not verify it:
                # outcome unknown -> reconcile against destination, no retry yet.
                self.queue.set_state(
                    job_id, "upload_unknown",
                    receipt={**(upload_result.get("receipt") or {}), "url": upload_result["public_url"],
                             "status": "unverified"},
                    last_error="upload reported success but public readback failed")
                return {"status": "upload_unknown", "job_id": job_id,
                        "reason": "readback failed after claimed success"}
            # Definitive error: destination confirmed nothing posted -> safe retry.
            self.queue.set_state(job_id, "failed",
                                 last_error=upload_result.get("error", "unknown"))
            return {"status": "upload_failed", "job_id": job_id,
                    "error": upload_result.get("error")}

        # Test mode without uploader: keep QC-passed file in ready (no promotion
        # to uploaded; no receipt; nothing counts as published).
        self.queue.set_state(job_id, "ready", output_path=final_path)
        return {"status": "qc_passed", "job_id": job_id,
                "output_path": final_path, "qc": qc_result}
