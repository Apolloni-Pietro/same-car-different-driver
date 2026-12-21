"""
warm_cache.py -- Warmed the local FastF1 cache for years 2018-2025.

Fetches qualifying sessions and saves them into the FastF1 cache so they can
be processed offline by build.py. Stops if rate limits are hit.
"""

# import os
import sys
import fastf1
from fastf1.exceptions import RateLimitExceededError

# Configure Cache
# CACHE_DIR = os.path.expanduser("~/Library/Caches/fastf1")
# os.makedirs(CACHE_DIR, exist_ok=True)
# fastf1.Cache.enable_cache(CACHE_DIR)

# print(f"FastF1 cache enabled at: {CACHE_DIR}")

def check_rate_limit_and_exit(e: Exception):
    """Checks if the exception is due to a rate limit and exits the script if so."""
    err_str = str(e).lower()
    is_rate_limit = (
        isinstance(e, RateLimitExceededError)
        or "500 calls" in err_str
        or "rate limit" in err_str
        or "429" in err_str
    )
    if is_rate_limit:
        print(f"\n[CRITICAL] Rate limit hit: {e}")
        print("Stopping execution to prevent further API blocks. Please wait before retrying.")
        sys.exit(1)

SEASONS = range(2018, 2026)

for season in SEASONS:
    print(f"\n=== Fetching {season} schedule ===")
    try:
        schedule = fastf1.get_event_schedule(season)
    except Exception as e:
        check_rate_limit_and_exit(e)
        print(f"Error fetching schedule for {season}: {e}")
        continue
    
    # Filter for actual grand prix rounds (RoundNumber > 0)
    gp_rounds = schedule[schedule["RoundNumber"] > 0]
    
    for _, event in gp_rounds.iterrows():
        round_num = int(event["RoundNumber"])
        event_name = event["EventName"]
        print(f"  Season {season} R{round_num:02d}: {event_name}...", end="", flush=True)
        
        try:
            # Get Qualifying session
            session = fastf1.get_session(season, round_num, "Q")
            # Load telemetry, laps, weather, etc.
            session.load(laps=True, telemetry=True, weather=True, messages=True)
            print(" Loaded successfully.")
        except Exception as e:
            check_rate_limit_and_exit(e)
            print(f" FAILED: {e}")

print("\nDone warming FastF1 cache!")
