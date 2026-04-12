#!/usr/bin/env bash
set -e

echo "======================================"
echo "OpenEnv Validation Script"
echo "======================================"

if [ ! -f "inference.py" ]; then
    echo "ERROR: inference.py not found in the root directory."
    exit 1
fi

echo "Running inference on easy task..."
python inference.py --task easy_db_timeout > easy_output.txt

# Verification
if ! grep -q "\[START\] task=easy_db_timeout" easy_output.txt; then
    echo "ERROR: Missing [START] stdout format."
    cat easy_output.txt
    exit 1
fi

if ! grep -q "\[END\] task=easy_db_timeout score=" easy_output.txt; then
    echo "ERROR: Missing [END] stdout format."
    cat easy_output.txt
    exit 1
fi

score=$(grep "\[END\] task=easy_db_timeout score=" easy_output.txt | awk -F'score=' '{print $2}' | tr -d '\r')
echo "Task completed with score: $score"

# Check if score is just 0.0000 or valid
if (( $(echo "$score > 0.0" | bc -l) )); then
    echo "Score > 0. Validated."
else
    echo "Score is 0.0. The agent may not be functioning correctly, but stdout format matches!"
fi

echo "Validation passed!"
rm -f easy_output.txt
exit 0
