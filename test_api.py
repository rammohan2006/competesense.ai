import requests
import json
import time

BASE = "http://localhost:8000/api"

print("=== Starting Analysis ===")
start = time.time()
resp = requests.post(f"{BASE}/analyze", json={
    "my_company": "TestCorp",
    "competitors": [{"name": "Stripe", "url": "https://stripe.com"}]
}, timeout=300)
elapsed = time.time() - start
print(f"Status: {resp.status_code} (took {elapsed:.0f}s)")

if resp.status_code == 200:
    data = resp.json()
    report_id = data.get("report_id", "")
    print(f"Report ID: {report_id}")

    # Fetch the full report
    report = requests.get(f"{BASE}/reports/{report_id}").json()

    insights = report.get("insights", [])
    recs = report.get("recommendations", [])
    trends = report.get("trends", [])
    preds = report.get("predictions", [])

    print(f"\n--- Insights: {len(insights)} ---")
    for i, ins in enumerate(insights):
        print(f"  {i+1}. [{ins['type']}] {ins['insight'][:150]}...")

    print(f"\n--- Recommendations: {len(recs)} ---")
    for i, rec in enumerate(recs):
        print(f"  {i+1}. [P:{rec['priority']}] {rec['recommendation'][:150]}...")

    print(f"\n--- Trends: {len(trends)} | Predictions: {len(preds)} ---")

    # Write report to file for inspection
    with open("test_report.json", "w") as f:
        json.dump(report, f, indent=2, default=str)
    print("\nFull report saved to test_report.json")
else:
    print("ERROR:", resp.text[:500])
