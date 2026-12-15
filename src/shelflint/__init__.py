"""ShelfLint — preflight checks for product catalog CSV files."""

from .checks import Issue, Report, audit, audit_file

__version__ = "0.1.1"
__all__ = ["Issue", "Report", "audit", "audit_file", "__version__"]
