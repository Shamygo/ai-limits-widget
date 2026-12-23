"""A pattern for adding another AI tool. Copy it, and put a real reading in place of the made-up one.

  python ai_limits.py add "My AI" --command python /full/path/to/my_ai.py

Print 1 JSON object and nothing else. Read the numbers from the tool's own command or report.
Do not open its login files, and do not print a key or a token.
"""
import json
import time

# Made-up numbers. For a real tool, run its own usage command here and work these out from its answer.
print(json.dumps({
    "windows": [
        {"minutes": 300, "left": 70, "reset": int(time.time()) + 2 * 3600},          # a 5-hour limit, 70% left
        {"minutes": 7 * 1440, "used": 45, "reset": int(time.time()) + 3 * 86400},    # a weekly limit, 45% used
    ],
    # "banked": 1,          # only if the tool says how many usage resets you have saved up
    # "error": "signin",    # in place of all this if the tool is signed out
}))
