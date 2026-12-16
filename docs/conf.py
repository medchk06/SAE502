# Configuration Sphinx – documentation SAÉ 5.02
# Construction : sphinx-build -b html docs docs/_build/html
project = "SAÉ 5.02 – FreeRADIUS supervisé"
author = "Mohammed-Islam Choukri"
copyright = "2026, Mohammed-Islam Choukri – IUT de Roanne"
release = "1.0"
language = "fr"

extensions = ["myst_parser"]
myst_enable_extensions = ["colon_fence", "deflist"]
myst_heading_anchors = 3
source_suffix = {".md": "markdown"}
exclude_patterns = ["_build", "*.pdf"]

try:
    import sphinx_rtd_theme  # noqa: F401
    html_theme = "sphinx_rtd_theme"
except ImportError:
    html_theme = "alabaster"
html_title = "SAÉ 5.02 – Documentation"
