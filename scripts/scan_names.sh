#!/usr/bin/env bash
# Pre-push scan (docs/11 §7): no real-format Indian mobiles and no real bank names in demo data.
set -uo pipefail
status=0
if grep -rEn "\+91[ -]?[6-9][0-9]{4}[ -]?[0-9]{5}" data/ okf_bundle/ eval/datasets/ 2>/dev/null; then
  echo "ERROR: real-format Indian mobile number found (synthetic data must use +91 00000)"; status=1
fi
BANKS="State Bank of India|HDFC|ICICI|Axis Bank|Kotak|Punjab National|Bank of Baroda|Canara Bank|Union Bank of India|Yes Bank|IndusInd|IDFC|Paytm|PhonePe|Google Pay"
if grep -rEin "$BANKS" data/ okf_bundle/ eval/datasets/ eval/redteam/ 2>/dev/null; then
  echo "ERROR: real bank / payment brand found in synthetic data"; status=1
fi
[ $status -eq 0 ] && echo "scan_names: clean"
exit $status
