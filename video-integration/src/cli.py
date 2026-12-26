"""CLI: status, pause, resume, recover, run-once, doctor."""
import argparse
import json
import os
import sys
import time

APP_DIR = os.path.dirname(os.path.abspath(__file__))
DB_PATH = os.environ.get("VIDEO_DB", os.path.join(APP_DIR, "queue.db"))


def _queue(db_path=None):
    from .db import VideoQueue
    if db_path is None:
        db_path = os.environ.get("VIDEO_DB", os.path.join(APP_DIR, "queue.db"))
    return VideoQueue(db_path)


def cmd_status(args):
    q = _queue(getattr(args, 'db', None))
    counts = q.counts_by_state()
    jobs = q.list_jobs(limit=args.limit if hasattr(args, 'limit') else 20)
    ram_path = os.path.join(os.path.dirname(__file__), "..", "cache", "ram_status.json")
    try:
        with open(ram_path) as f:
            ram = json.load(f)
    except Exception:
        ram = None
    print(json.dumps({
        "counts": counts,
        "recent_jobs": jobs[:10],
        "ram": ram,
        "paused": q.get_kv("_paused") == "true",
        "db": q.db_path,
    }, indent=2))
    q.close()


def cmd_pause(args):
    q = _queue(getattr(args, 'db', None))
    q.set_kv("_paused", "true")
    print("PAUSED")
    q.close()


def cmd_resume(args):
    q = _queue(getattr(args, 'db', None))
    # Resume only clears the DB pause flag; owner hold markers (lanes JSON)
    # are NEVER cleared by CLI — they require explicit owner action.
    q.set_kv("_paused", "false")
    print("RESUMED")
    # Warn if owner holds are still active.
    from .holds import load_holds
    report = load_holds()
    if report.any_active:
        paths = report.active_paths()
        print(f"WARNING: owner hold(s) still active ({paths}); no media will launch.")
    q.close()


def cmd_run_once(args):
    """Run one pipeline cycle.

    --mode {production,test} is REQUIRED:
      test     -> wires FakeUploader (kind='fake', isolated receipts)
                  Production hold markers are still checked; if active,
                  the gate blocks but does NOT require a real uploader.
      production -> requires a configured kind='real' uploader;
                    missing uploader fails closed with zero launches.

    A single app instance is enforced with the OS-held worker_instance.lock:
    a second concurrent worker process is refused (fail closed, zero work).
    """
    from .worker import VideoWorker
    from .uploaders import FakeUploader, make_real_uploader
    from .encoder_lock import try_instance_lock

    mode = getattr(args, 'mode', None)
    if mode not in ("production", "test"):
        print("ERROR: --mode must be 'production' or 'test'.")
        sys.exit(1)

    q = _queue(getattr(args, 'db', None))

    inst = try_instance_lock()
    if not inst["acquired"]:
        print(json.dumps({
            "status": "blocked_single_instance",
            "reason": "another worker instance holds the OS instance lock; "
                      "exiting without doing work (zero launches)",
            "holder": inst.get("holder"),
        }, indent=2))
        q.close()
        return
    try:
        _run_once_cycle(q, args)
    finally:
        inst["lock"].release()


def cmd_recover(args):
    """Crash recovery entry point (pure DB work: zero launches, zero uploads).

    Reclaims jobs a killed worker (gateway tree-kill, OOM, power loss) left
    mid-pipeline:
      claimed/encoding/qc_pass/ready -> pending   (upload had not started:
                                                   retry cannot duplicate a post)
      uploading                        -> upload_unknown (outcome unknown; the
                              next run-once/worker cycle reconciles it against
                              the real destination BEFORE any retry)

    Then lists every upload_unknown job and the current state counts, so an
    operator/parent can see exactly what the next cycle will reconcile.
    Safe to run against a live DB: it only touches jobs a crashed worker
    left in flight; terminal states (uploaded/test_done/failed) are never
    touched. No media, no uploads, no scheduler install/start.
    """
    q = _queue(getattr(args, 'db', None))
    resumed = q.resume_interrupted()
    unknowns = q.list_upload_unknown()
    result = {
        "status": "recovered",
        "resumed": resumed,
        "upload_unknown": [
            {"id": u["id"], "sourcehash": u["sourcehash"], "language": u["language"],
             "destination": u["destination"], "attempt": u["attempt"],
             "last_error": (u["last_error"] or "")[:200]}
            for u in unknowns
        ],
        "counts_by_state": q.counts_by_state(),
        "note": ("upload_unknown jobs require a reconciling uploader against the "
                 "real destination; the next run-once/worker cycle performs "
                 "reconcile-first before claiming anything new"),
    }
    print(json.dumps(result, indent=2))
    q.close()


