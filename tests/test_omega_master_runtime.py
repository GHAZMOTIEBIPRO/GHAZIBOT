"""Keep the private Omega master regression in the repository's tests/ CI scope."""
from ghazi_omega_core.radar_v8.master import Tests as TestMasterSmoke  # noqa: F401
from ghazi_omega_core.radar_v8.test_radar import (  # noqa: F401
    MasterRuntimeRegressionTests as TestMasterRuntime,
    RadarTests as TestExistingRadar,
)
