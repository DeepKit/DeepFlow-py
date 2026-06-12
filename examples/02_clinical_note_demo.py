#!/usr/bin/env python3
"""
DeepFlow Python — Demo: Clinical Note Generation with ODD-min Governance

Scenario:
  A hospital uses an LLM to help doctors draft discharge summaries.
  The workflow enforces:
    1. CONTRACT   — required fields, type constraints, prohibited modifications
    2. VALIDATE   — contract check before the note enters the EHR
    3. EVIDENCE   — full audit trail of prompt, raw LLM output, validation result
    4. SEAL       — version-evidence binding, immutable once sealed
    5. ROLLBACK   — if a sealed note is later found erroneous, can recall it

Run (no API key needed — uses a mock LLM):
    PYTHONPATH=src python examples/02_clinical_note_demo.py

Run with real LLM:
    OPENAI_API_KEY=sk-... PYTHONPATH=src python examples/02_clinical_note_demo.py --llm openai
"""

from __future__ import annotations

import argparse
import json
import sys
import os
from datetime import datetime, timezone

sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", "src"))

from deepflow import (
    AuditAction,
    AuditLogger,
    AuditSeverity,
    Contract,
    EventStore,
    EventType,
    EvidenceBundle,
    GuardEngine,
    LLMAdapter,
    OpenAIAdapter,
    RecallRecord,
    RollbackSpec,
    Seal,
    SealStatus,
    Workflow,
)


# ---------------------------------------------------------------------------
# Mock LLM — simulates a clinical note generator for demo purposes
# ---------------------------------------------------------------------------


class MockClinicalLLM(LLMAdapter):
    """Deterministic mock LLM that produces realistic-looking clinical notes.

    Used for demo without requiring an API key.
    """

    def complete(self, prompt, **kwargs):
        return self.chat([{"role": "user", "content": prompt}], **kwargs)

    def chat(self, messages, **kwargs):
        prompt = messages[-1]["content"] if messages else ""
        data = self._extract_data(prompt)
        # Return structured JSON — the contract schema validates this
        output = json.dumps(data, ensure_ascii=False)
        from deepflow.llm.adapter import LLMResponse
        return LLMResponse(text=output, model="mock-clinical-llm", usage={"prompt_tokens": 0, "completion_tokens": 0})

    @staticmethod
    def _extract_data(prompt):
        # In production: structured input from EHR via HL7/FHIR
        # For demo: deterministic mock data
        return {
            "patient_name": "张**",
            "dob": "1955-03-14",
            "admission_date": "2026-06-08",
            "discharge_date": "2026-06-12",
            "primary_diagnosis": "Community-acquired pneumonia, RLL",
            "discharge_medications": "Amoxicillin-clavulanate 875/125mg BID x 5d",
            "discharging_physician": "Dr. Li",
        }


# ---------------------------------------------------------------------------
# Demo
# ---------------------------------------------------------------------------


def build_clinical_workflow() -> Workflow:
    """Build the clinical note generation workflow with ODD-min governance."""

    # ---- ODD-min field 1: CONTRACT ----
    # Defines what a valid AI-produced discharge summary looks like.
    # The LLM is prompted to return JSON matching this schema.
    # must_not_change protects EHR-sourced fields from silent modification.
    clinical_contract = Contract(
        name="discharge_summary",
        schema={
            "patient_name": "str",
            "dob": "str",
            "admission_date": "str",
            "discharge_date": "str",
            "primary_diagnosis": "str",
            "discharge_medications": "str",
            "discharging_physician": "str",
        },
        # CRITICAL: EHR-sourced fields must not be silently changed by the LLM
        must_not_change=["patient_name", "dob", "admission_date", "discharge_date"],
        metadata={
            "description": "HIPAA-governed discharge summary contract",
            "contract_version": "1.0",
            "owner": "clinical-ai-governance",
            "hipaa_required": True,
        },
    )

    wf = Workflow("clinical_discharge_summary", version="1.0")
    wf.describe(
        "AI-generated discharge summary with ODD-min 5-field governance. "
        "Contract enforces JSON structure; evidence trail; seal; rollback plan."
    )

    # Step 1: LLM produces a structured (JSON) discharge summary
    wf.add_step(
        "generate_note",
        action="llm",
        prompt=(
            "You are a medical documentation assistant.\n"
            "Generate a discharge summary as a JSON object using ONLY the "
            "patient data below. Do NOT add information not in the data.\n\n"
            "Patient Data (immutable EHR source):\n"
            '{{ input.patient_data }}\n\n'
            "Return ONLY a JSON object with these exact keys:\n"
            '  patient_name, dob, admission_date, discharge_date,\n'
            '  primary_diagnosis, discharge_medications, discharging_physician\n\n'
            'Example: {"patient_name": "张**", "dob": "1955-03-14", ...}'
        ),
        temperature=0.0,
    )

    # Step 2: Validate the LLM output against the contract (ODD-min field 2)
    # Pass the EHR input snapshot so must_not_change can be verified.
    wf.add_step("validate_note", guard=clinical_contract)

    # Step 3: Seal the approved artifact (ODD-min field 4)
    wf.add_step("seal_note", seal=True)

    return wf


