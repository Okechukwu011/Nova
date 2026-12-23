"""Platform helpers with Windows implementations and Linux test doubles."""

from nova.platform.detect import is_windows
from nova.platform.system import SystemController, get_system_controller

__all__ = ["SystemController", "get_system_controller", "is_windows"]
