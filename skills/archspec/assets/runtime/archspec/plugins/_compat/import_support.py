"""Compatibility alias for the former flat module."""
from importlib import import_module
import sys

sys.modules[__name__] = import_module("archspec.plugins.common.import_support")