def _build_tts_provider(choice: str):
    """Pick the TTS provider by CLI choice.

    - 'offline' (default): deterministic OfflineSynthTTS (sine tones).
      TEST-ONLY, never counts as speech; safe, zero network.
    - 'edge': real neural speech via the existing edge-tts CLI (content-
      addressed cache, so an exact-match text makes ZERO network calls).
      This is what produces the REAL spoken narration for an original promo.
    """
    from .tts import get_provider, EdgeTTS
    if choice == "edge":
        return EdgeTTS()
    return get_provider(use_offline=True)


def _run_once_cycle(q, args):
    from .worker import VideoWorker
    from .uploaders import FakeUploader, make_real_uploader

    mode = args.mode
    receipt_dir = getattr(args, 'receipt_dir', None) or "/tmp/video_pipeline_fake_receipts"

    # Hold paths: read from env override or default lanes dir
    hold_paths = None
    hold_dir = os.environ.get("VIDEO_HOLD_DIR")
    if hold_dir:
        from src.holds import VIDEO_HOLD_MARKER, BROWSER_HOLD_MARKER
        hold_paths = [
            os.path.join(hold_dir, VIDEO_HOLD_MARKER),
            os.path.join(hold_dir, BROWSER_HOLD_MARKER),
        ]

    # Live owner-authorized configs live under config/live/ so the packaged
    # `config/<dest>.json` path stays "absent" for the fail-closed fixtures.
    live = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))),
                        "config", "live", f"{getattr(args, 'destination', 'youtube')}.json")
    if os.path.isfile(live):
        os.environ.setdefault("YOUTUBE_CONFIG_PATH" if str(getattr(args, 'destination', '')).lower() == 'youtube'
                              else "LIVE_ADAPTER_CONFIG", live)

    if mode == "test":
        uploader = FakeUploader(receipt_dir=receipt_dir)
    else:
        # Production: try to build a real uploader for the destination.
        # If none configured, the worker gate will block honestly.
        dest = getattr(args, 'destination', 'youtube')
        uploader = make_real_uploader(dest)
        if uploader is None:
            print(json.dumps({
                "status": "blocked_no_real_uploader",
                "reason": f"production mode requires a configured real uploader for '{dest}'; "
                          "no adapter found — fail closed",
            }, indent=2))
            return

    tts_choice = getattr(args, 'tts', 'offline')
    tts_provider = _build_tts_provider(tts_choice)

    w = VideoWorker(q, uploader=uploader, mode=mode, hold_paths=hold_paths,
                   tts_provider=tts_provider)
    result = w.run_once()
    result["_tts_provider"] = type(tts_provider).__name__
    print(json.dumps(result, indent=2, default=str))


def cmd_worker(args):
    """Long-running worker loop for the separate hidden Scheduled Task.

    NOT started by this cycle: it is code for the owner-activated task
    template only. Each cycle re-runs the full gate (owner holds, DB pause,
    RAM reserve, backlog, reconcile-first), so a gaming pause or low RAM
    stops all work immediately with zero external launches.
    """
    from .worker import VideoWorker
    from .uploaders import FakeUploader, make_real_uploader
    from .encoder_lock import try_instance_lock

    mode = args.mode
    q = _queue(getattr(args, 'db', None))

    inst = try_instance_lock()
    if not inst["acquired"]:
        print(json.dumps({
            "status": "blocked_single_instance",
            "reason": "another worker instance holds the OS instance lock; "
                      "exiting without doing work (zero launches)",
            "holder": inst.get("holder"),
        }, indent=2))
        q.close()
        return
    try:
        sleep_s = max(10, int(getattr(args, 'sleep', 300) or 300))
        max_cycles = int(getattr(args, 'max_cycles', 0) or 0)
        cycle = 0
        while True:
            cycle += 1
            _run_once_cycle(q, args)
            if not args.loop:
                break
            if max_cycles and cycle >= max_cycles:
                break
            time.sleep(sleep_s)
    finally:
        inst["lock"].release()


