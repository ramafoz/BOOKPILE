import argparse
from datetime import UTC, datetime, timedelta
import json

from ..database import SessionFactory
from ..defensive_metrics import aggregate_lease_conflicts, aggregate_step_up_rejections


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--window-minutes", type=int, default=15)
    args = parser.parse_args()
    if args.window_minutes < 1 or args.window_minutes > 1440:
        parser.error("--window-minutes must be between 1 and 1440")
    with SessionFactory() as session:
        now = datetime.now(UTC)
        window = timedelta(minutes=args.window_minutes)
        payload = aggregate_lease_conflicts(session, window=window, now=now)
        payload["admin_step_up_rejected"] = aggregate_step_up_rejections(
            session, window=window, now=now
        )
    print(json.dumps(payload, sort_keys=True, separators=(",", ":")))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
