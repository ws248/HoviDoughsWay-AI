"""Read-only Supabase connectivity check.

Run from backend/ with the same environment variables used by the API service:
    python scripts/check_supabase.py

This script never prints the project URL or API key.
"""
import json

from app.services.supabase import supabase_connection_diagnostics


def main() -> None:
    result = supabase_connection_diagnostics()
    print(json.dumps(result, indent=2, sort_keys=True))


if __name__ == "__main__":
    main()