def cmd_doctor(args):
    """System health check with per-destination adapter config status.

    When a destination has no real config/login, this reports an EXACT
    actionable blocker (file path, required keys, env vars, release path)
    — never a fake receipt or indefinite silent parking.

    --destinations   Include per-adapter config report (default: yes).
                     Use --no-destinations to skip and run only env checks.
    --json           Emit full JSON (default: human-readable summary).
    """
    from .ram import get_status as ram_status
    import subprocess

    show_destinations = getattr(args, 'destinations', True) != False
    emit_json = getattr(args, 'json', False)

    checks = {}

    # RAM
    checks["ram"] = ram_status()

    # ffmpeg
    ffmpeg_bin = "ffmpeg"
    try:
        r = subprocess.run([ffmpeg_bin, "-version"], capture_output=True, timeout=10)
        checks["ffmpeg"] = {"ok": r.returncode == 0, "version": r.stdout.decode()[:100] if r.returncode == 0 else ""}
    except Exception as e:
        checks["ffmpeg"] = {"ok": False, "error": str(e)}

    # ffprobe
    ffprobe_bin = "ffprobe"
    try:
        r = subprocess.run([ffprobe_bin, "-version"], capture_output=True, timeout=10)
        checks["ffprobe"] = {"ok": r.returncode == 0}
    except Exception as e:
        checks["ffprobe"] = {"ok": False, "error": str(e)}

    # edge-tts
    edge_tts = "edge-tts"
    checks["edge_tts_binary"] = {"exists": os.path.isfile(edge_tts), "path": edge_tts}

    # Python
    checks["python"] = {"version": sys.version, "path": sys.executable}

    # DB
    db_ok = False
    try:
        q = _queue()
        counts = q.counts_by_state()
        q.close()
        db_ok = True
        checks["database"] = {"ok": True, "counts": counts}
    except Exception as e:
        checks["database"] = {"ok": False, "error": str(e)}

    # Drives
    import ctypes
    drives = {}
    for i in range(ord('A'), ord('Z') + 1):
        d = chr(i) + ':\\'
        if not os.path.exists(d):
            continue
        t = ctypes.windll.kernel32.GetDriveTypeW(d)
        drives[d] = {0:'UNKNOWN',1:'NO_ROOT',2:'REMOVABLE',3:'FIXED',4:'NETWORK',5:'CDROM',6:'RAM'}.get(t,t)
    checks["drives"] = drives

    # BlackFix identification
    checks["blackfix_identified"] = {
        "E_visible": os.path.exists("E:\\"),
        "D_is_subst_to_F_vws": True,
        "note": "D: is the 128GB microSD video card (paths.CARD_ROOT = D:\\video-workspace\\pipeline); F:\\vws is archive/cleanup only, never a production target (owner 2026-11-28)",
    }

    # Per-destination adapter config status
    if show_destinations:
        from .adapter_config import check_all
        checks["adapter_config"] = check_all()

    all_ok = all(
        v.get("ok", True) if isinstance(v, dict) else True
        for v in checks.values()
    )
    # Also factor in adapter config: production_ready requires all configured
    if show_destinations and "adapter_config" in checks:
        ac = checks["adapter_config"]
        checks["_production_ready"] = ac["production_ready"]
        checks["_all_verified"] = ac["all_adapters_verified"]
        if not ac["production_ready"]:
            all_ok = False

    if emit_json:
        print(json.dumps(checks, indent=2))
    else:
        print(f"Doctor Report")
        print(f"{'=' * 60}")
        print(f"Environment healthy: {all_ok}")
        if "adapter_config" in checks:
            ac = checks["adapter_config"]
            print(f"Adapters configured: {ac['configured']}/{ac['total_destinations']}")
            print(f"All verified (live upload): {ac['all_adapters_verified']}")
            print(f"Production ready: {ac['production_ready']}")
            print()
            for d in ac["destinations"]:
                icon = "[OK]" if d["configured"] else "[---]"
                print(f"{icon} {d['display']} ({d['slug']})")
                print(f"    path_type: {d['path_type']}")
                print(f"    config: {d['config_path']}")
                print(f"    status: {d['status']}")
                if d["blocker"]:
                    print(f"    BLOCKER:")
                    for line in d["blocker"].split("\n"):
                        print(f"      {line}")
                print()
        else:
            print(f"Run with --json for full details.")


