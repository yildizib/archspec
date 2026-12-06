"""Compatibility namespace for the former SQL DDL helper package."""
from importlib import import_module
import sys

for _name in ("dialects", "lexer", "parser", "migration", "schema", "renderer"):
    _module = import_module("archspec.plugins.sql_ddl_import." + _name)
    globals()[_name] = _module
    sys.modules[__name__ + "." + _name] = _module
