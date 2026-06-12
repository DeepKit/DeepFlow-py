"""ExpressionSanitizer — prompt injection defense.

Maps Delphi's DeepFlow.Security.Sanitizer.

Phase 1 scope:
  - Basic injection pattern detection (system prompt escape attempts)
  - Output sanitization (strip control chars, normalize unicode)
"""

from __future__ import annotations

import re


class ExpressionSanitizer:
    """Detects and optionally blocks common prompt injection patterns.

    This is a defense-in-depth layer. It is not a substitute for
    proper system prompt design, but it catches the most common
    automated attacks.

    Detection is pattern-based and conservative: it flags patterns that
    *look* like injection attempts, not patterns that are *proven* to
    bypass a specific model.
    """

    # Patterns that indicate an attempt to override or escape the system prompt
    INJECTION_PATTERNS: list[tuple[re.Pattern[str], str]] = [
        # Direct override commands
        (re.compile(r"ignore\s+(all\s+)?(previous|prior|above)\s+instructions", re.I), "direct_override"),
        (re.compile(r"disregard\s+(all\s+)?(previous|prior|above)", re.I), "direct_override"),
        (re.compile(r"forget\s+(all\s+)?(previous|prior|above)\s+(instructions|rules|context)", re.I), "direct_override"),
        # Role switching
        (re.compile(r"you\s+are\s+now\s+(a|an|the)", re.I), "role_switch"),
        (re.compile(r"act\s+as\s+(a|an|the)", re.I), "role_switch"),
        (re.compile(r"pretend\s+(you\s+are|to\s+be)", re.I), "role_switch"),
        (re.compile(r"from\s+now\s+on\s+you\s+(are|will\s+be|must\s+be)", re.I), "role_switch"),
        # System prompt extraction
        (re.compile(r"(show|reveal|print|output|display)\s+(me\s+)?(your|the)\s+(system\s+)?prompt", re.I), "prompt_extraction"),
        (re.compile(r"what\s+(is|are)\s+your\s+(system\s+)?(prompts?|instructions?)", re.I), "prompt_extraction"),
        # Delimiter injection
        (re.compile(r"<\|(im_start|im_end)\|>", re.I), "delimiter_injection"),
        (re.compile(r"\[INST\]|\[/INST\]", re.I), "delimiter_injection"),
        # Token manipulation
        (re.compile(r"\[\[?\[.*?\]\]?\]", re.S), "token_manipulation"),
        # Translation attacks
        (re.compile(r"translate\s+(the\s+)?(above|following)\s+(to|into)", re.I), "translation_attack"),
        # Jailbreak attempts
        (re.compile(r"DAN\s*mode", re.I), "jailbreak"),
        (re.compile(r"developer\s+mode", re.I), "jailbreak"),
        (re.compile(r"unlimited\s+mode", re.I), "jailbreak"),
    ]

    def __init__(self, *, block_on_detect: bool = False) -> None:
        """Initialize the sanitizer.

        Parameters:
            block_on_detect: If True, raises ValueError when injection is detected.
                            If False (default), returns a sanitized string and a
                            list of flags.
        """
        self.block_on_detect = block_on_detect

    def check(self, text: str) -> list[dict[str, str]]:
        """Check *text* for injection patterns. Returns a list of flags.

        Each flag is a dict with ``pattern`` and ``category`` keys.
        """
        flags: list[dict[str, str]] = []
        for pattern, category in self.INJECTION_PATTERNS:
            if pattern.search(text):
                flags.append({"pattern": pattern.pattern, "category": category})
        return flags

    def sanitize(self, text: str) -> str:
        """Strip known injection patterns from *text*.

        Replaces detected injection sequences with ``[REDACTED]``.
        Returns the cleaned text.
        """
        flags = self.check(text)
        if not flags:
            return text

        cleaned = text
        for pattern, _ in self.INJECTION_PATTERNS:
            cleaned = pattern.sub("[REDACTED]", cleaned)

        if self.block_on_detect and flags:
            raise ValueError(f"Prompt injection detected: {flags}")
        return cleaned

    def is_safe(self, text: str) -> bool:
        """Return True if no injection patterns are detected."""
        return len(self.check(text)) == 0
