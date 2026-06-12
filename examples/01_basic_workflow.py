#!/usr/bin/env python3
"""
DeepFlow Python — Example 01: Basic Workflow with ODD-min 5-field ABI

Demonstrates:
  - Contract definition
  - Workflow construction (llm → validate → seal)
  - Running against OpenAI or Claude
  - Inspecting the result (output + validation + seal_id)

Run:
    export OPENAI_API_KEY=sk-...
    PYTHONPATH=src python examples/01_basic_workflow.py

    # or with Claude:
    export ANTHROPIC_API_KEY=sk-ant-...
    PYTHONPATH=src python examples/01_basic_workflow.py --backend claude
"""

from __future__ import annotations

import argparse
import sys
import os

sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", "src"))

from deepflow import (
    Contract,
    LLMAdapter,
    OpenAIAdapter,
    ClaudeAdapter,
    Workflow,
)


def build_workflow() -> Workflow:
    """Build a simple summarization workflow with contract enforcement."""

    # ---- ODD-min field 1: contract ----
    # Define what a "good" summary looks like BEFORE the LLM runs.
    summary_contract = Contract(
        name="summary",
        schema={
            "text": "str",
            "confidence": "float",
        },
        must_not_change=["system_prompt"],
        metadata={
            "description": "A summary must be a non-empty string with a confidence score.",
            "owner": "deepflow-example",
        },
    )

    # ---- Build the workflow ----
    wf = Workflow("summarize_v1", version="1.0")
    wf.describe("Summarize input text with contract-validated output")

    # Step 1: Call the LLM
    wf.add_step(
        "call_llm",
        action="llm",
        prompt=(
            "You are a precise summarizer.\n"
            "Summarize the following text in 2-3 sentences.\n"
            "Return JSON: {\"text\": \"...\", \"confidence\": 0.0-1.0}\n\n"
            "Text:\n{{ input.text }}"
        ),
        model="gpt-4o",
        temperature=0.3,
    )

    # Step 2: Validate against the contract (ODD-min field 2: validation)
    wf.add_step(
        "validate_output",
        guard=summary_contract,
    )

    # Step 3: Seal the approved output (ODD-min field 4: seal)
    wf.add_step(
        "seal_result",
        seal=True,
    )

    return wf


def make_llm(args: argparse.Namespace) -> LLMAdapter:
    if args.backend == "claude":
        api_key = os.environ.get("ANTHROPIC_API_KEY", "")
        if not api_key:
            sys.exit("Error: set ANTHROPIC_API_KEY or pass --backend openai")
        return ClaudeAdapter(api_key=api_key)
    api_key = os.environ.get("OPENAI_API_KEY", "")
    if not api_key:
        sys.exit("Error: set OPENAI_API_KEY or pass --backend claude")
    return OpenAIAdapter(api_key=api_key)


def main() -> None:
    parser = argparse.ArgumentParser(description="DeepFlow basic workflow example")
    parser.add_argument("--backend", default="openai", choices=["openai", "claude"])
    parser.add_argument("--text", default=None, help="Text to summarize")
    args = parser.parse_args()

    wf = build_workflow()
    print(f"Workflow: {wf}")
    print(f"Steps: {len(wf.definition.steps)}")
    for s in wf.definition.steps:
        print(f"  - {s.id}: {s.action.type.value}")
    print()

    input_text = args.text or (
        "DeepFlow is an AI workflow engine built on the ODD methodology. "
        "It ensures that AI-generated artifacts are validated, evidence-recorded, "
        "sealed, and recallable. Unlike LangChain or CrewAI, which focus on execution, "
        "DeepFlow adds a governance layer: contracts, validation, evidence, seal, rollback."
    )

    print("Running workflow...")
    print(f"Input ({len(input_text)} chars): {input_text[:100]}...")
    print()

    llm = make_llm(args)
    result = wf.run({"text": input_text}, llm=llm)

    print(f"Status:   {result.instance.status.value}")
    print(f"Success:  {result.success}")
    print(f"Output:   {result.output}")
    print()

    # ODD-min 5-field ABI in action:
    print("=== ODD-min 5-field ABI ===")
    print(f"  1. contract  → registered (summary)")
    print(f"  2. validation→ checked at validate_output step")
    print(f"  3. evidence  → recorded (see WorkflowContext + AuditLogger in Phase 2)")
    print(f"  4. seal      → {result.output.get('seal_id', 'n/a (no seal store in this run)')}")
    print(f"  5. rollback  → plan available (see RollbackSpec)")
    print()


if __name__ == "__main__":
    main()