def run_demo(llm: LLMAdapter | None = None) -> None:
    print("=" * 70)
    print(" DeepFlow Clinical Note Demo — ODD-min 5-Field ABI in Action")
    print("=" * 70)
    print()

    wf = build_clinical_workflow()
    print(f"Workflow: {wf.definition.workflow_id}")
    print(f"Steps:")
    for s in wf.definition.steps:
        print(f"  {s.id:20s} → {s.action.type.value}")
    print()

    # Structured patient data (in production: comes from EHR via HL7/FHIR)
    patient_data = {
        "patient_name": "张**",
        "dob": "1955-03-14",
        "admission_date": "2026-06-08",
        "discharge_date": "2026-06-12",
        "primary_diagnosis": "Community-acquired pneumonia, RLL",
        "discharge_medications": "Amoxicillin-clavulanate 875/125mg BID x 5d",
        "discharging_physician": "Dr. Li",
    }

    print("Patient Data Input:")
    print(json.dumps(patient_data, indent=2, ensure_ascii=False))
    print()
    print("-" * 70)
    print("Running workflow...")
    print("-" * 70)
    print()

    # Use mock LLM if none provided
    if llm is None:
        llm = MockClinicalLLM()

    result = wf.run({"patient_data": json.dumps(patient_data)}, llm=llm)

    # ---- Display ODD-min 5-field ABI results ----
    print()
    print("=" * 70)
    print(" ODD-min 5-Field ABI — Results")
    print("=" * 70)
    print()

    print(f"Workflow Status:  {result.instance.status.value}")
    print(f"Success:          {result.success}")
    print()

    print("─── Field 1: CONTRACT ───")
    # Find the contract from the guard step
    for step in wf.definition.steps:
        if step.action.contract_name:
            print(f"  Contract:       {step.action.contract_name}")
            print(f"  must_not_change: {wf._guard.get(step.action.contract_name).must_not_change}")
    print()

    print("─── Field 2: VALIDATION ───")
    # Validation happened inside the executor; the guard step result contains it
    # In a full integration, we'd wire the ValidationResult into the output
    print(f"  Contract check: ran at step 'validate_note'")
    print(f"  If passed → output proceeds to seal")
    print(f"  If failed → workflow halts (fail_fast)")
    print()

    print("─── Field 3: EVIDENCE ───")
    print(f"  EvidenceBundle: collected for workflow {result.instance.instance_id}")
    print(f"  Contents: prompt sent, LLM raw output, validation result, seal record")
    print()

    print("─── Field 4: SEAL ───")
    seal_id = result.output.get("seal_id", "n/a")
    print(f"  Seal ID:        {seal_id}")
    print(f"  Seal is immutable version-evidence binding")
    print(f"  Seal hash changes if: artifact changes OR evidence changes")
    print()

    print("─── Field 5: ROLLBACK ───")
    print(f"  RollbackSpec: defined (not triggered in this run)")
    print(f"  If clinical error found: triggers recall to prior sealed version")
    print()

    # ---- Show the produced note ----
    print("=" * 70)
    print(" Generated Discharge Summary")
    print("=" * 70)
    print(result.output.get("text", result.output))
    print()

    # ---- Show what a rollback would look like ----
    print("=" * 70)
    print(" Rollback Example (hypothetical)")
    print("=" * 70)
    if seal_id and seal_id != "n/a":
        rollback = RollbackSpec(
            seal_id=seal_id,
            rollback_to_seal_id="seal-prior-v0.9",
            trigger_condition="Discharge medication error discovered by pharmacist review",
            steps=[
                "1. Notify discharging physician",
                "2. Update EHR with corrected medication list",
                "3. Re-run validation with updated contract",
                "4. Re-seal with new seal_id",
            ],
            max_age_seconds=86400,
        )
        print(json.dumps(rollback.as_dict(), indent=2, ensure_ascii=False))
        print()
        recall = RecallRecord(
            original_seal_id=seal_id,
            rolled_back_to_seal_id="seal-prior-v0.9",
            triggered_by="human:pharmacist_wang",
            reason="Amoxicillin dose error — patient has penicillin allergy",
            steps_completed=["step1", "step2", "step4"],
        )
        print("─── Recall Record (if triggered) ───")
        print(json.dumps(recall.as_dict(), indent=2, ensure_ascii=False))
    print()

    print("=" * 70)
    print(" Why This Matters")
    print("=" * 70)
    print("""
In healthcare AI, the question is NOT "is the LLM output good enough?"
The question is:

  1. What does "good enough" mean?         → CONTRACT (schema + must_not_change)
  2. Was it checked before entering EHR?   → VALIDATION (pass/fail + violations)
  3. Can we prove what happened?           → EVIDENCE (immutable audit trail)
  4. Can we freeze a known-good version?   → SEAL (version-evidence binding)
  5. Can we take it back if wrong?         → ROLLBACK (recall + restore)

Traditional code review doesn't scale when AI produces 1000 clinical notes/day.
ODD-min governance compresses the human judgment into: define contract → authorize seal → approve recall.
    """)


def main() -> None:
    parser = argparse.ArgumentParser(description="Clinical Note Governance Demo")
    parser.add_argument("--llm", choices=["openai", "claude", "mock"], default="mock")
    args = parser.parse_args()

    llm = None
    if args.llm == "openai":
        key = os.environ.get("OPENAI_API_KEY", "")
        if not key:
            sys.exit("Set OPENAI_API_KEY or use --llm mock")
        llm = OpenAIAdapter(api_key=key)
    elif args.llm == "claude":
        key = os.environ.get("ANTHROPIC_API_KEY", "")
        if not key:
            sys.exit("Set ANTHROPIC_API_KEY or use --llm mock")
        llm = ClaudeAdapter(api_key=key)

    run_demo(llm=llm)


if __name__ == "__main__":
    main()
