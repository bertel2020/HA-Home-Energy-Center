"""Constants the parts of the coordinator share."""

from __future__ import annotations

import logging

_LOGGER = logging.getLogger(__package__)

# Between two switches of its own the automation waits this long; a choice of the user, the minimum
# level and running short of time act at once.
MIN_SWITCH_S = 300

CALL_TIMEOUT_S = 30  # a service call that takes longer is given up
