#!/usr/bin/env python3
"""Seed 10 diverse synthetic Dhaka water issue complaints across all 8 DMAs.

Posts each issue to POST /api/v1/reports (as User_Muntasirul) with exact Dhaka
coordinates, DMA assignment, landmark, language, and channel so all 10 appear
immediately on the Controller Panel Geo DMA Map and Live Citizen Complaints Feed.
"""
from __future__ import annotations

import argparse
import json
import urllib.request
from typing import Any

SYNTHETIC_ISSUES: list[dict[str, Any]] = [
    {
        "dma_id_hint": "DMA-MDP-007",
        "landmark": "Mirpur-10 Circle Block A",
        "lat": 23.8069,
        "lon": 90.3688,
        "channel": "app",
        "text": "মিরপুর-১০ গোলচত্বর ব্লক এ রোডে মেইন পাইপ ফেটে পরিষ্কার পানি নষ্ট হচ্ছে",
    },
    {
        "dma_id_hint": "DMA-MDP-019",
        "landmark": "Mirpur-12 Pallabi Bus Stand",
        "lat": 23.8225,
        "lon": 90.3572,
        "channel": "app",
        "text": "Mirpur-12 Pallabi bus stand er pashe main pipe fete clean pani ber hocche",
    },
    {
        "dma_id_hint": "DMA-GUL-014",
        "landmark": "Mohammadpur Beribadh Road",
        "lat": 23.7568,
        "lon": 90.3694,
        "channel": "call_center",
        "text": "মোহাম্মদপুর বেড়িবাঁধ রোডে সকাল থেকে পানির চাপ খুব কম, দোতলায় পানি উঠছে না",
    },
    {
        "dma_id_hint": "DMA-DHN-003",
        "landmark": "Dhanmondi Road 27 West",
        "lat": 23.7465,
        "lon": 90.3829,
        "channel": "app",
        "text": "Complete water outage on Dhanmondi Road 27 West since early morning, taps completely dry",
    },
    {
        "dma_id_hint": "DMA-JTR-002",
        "landmark": "Jatrabari Kadamtali Crossing",
        "lat": 23.7106,
        "lon": 90.4436,
        "channel": "social",
        "text": "বৃষ্টির পর যাত্রাবাড়ী কদমতলী মোড়ে ড্রেন বন্ধ হয়ে হাঁটু সমান জলাবদ্ধতা হয়েছে",
    },
    {
        "dma_id_hint": "DMA-UTT-011",
        "landmark": "Uttara Sector 7 Lake Drive",
        "lat": 23.8752,
        "lon": 90.3990,
        "channel": "ward_booth",
        "text": "Uttara Sector 7 lake drive e shokal theke bashay kono pani nei, line dry",
    },
    {
        "dma_id_hint": "DMA-BRD-005",
        "landmark": "Johnson Road Court Area",
        "lat": 23.7244,
        "lon": 90.4117,
        "channel": "call_center",
        "text": "Underground WASA distribution pipe burst near Johnson Road Court Area, clean water spraying",
    },
    {
        "dma_id_hint": "DMA-MOT-012",
        "landmark": "Motijheel Shapla Square",
        "lat": 23.7312,
        "lon": 90.4180,
        "channel": "app",
        "text": "Motijheel Shapla Square office building e panir chap khub kom, shower e matro trickle",
    },
    {
        "dma_id_hint": "DMA-GUL-014",
        "landmark": "Mohammadpur Bosila Link",
        "lat": 23.7538,
        "lon": 90.3648,
        "channel": "social",
        "text": "Heavy stormwater drain blockage causing street waterlogging near Mohammadpur Bosila Link",
    },
    {
        "dma_id_hint": "DMA-DHN-003",
        "landmark": "Dhanmondi Jigatola Lane",
        "lat": 23.7428,
        "lon": 90.3788,
        "channel": "ward_booth",
        "text": "ধানমন্ডি জিগাতলা গলিতে দুপুর থেকে পানির চাপ অনেক কমে গেছে, মোটর ছাড়া পানি ওঠে না",
    },
]


def main() -> None:
    parser = argparse.ArgumentParser(description="Seed 10 diverse synthetic Dhaka water issues")
    parser.add_argument("--base-url", default="http://127.0.0.1:8000")
    parser.add_argument("--actor", default="User_Muntasirul")
    args = parser.parse_args()

    url = f"{args.base_url.rstrip('/')}/api/v1/reports"
    created = []
    for idx, issue in enumerate(SYNTHETIC_ISSUES, start=1):
        req = urllib.request.Request(
            url,
            data=json.dumps(issue).encode("utf-8"),
            headers={
                "Content-Type": "application/json",
                "X-Operator": args.actor,
            },
            method="POST",
        )
        with urllib.request.urlopen(req, timeout=15) as resp:
            body = json.loads(resp.read().decode("utf-8"))
        created.append(body)
        print(
            f"[{idx:02d}/10] {body['report_id']} | {body['nlp']['location']['resolved_dma_id']} "
            f"| {', '.join(body['nlp']['intents'])} | {body['nlp']['detected_language']} "
            f"| ({issue['lat']}, {issue['lon']}) | {issue['landmark']}"
        )

    print(f"\nSeeded {len(created)} synthetic issues into {args.base_url} (SQLite DB + Geo Map live).")


if __name__ == "__main__":
    main()