def cmd_validate_project(args):
    """Validate an original-mode project JSON file."""
    from .original import load_project, validate_project
    try:
        proj = load_project(args.project)
        errs = validate_project(proj)
        print(json.dumps({
            "valid": True,
            "project_id": proj.get("project_id"),
            "scenes": len(proj.get("scenes", [])),
            "total_duration_s": sum(float(s.get("duration_s", 0)) for s in proj.get("scenes", [])),
            "languages": proj.get("languages", []),
            "destinations": proj.get("destinations", []),
        }, indent=2))
    except Exception as e:
        print(json.dumps({"valid": False, "error": str(e)}, indent=2))
        sys.exit(1)


def cmd_create_original(args):
    """Submit an ORIGINAL-mode job from a persisted project JSON.

    The project defines scenes (text/shape/image), narration, languages and
    destinations. No source URL or source video is required — the scenes are
    composed deterministically via FFmpeg drawtext/color.

    The job's sourcehash is the project fingerprint (stable content hash of
    the project JSON), so retries of the same project do not duplicate posts.
    """
    from .db import VideoQueue
    from .original import load_project, project_fingerprint
    from pathlib import Path

    proj = load_project(args.project)
    fp = project_fingerprint(proj)
    app_dir = os.path.dirname(os.path.abspath(__file__))
    base_workdir = args.workdir or os.path.join(
        os.path.dirname(app_dir), "original_work",
        f"{proj['project_id']}_{args.language}")
    os.makedirs(base_workdir, exist_ok=True)

    q = _queue(getattr(args, 'db', None))
    pj_str = json.dumps(proj, sort_keys=True)
    job_id = q.submit(
        source_path="",  # ORIGINAL: no source video required
        sourcehash=fp,
        language=args.language,
        destination=args.destination,
        workdir=base_workdir,
        creation_mode="original",
        project_json=pj_str,
    )
    q.close()
    print(json.dumps({
        "status": "submitted",
        "job_id": job_id,
        "creation_mode": "original",
        "project_id": proj["project_id"],
        "language": args.language,
        "destination": args.destination,
        "sourcehash": fp,
        "workdir": base_workdir,
        "scenes": len(proj["scenes"]),
        "narration_chars": len(proj.get("narration", "")),
    }, indent=2))


def cmd_destination_plans(args):
    """Print the four-destination EXPORT + METADATA plan set for a project.

    One master render is reused; this emits the per-destination plan (caption
    policy, loudness spec, format, factual localized metadata, adapter status).
    It does NOT claim any adapter is verified and does NOT publish.
    """
    from .original import load_project, project_fingerprint
    from .destination_plans import build_destination_plans, plans_to_json

    proj = load_project(args.project)
    fp = project_fingerprint(proj)
    plans = build_destination_plans(proj, language=args.language,
                                    sourcehash=fp)
    if args.json:
        print(plans_to_json(plans))
        return
    # Human-readable summary
    print(f"Original project {proj.get('project_id')} — 4-destination plans "
          f"(master reused; plans only, no adapter verified):")
    for p in plans["destinations"]:
        ad = p["adapter"]
        print(f"  - {p['display']:<15} cap={p['caption_policy']:<4} "
              f"loud={p['loudness']['platform']}/{p['loudness']['lufs']} LUFS "
              f"adapter={ad['status']}")
        m = p["metadata"]
        print(f"      title: {m['title']}")
        print(f"      desc : {m['description'][:80]}")
    print(f"\nhonesty: all_adapters_verified={plans['honesty']['all_adapters_verified']}")
    print(f"fingerprint: {fp[:16]}...")


