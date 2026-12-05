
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
        raise RuntimeError("This build must be triggered by a GitHub Pull Request.")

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
            "temperature": 0.1
        }
    )

    # Extract AI response
    report = "".join(
        item["text"]
        for item in response["output"]["message"]["content"]
        if "text" in item
    )

    if not report.strip():
        raise RuntimeError("Bedrock returned an empty response.")

    # Save and print report
    REPORT_FILE.write_text(report, encoding="utf-8")

    print("\nAI REVIEW REPORT:\n")
    print(report)

    # Determine build result
    decisions = re.findall(
        r"^BUILD_DECISION:\s*(PASS|FAIL)\s*$",
        report,
        flags=re.IGNORECASE | re.MULTILINE
    )

    if len(decisions) != 1:
        raise RuntimeError("Missing or invalid build decision.")

    if decisions[0].upper() == "FAIL":
        print("\nBUILD FAILED")
        sys.exit(1)

    print("\nBUILD PASSED")
    sys.exit(0)


if __name__ == "__main__":
    try:
        main()
    except Exception as error:
        print(f"AI REVIEW ERROR: {error}")
        sys.exit(1)
