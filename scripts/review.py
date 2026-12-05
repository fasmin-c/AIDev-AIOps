
import os
import re
import subprocess
import sys
from pathlib import Path

import boto3

# Project paths
ROOT = Path(__file__).resolve().parent.parent

REVIEW_FILE = ROOT / "prompts" / "review.md"
CHECKLIST_FILE = ROOT / "prompts" / "well-architected-checklist.md"
INFRA_FILE = ROOT / "infrastructure" / "main.yaml"
APP_FILE = ROOT / "app" / "server.js"
REPORT_FILE = ROOT / "review-report.md"

# AWS configuration
AWS_REGION = os.getenv("AWS_REGION", "us-east-1")
MODEL_ID = os.getenv("BEDROCK_MODEL_ID", "amazon.nova-lite-v1:0")


def read_file(path):
    if not path.exists():
        raise FileNotFoundError(f"File not found: {path}")

    return path.read_text(encoding="utf-8")


def get_pr_diff():
    base_ref = os.getenv("CODEBUILD_WEBHOOK_BASE_REF")

    if not base_ref or not base_ref.startswith("refs/heads/"):
        raise RuntimeError(
            "This build must be triggered by a GitHub Pull Request."
        )

    base_branch = base_ref.replace("refs/heads/", "")

    subprocess.run(
        ["git", "fetch", "origin", base_ref],
        cwd=ROOT,
        check=True
    )

    result = subprocess.run(
        ["git", "diff", f"origin/{base_branch}...HEAD"],
        cwd=ROOT,
        capture_output=True,
        text=True,
        check=True
    )

    if not result.stdout.strip():
        raise RuntimeError("No Pull Request changes found.")

    if len(result.stdout) > 50000:
        raise RuntimeError("PR diff is too large for this review.")

    return result.stdout


def extract_build_decision(report):
    """
    Extract exactly one PASS or FAIL decision.
    Allows basic Markdown formatting around the decision.
    """

    decisions = []

    for line in report.splitlines():

        cleaned_line = re.sub(
            r"^[\s>*#`*_]+|[\s`*_]+$",
            "",
            line
        ).strip()

        match = re.fullmatch(
            r"BUILD[\s_-]*DECISION\s*:\s*(PASS|FAIL)",
            cleaned_line,
            flags=re.IGNORECASE
        )

        if match:
            decisions.append(match.group(1).upper())

    if len(decisions) != 1:
        raise RuntimeError(
            "Missing or invalid build decision. "
            "Bedrock must return exactly one BUILD_DECISION: PASS or FAIL."
        )

    return decisions[0]


def main():

    print("Starting AI Coding Agent...")

    # Read review instructions and checklist
    review = read_file(REVIEW_FILE)
    checklist = read_file(CHECKLIST_FILE)

    # Read project reference files
    infrastructure = read_file(INFRA_FILE)
    application = read_file(APP_FILE)

    # Get actual GitHub Pull Request changes
    diff = get_pr_diff()

    # Build the message sent to Bedrock
    prompt = f"""
{review}

AWS WELL-ARCHITECTED CHECKLIST:
{checklist}

EXPECTED INFRASTRUCTURE:
{infrastructure}

APPLICATION REFERENCE:
{application}

ACTUAL GITHUB PULL REQUEST DIFF:
{diff}

MANDATORY FINAL OUTPUT INSTRUCTION:

Complete the code review and provide your findings.

You MUST finish your response with exactly ONE of these lines:

BUILD_DECISION: PASS

BUILD_DECISION: FAIL

Decision rules:
- PASS if there are no CRITICAL findings.
- FAIL if there is at least one CRITICAL finding.
- Do not omit the decision.
- Do not put the decision inside a Markdown code block.
- Do not add bold formatting or other characters to the decision line.
- Do not write anything after the decision line.
- Do not return both decisions.
"""

    print("Connecting to Amazon Bedrock...")

    bedrock = boto3.client(
        "bedrock-runtime",
        region_name=AWS_REGION
    )

    response = bedrock.converse(
        modelId=MODEL_ID,
        messages=[
            {
                "role": "user",
                "content": [{"text": prompt}]
            }
        ],
        inferenceConfig={
            "maxTokens": 4000,
            "temperature": 0
        }
    )

    # Extract AI response
    report = "".join(
        item["text"]
        for item in response["output"]["message"]["content"]
        if "text" in item
    ).strip()

    if not report:
        raise RuntimeError("Bedrock returned an empty response.")

    print("\nAI REVIEW REPORT:\n")
    print(report)

    # Determine build result
    decision = extract_build_decision(report)

    # Save report with a standardized decision line
    report = report.rstrip() + "\n\nBUILD_DECISION: " + decision + "\n"

    REPORT_FILE.write_text(report, encoding="utf-8")

    print("\nBuild decision:", decision)
    print("Review report saved:", REPORT_FILE)

    if decision == "FAIL":
        print("\nBUILD FAILED: Critical findings detected.")
        sys.exit(1)

    print("\nBUILD PASSED: No critical findings detected.")
    sys.exit(0)


if __name__ == "__main__":
    try:
        main()
    except Exception as error:
        print(f"AI REVIEW ERROR: {error}")
        sys.exit(1)
