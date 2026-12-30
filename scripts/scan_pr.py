#!/usr/bin/env python3
"""Scan the lines a pull request ADDS with an Amazon Bedrock guardrail (ApplyGuardrail).

Usage:
    git diff origin/<base>...HEAD | python3 scan_pr.py \
        --guardrail-id 590ylix91fd3 --guardrail-version 1 [--source OUTPUT] [--region us-east-1]

Exit codes: 0 clean, 1 the guardrail intervened, 2 error (fails closed).
Uses the AWS CLI (already on GitHub-hosted Ubuntu runners), so no pip install is needed.
Only the type or name of a match is printed, never the matched text, so secrets are not echoed to the log.
"""
import argparse
import json
import os
import re
import subprocess
import sys
import tempfile

MAX_CHARS = 8000  # conservative chunk size; the real ApplyGuardrail request limit was not verified
HUNK = re.compile(r"^@@ -\d+(?:,\d+)? \+(\d+)(?:,\d+)? @@")


def added_lines(diff_text):
    """Yield (file, line_number, text) for every added line."""
    path, line_no = None, 0
    for raw in diff_text.splitlines():
        if raw.startswith("+++ "):
            path = raw[4:].strip()
            path = path[2:] if path.startswith("b/") else path
            continue
        if raw.startswith("--- ") or raw.startswith("diff --git"):
            continue
        m = HUNK.match(raw)
        if m:
            line_no = int(m.group(1))
            continue
        if raw.startswith("+"):
            yield path, line_no, raw[1:]
            line_no += 1
        elif raw.startswith(" "):
            line_no += 1
        # lines starting with "-" do not exist in the new file


def chunks(diff_text, max_chars=MAX_CHARS):
    """Group added lines per file into chunks of at most max_chars. Yields (file, first_line, text)."""
    cur_file, first, buf, size = None, 0, [], 0

    def flush():
        return (cur_file, first, "\n".join(buf)) if buf else None

    for path, no, text in added_lines(diff_text):
        # split a very long single line so one chunk never exceeds max_chars
        pieces = [text[i:i + max_chars] for i in range(0, len(text), max_chars)] or [""]
        for piece in pieces:
            if path != cur_file or size + len(piece) + 1 > max_chars:
                out = flush()
                if out:
                    yield out
                cur_file, first, buf, size = path, no, [], 0
            buf.append(piece)
            size += len(piece) + 1
    out = flush()
    if out:
        yield out


def apply_guardrail(text, gid, version, source, region):
    """Call ApplyGuardrail through the AWS CLI and return the parsed response."""
    with tempfile.NamedTemporaryFile("w", suffix=".json", delete=False, encoding="utf-8") as f:
        json.dump([{"text": {"text": text}}], f)
        content_path = f.name
    try:
        cmd = ["aws", "bedrock-runtime", "apply-guardrail",
               "--guardrail-identifier", gid, "--guardrail-version", version,
               "--source", source, "--region", region, "--output", "json",
               "--content", "file://" + content_path.replace("\\", "/")]
        res = subprocess.run(cmd, capture_output=True, text=True)
        if res.returncode != 0:
            raise RuntimeError("aws apply-guardrail failed: " + res.stderr.strip()[:500])
        return json.loads(res.stdout)
    finally:
        os.unlink(content_path)


def reasons(resp):
    """Names of what fired, without the matched values."""
    found = []
    for a in resp.get("assessments", []):
        sip = a.get("sensitiveInformationPolicy", {})
        found += [e.get("type", "PII") for e in sip.get("piiEntities", [])]
        found += ["regex:" + r.get("name", "?") for r in sip.get("regexes", [])]
        if a.get("contentPolicy", {}).get("filters"):
            found.append("content-filter")
        if a.get("topicPolicy", {}).get("topics"):
            found.append("denied-topic")
        if a.get("wordPolicy"):
            found.append("word-filter")
    return sorted(set(found)) or ["unspecified"]


def main(argv=None, apply=apply_guardrail, stdin=None):
    ap = argparse.ArgumentParser()
    ap.add_argument("--guardrail-id", required=True)
    ap.add_argument("--guardrail-version", required=True)
    ap.add_argument("--source", default="OUTPUT", choices=["INPUT", "OUTPUT"])
    ap.add_argument("--region", default="us-east-1")
    args = ap.parse_args(argv)

    diff_text = (stdin or sys.stdin).read()
    n_chunks, bad = 0, []
    try:
        for path, first, text in chunks(diff_text):
            n_chunks += 1
            resp = apply(text, args.guardrail_id, args.guardrail_version, args.source, args.region)
            if resp.get("action") == "GUARDRAIL_INTERVENED":
                bad.append((path, first, reasons(resp)))
    except Exception as e:  # fail closed
        print("ERROR: " + str(e), file=sys.stderr)
        return 2

    if not n_chunks:
        print("No added lines to scan.")
        return 0
    if bad:
        print("Guardrail intervened on %d of %d chunk(s):" % (len(bad), n_chunks))
        for path, first, why in bad:
            print("  %s (chunk starting at line %s): %s" % (path, first, ", ".join(why)))
        return 1
    print("Guardrail scan clean: %d chunk(s) checked." % n_chunks)
    return 0


if __name__ == "__main__":
    sys.exit(main())
