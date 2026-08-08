from __future__ import annotations

import os
import sys
from pathlib import Path

import pandas as pd


PROJECT_ROOT = Path(__file__).resolve().parents[1]
if str(PROJECT_ROOT) not in sys.path:
    sys.path.insert(0, str(PROJECT_ROOT))


from src.data_ingestion import TeamProfile, compute_streak, load_recent_form, load_upcoming_fixtures
from src.importance_engine import context_insight, score_match_importance
from src.reminder_scheduler import EmailConfig, ReminderPreference, build_reminder_rows, send_email_notifications


def require_env(name: str) -> str:
    value = os.getenv(name)
    if not value:
        raise ValueError(f"Missing required environment variable: {name}")
    return value


def print_section(title: str) -> None:
    print(f"\n=== {title} ===")


def main() -> None:
    api_token = require_env("FOOTBALL_DATA_API_TOKEN")
    team_id = int(require_env("FOOTBALL_DATA_TEAM_ID"))
    team_name = os.getenv("SPORTS_TEAM_NAME", "AC Milan")
    league_name = os.getenv("SPORTS_LEAGUE_NAME", "Serie A")
    lookahead_days = int(os.getenv("SPORTS_LOOKAHEAD_DAYS", "45"))

    profile = TeamProfile(team=team_name, league=league_name, team_id=team_id)

    print_section("Loading Live Data")
    fixtures = load_upcoming_fixtures(
        profile=profile,
        prefer_live=True,
        api_token=api_token,
        lookahead_days=lookahead_days,
    )
    recent_form = load_recent_form(profile=profile, prefer_live=True, api_token=api_token)

    if fixtures.empty:
        print(
            "No upcoming fixtures were returned from the live API. "
            f"The script searched the next {lookahead_days} day(s)."
        )
        print(
            "If the season has not started yet, increase SPORTS_LOOKAHEAD_DAYS "
            "or rerun closer to the first scheduled match."
        )
        return

    streak = compute_streak(recent_form)
    scored = score_match_importance(fixtures, streak=streak)
    reminders = build_reminder_rows(scored, ReminderPreference())

    print(f"Tracked team: {team_name} (team id {team_id})")
    print(f"Upcoming fixtures found: {len(fixtures)}")
    print(f"Recent form matches used: {len(recent_form)}")
    print(f"Current streak score: {streak}")
    print(context_insight(team_name, streak=streak, current_rank=4, target_rank=4))

    print_section("Upcoming Matches")
    print(
        scored[
            ["team", "opponent", "competition", "kickoff", "importance_score", "importance_level"]
        ].to_string(index=False)
    )

    print_section("Recent Form")
    if recent_form.empty:
        print("No recent form data returned.")
    else:
        recent_cols = [col for col in ["match", "result", "goals_for", "goals_against", "source"] if col in recent_form.columns]
        print(recent_form[recent_cols].to_string(index=False))

    print_section("Reminder Preview")
    if reminders.empty:
        print("No reminders generated.")
        return

    reminder_preview = reminders[["message", "remind_at", "opponent", "competition"]].copy()
    print(reminder_preview.to_string(index=False))

    print_section("Sending Test Email")
    test_now = pd.Timestamp(reminders.iloc[0]["remind_at"]).to_pydatetime()
    delivery_log = send_email_notifications(
        reminders,
        EmailConfig.from_env(),
        now=test_now,
        dry_run=False,
    )

    if delivery_log:
        print("Email send completed.")
        print(delivery_log)
    else:
        print("No reminders were due in the forced test window.")


if __name__ == "__main__":
    main()
