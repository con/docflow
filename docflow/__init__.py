"""docflow - Scholarly document workflow automation with bibliography management."""

__version__ = "0.1.0"
__author__ = "Yaroslav O. Halchenko"
__email__ = "debian@onerussian.com"

# Convenience imports for common operations
from docflow.config import load_config

__all__ = [
    "__version__",
    "load_config",
]
