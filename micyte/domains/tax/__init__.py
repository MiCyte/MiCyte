"""A tax year: what the law says for it, as data, and a ledger added up against it.

``year``
    One year's figures, each with where it was read and how far to trust it. A figure
    with no source does not load.
``compile``
    The order of the arithmetic: each set of books to its net profit, then the one
    return they make. It holds no rate and no limit of its own.

A worksheet's working, not advice: :data:`compile.LEFT_OUT` is what it does not look at.
"""

from .compile import (
    LEFT_OUT,
    Amount,
    Books,
    Quarter,
    Return,
    compile_year,
    in_year,
    tax_on,
    usd,
    whole_dollars,
)
from .year import STATE_SAYS, TaxYear, YearRefused, load_year, read_year, years

__all__ = [
    "LEFT_OUT",
    "STATE_SAYS",
    "Amount",
    "Books",
    "Quarter",
    "Return",
    "TaxYear",
    "YearRefused",
    "compile_year",
    "in_year",
    "load_year",
    "read_year",
    "tax_on",
    "usd",
    "whole_dollars",
    "years",
]
