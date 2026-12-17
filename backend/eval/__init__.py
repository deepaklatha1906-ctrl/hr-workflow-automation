"""Offline evaluation harness for the HR workflow project.

The package is deliberately dependency-free beyond the application itself:
scenario data lives in ``eval/scenarios/*.jsonl``, metrics are plain Python and
the judge is deterministic so results are reproducible without an API key.
"""
