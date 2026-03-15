"""
Pipeline Orchestrator
======================
Process Orchestrator (Agent #1): runs CLEAN -> TRANSFORM -> CURATE in sequence.

Usage:
    python scripts/pipeline_orchestrator.py           # Run all phases
    python scripts/pipeline_orchestrator.py --phase 3  # Run only Phase 3
    python scripts/pipeline_orchestrator.py --phase 4  # Run only Phase 4
    python scripts/pipeline_orchestrator.py --phase 5  # Run only Phase 5
"""

import sys
import os
import json
import argparse
from datetime import datetime, timezone

BASE_DIR = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(BASE_DIR, 'scripts'))

AUDIT_DIR = os.path.join(BASE_DIR, 'scripts', 'audit_results')
LOG_PATH = os.path.join(AUDIT_DIR, 'pipeline_log.json')


def run_phase(phase_num, phase_name, module_name):
    """Run a pipeline phase and handle errors."""
    print(f"\n{'#' * 70}")
    print(f"# ORCHESTRATOR: Starting Phase {phase_num} - {phase_name}")
    print(f"{'#' * 70}")

    ts = datetime.now(timezone.utc)

    try:
        mod = __import__(module_name)
        result = mod.main()
        print(f"\n[ORCHESTRATOR] Phase {phase_num} ({phase_name}) completed successfully.")
        return True, result
    except Exception as e:
        print(f"\n[ORCHESTRATOR] Phase {phase_num} ({phase_name}) FAILED: {e}")
        import traceback
        traceback.print_exc()

        # Log the failure
        log_entry = {
            'phase': phase_name,
            'timestamp': ts.isoformat(),
            'agent': 'orchestrator',
            'status': 'FAILED',
            'error': str(e),
        }
        pipeline_log = []
        if os.path.exists(LOG_PATH):
            with open(LOG_PATH) as f:
                pipeline_log = json.load(f)
        pipeline_log.append(log_entry)
        with open(LOG_PATH, 'w') as f:
            json.dump(pipeline_log, f, indent=2)

        return False, None


def main():
    parser = argparse.ArgumentParser(description='Pipeline Orchestrator')
    parser.add_argument('--phase', type=int, choices=[3, 4, 5],
                        help='Run only a specific phase (3=CLEAN, 4=TRANSFORM, 5=CURATE)')
    args = parser.parse_args()

    print("=" * 70)
    print("PIPELINE ORCHESTRATOR -- CyberTemplate Investigation")
    print(f"Started: {datetime.now(timezone.utc).isoformat()}")
    print(f"Base dir: {BASE_DIR}")
    print("=" * 70)

    phases = [
        (3, 'CLEAN', 'pipeline_phase3_clean'),
        (4, 'TRANSFORM', 'pipeline_phase4_transform'),
        (5, 'CURATE', 'pipeline_phase5_curate'),
    ]

    if args.phase:
        phases = [(n, name, mod) for n, name, mod in phases if n == args.phase]

    results = {}
    for phase_num, phase_name, module_name in phases:
        success, result = run_phase(phase_num, phase_name, module_name)
        results[phase_num] = {'success': success, 'result': result}

        if not success:
            print(f"\n[ORCHESTRATOR] Pipeline halted at Phase {phase_num} due to failure.")
            break

    # Final summary
    print(f"\n{'=' * 70}")
    print(f"PIPELINE ORCHESTRATOR -- FINAL STATUS")
    print(f"{'=' * 70}")
    for phase_num, info in results.items():
        status = "OK" if info['success'] else "FAILED"
        print(f"  Phase {phase_num}: {status}")

    # Read final pipeline log
    if os.path.exists(LOG_PATH):
        with open(LOG_PATH) as f:
            log = json.load(f)
        print(f"\nPipeline log ({len(log)} entries):")
        for entry in log:
            print(f"  [{entry.get('phase', '?')}] {entry.get('timestamp', '?')[:19]} "
                  f"- {entry.get('summary', entry.get('error', 'no summary'))[:100]}")

    all_ok = all(info['success'] for info in results.values())
    print(f"\nOverall: {'ALL PHASES COMPLETE' if all_ok else 'PIPELINE INCOMPLETE'}")
    print(f"Finished: {datetime.now(timezone.utc).isoformat()}")
    return 0 if all_ok else 1


if __name__ == '__main__':
    sys.exit(main())
