"""Follow an URL's redirect chain hop by hop and explain redirect loops."""

from redirect_trace.diagnose import Finding, diagnose
from redirect_trace.trace import Hop, Trace, trace

__all__ = ["Finding", "Hop", "Trace", "diagnose", "trace"]
__version__ = "0.1.0"
