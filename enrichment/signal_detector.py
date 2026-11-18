"""
Backward-compatibility shim.
All logic now lives in enrichment.signal_engine.SignalEngine.
Code that imports SignalDetector or DetectedSignal continues to work unchanged.
"""
from enrichment.signal_engine import SignalEngine, DetectedSignal, SignalSummary  # noqa: F401


class SignalDetector(SignalEngine):
    """Alias kept for backward compatibility."""
    pass
