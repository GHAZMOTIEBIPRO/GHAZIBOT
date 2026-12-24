"""Run synthetic bridge regressions in the repository's normal pytest suite."""
from scripts.future_engine_bridge import BridgeTests as TestFutureEngineBridge

__all__ = ["TestFutureEngineBridge"]
