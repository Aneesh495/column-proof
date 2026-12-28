# Offline native query kit

This source archive contains the C++ engine and independently implemented
threshold checker, their scalar Python oracle, and the frozen query campaigns.
It requires a C++20 compiler, Make, and Python 3.12. No browser, external
service, or downloaded data is required.

From the extracted directory:

```sh
make build/columnproof build/columnproof-check
make query-receipt MOVES=7663722372177157133642212515 RECEIPT=build/receipt.json
make verify-query-receipt RECEIPT=build/receipt.json
make explain-query-receipt RECEIPT=build/receipt.json
python3 tools/query_campaign.py collect build/ladder.json --profile ladder
python3 tools/query_campaign.py verify build/ladder.json
make root-campaign PROFILE=full
make verify-root-campaign
```

Verify the provided source-manifest.json: each member's SHA-256 is independent
of the archive metadata. Repack with `python3 tools/package_query_kit.py pack
out.tar.gz` and compare the bytes. A replay checks the actual root/move
threshold claims; a hash alone proves no game result. The root campaign
checks 10,240 distinct sampled legal positions, not a universal strong solve.
An arbitrary-query receipt may remain inconclusive when either budget expires.

The browser product and public release package are separate from this
offline source kit.
