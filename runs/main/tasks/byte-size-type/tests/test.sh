#!/bin/bash
# Harbor verifier entrypoint: reward is written to /logs/verifier/reward.txt by verify.py
set -u
mkdir -p /logs/verifier
cd /app
python /tests/verify.py
if [ ! -f /logs/verifier/reward.txt ]; then echo 0 > /logs/verifier/reward.txt; fi
