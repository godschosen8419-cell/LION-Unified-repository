"""Shared test configuration for BERGAN's fail-closed owner gate."""
import os

# Tests exercise protected routes with a deliberately non-production fixture key.
os.environ.setdefault("LION_OWNER_ACCESS_KEY", "test-owner-access-key-32-chars-minimum")