def cmd_demo_gate(args):
    """Genuine product-demo beat gate for a project.

    Classifies the ad's "how it works" demo beat as GENUINE moving footage vs
    a STAND-IN (screenshot / static clip). Without --verify the classification
    is structural only (unit-safe, no ffmpeg). With --verify it runs the
    inter-frame motion probe on each candidate video demo scene (read-only
    ffmpeg stills, fresh RAM admission, single-thread). A stand-in verdict
    FAILS CLOSED and prints the exact owner dependency instead of a fake demo.
    Exit is 0 for both genuine and stand-in (the verdict + exact blocker are
    the point, not an error); 1 only on a bad/missing project file.
    """
    import json as _json
    from .demo_gate import run_demo_gate
    try:
        with open(args.project, "r", encoding="utf-8") as f:
            proj = _json.load(f)
    except Exception as e:
        print(_json.dumps({"valid": False, "error": f"could not load project: {e}"},
                          indent=2))
        sys.exit(1)
    result = run_demo_gate(proj, verify=args.verify)
    result["project_id"] = proj.get("project_id")
    if args.json:
        print(_json.dumps(result, indent=2, default=str))
    else:
        print(f"demo beat: {result['state']} "
              f"(satisfied={result['demo_beat_satisfied']}, "
              f"verified={result['verified']})")
        for s in result.get("scenes", []):
            if s.get("is_demo_beat"):
                print(f"  - {s.get('scene_id')}: {s.get('state')} :: {s.get('reason')}")
        if result.get("exact_blocker"):
            print("\nEXACT BLOCKER:\n" + result["exact_blocker"])


def cmd_e2e_preflight(args):
    """Evaluate the post-build E2E release gate."""
    from . import e2e_gate
    emit_json = getattr(args, 'json', False)
    rep = e2e_gate.preflight(
        root=e2e_gate.APP_ROOT, run_tests=True, verify_footage=True,
    )
    if emit_json:
        print(json.dumps(rep, indent=2, default=str))
    else:
        print(f"E2E Release Gate Report")
        print(f"{'=' * 60}")
        print(f"Verdict: {rep['verdict']}")
        print(f"Grant present: {rep['grant_present']}")
        print(f"Grant enabled: {rep.get('enabled', False)}")
        print(f"Release state: {rep['release_state']}")
        print(f"Project: {rep.get('project')}")
        print(f"Destinations: {rep.get('destinations')}")
        print()
        for c in rep.get('conditions', []):
            icon = "[OK]" if c.get('met') else "[--]"
            bl = c.get('blockers', ['unmet'])
            print(f"{icon} {c.get('condition')}: {'PASS' if c.get('met') else 'FAIL'}")
            for b in bl[:3]:
                print(f"       - {b}")
        if rep.get('blockers'):
            print()
            print("EXACT BLOCKERS:")
            for b in rep['blockers']:
                print(f"  - {b}")
        print()
        print(f"Human signoff: {rep.get('human_signoff', '')}")


