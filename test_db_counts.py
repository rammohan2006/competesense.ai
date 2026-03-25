import os
from backend.storage.supabase_client import get_supabase_client

def check_counts():
    client = get_supabase_client()
    if not client:
        print("Supabase client failed")
        return

    tables = [
        "companies",
        "snapshots",
        "changes",
        "insights",
        "scored_insights",
        "predictions",
        "recommendations"
    ]
    
    print("COUNT_CHECK_START")
    for table in tables:
        try:
            res = client.table(table).select("id", count="exact").execute()
            count = res.count
            print(f"{table}: {count}")
        except Exception as e:
            print(f"{table}: ERROR ({e})")
    print("COUNT_CHECK_END")

if __name__ == "__main__":
    check_counts()
