#!/bin/bash
# UserPromptSubmit hook for the Lessons loop (CLAUDE.md). When Ishar's message reads like a
# correction, add a short reminder to Claude's context so the lesson gets written without being
# asked. Silent otherwise; never blocks the prompt; never fails the turn.
prompt=$(/usr/bin/jq -r '.prompt // empty' 2>/dev/null) || exit 0
[ -z "$prompt" ] && exit 0

# Phrases that usually mean "you got something wrong". Case-insensitive, whole words where it matters.
pattern="(^|[^a-z])(no[,.!]|nope|wrong|incorrect|mistake|that'?s not|thats not|not what i|isn'?t what i|you broke|broke it|undo|revert|roll ?back|why did you|why didn'?t you|you should(n'?t)? have|should(n'?t)? have|don'?t do|stop doing|i said|i told you|again\?|still (broken|wrong|failing))"
if printf '%s' "$prompt" | /usr/bin/grep -Eiq "$pattern"; then
  cat <<'EOF'
Lessons loop: this message may be a correction. If it is, fix the problem first, then append one line to LESSONS.md (`- YYYY-MM-DD · area · rule (why: …)`) following "Lessons loop" in CLAUDE.md, without asking, and tell Ishar in one sentence what you added. If it isn't a correction, ignore this note.
EOF
fi
exit 0