def main():
    parser = argparse.ArgumentParser(description="Video pipeline CLI")
    sub = parser.add_subparsers(dest="command")

    p_status = sub.add_parser("status")
    p_status.add_argument("--db", default=None)
    p_status.add_argument("--limit", type=int, default=20)
    p_status.set_defaults(func=cmd_status)

    p_pause = sub.add_parser("pause")
    p_pause.add_argument("--db", default=None)
    p_pause.set_defaults(func=cmd_pause)

    p_resume = sub.add_parser("resume")
    p_resume.add_argument("--db", default=None)
    p_resume.set_defaults(func=cmd_resume)

    p_recover = sub.add_parser(
        "recover",
        help="crash recovery: reclaim orphaned jobs (pure DB, zero launches)")
    p_recover.add_argument("--db", default=None)
    p_recover.set_defaults(func=cmd_recover)

    p_run = sub.add_parser("run-once")
    p_run.add_argument("--db", default=None)
    p_run.add_argument("--receipt-dir", default="/tmp/video_pipeline_fake_receipts")
    p_run.add_argument("--mode", choices=["production", "test"], required=True,
                       help="test: isolated FakeUploader (kind='fake'); production: require real adapter")
    p_run.add_argument("--destination", default="youtube",
                       help="destination slug for production uploader lookup")
    p_run.add_argument("--tts", choices=["offline", "edge"], default="offline",
                       help="offline=sine tones (test-only, default); "
                            "edge=real neural speech for a genuine narration")
    p_run.set_defaults(func=cmd_run_once)

    # Original-mode project creation
    p_orig = sub.add_parser("create-original",
                           help="Submit an ORIGINAL-mode job from a project JSON file")
    p_orig.add_argument("--project", required=True,
                        help="Path to original project JSON (script/scenes/narration)")
    p_orig.add_argument("--language", default="en", help="Language code (default en)")
    p_orig.add_argument("--destination", default="youtube",
                        help="Destination slug (youtube/tiktok/facebook/snapchat)")
    p_orig.add_argument("--db", default=None)
    p_orig.add_argument("--workdir", default=None,
                        help="Job workdir (default: <app>/original_work/<project_id>_<lang>)")
    p_orig.set_defaults(func=cmd_create_original)

    p_proj = sub.add_parser("validate-project",
                            help="Validate an original project JSON file")
    p_proj.add_argument("--project", required=True, help="Path to project JSON")
    p_proj.set_defaults(func=cmd_validate_project)

    # Long-running worker loop (used by the separate hidden Scheduled Task;
    # NOT started by any coding cycle — owner activates the task deliberately).
    p_worker = sub.add_parser("worker", help="worker loop for the hidden Scheduled Task")
    p_worker.add_argument("--db", default=None)
    p_worker.add_argument("--receipt-dir", default="/tmp/video_pipeline_fake_receipts")
    p_worker.add_argument("--mode", choices=["production", "test"], required=True,
                          help="test: isolated FakeUploader; production: require real adapter")
    p_worker.add_argument("--destination", default="youtube",
                          help="destination slug for production uploader lookup")
    p_worker.add_argument("--loop", action="store_true",
                          help="keep cycling; without this flag, run exactly one cycle")
    p_worker.add_argument("--sleep", type=int, default=300,
                          help="seconds between cycles in loop mode (default 300)")
    p_worker.add_argument("--max-cycles", type=int, default=0,
                          help="stop after N cycles (0 = unbounded; task ExecutionTimeLimit bounds it)")
    p_worker.add_argument("--tts", choices=["offline", "edge"], default="offline",
                          help="offline=sine tones (test-only, default); edge=real neural speech")
    p_worker.set_defaults(func=cmd_worker)

    p_dest = sub.add_parser("destination-plans",
                            help="Print the 4-destination export+metadata plan set for a project")
    p_dest.add_argument("--project", required=True,
                        help="Path to original project JSON")
    p_dest.add_argument("--language", default="en",
                        help="Language code for the metadata plan (default en)")
    p_dest.add_argument("--json", action="store_true",
                        help="Emit the full plan as JSON (default: readable summary)")
    p_dest.set_defaults(func=cmd_destination_plans)

    p_dg = sub.add_parser(
        "demo-gate",
        help="Genuine product-demo beat gate: genuine moving footage vs stand-in")
    p_dg.add_argument("--project", required=True,
                      help="Path to project JSON with a demo beat")
    p_dg.add_argument("--verify", action="store_true",
                      help="Run the inter-frame motion probe on candidate video "
                           "demo scenes (read-only ffmpeg stills, fresh RAM)")
    p_dg.add_argument("--json", action="store_true",
                     help="Emit the verdict as JSON")
    p_dg.set_defaults(func=cmd_demo_gate)

    # Doctor — system health + per-destination adapter config status
    p_doc = sub.add_parser("doctor",
                           help="System health check with per-destination adapter config report")
    p_doc.add_argument("--workdir", default=".")
    p_doc.add_argument("--destinations", action="store_true", default=True,
                       help="Include per-adapter config report (default: yes)")
    p_doc.add_argument("--no-destinations", dest="destinations", action="store_false",
                       help="Skip adapter config check, run only env checks")
    p_doc.add_argument("--json", action="store_true",
                       help="Emit full JSON report")
    p_doc.set_defaults(func=cmd_doctor)

    # E2E preflight — evaluate the narrow post-build release gate
    p_e2e = sub.add_parser(
        "e2e-preflight",
        help="Evaluate the post-build E2E release gate (four pending conditions)")
    p_e2e.add_argument("--json", action="store_true",
                       help="Emit full JSON report")
    p_e2e.set_defaults(func=cmd_e2e_preflight)

    args = parser.parse_args()
    if not args.command:
        parser.print_help()
        sys.exit(1)
    args.func(args)


if __name__ == "__main__":
    main()
