"""
Helper functions.

@author: anze.vavpetic@ijs.si
"""

from math import sqrt
from typing import Sequence

from .settings import HEDWIG, W3C
from .example import PredicateLabel
from py3plex._numeric_types import Score


def avg(x: Sequence[Score]) -> Score:
    n = float(len(x))
    if n:
        return sum(x) / n
    else:
        return 0


def std(x: Sequence[Score]) -> float:
    n = float(len(x))
    if n:
        return sqrt((sum(i * i for i in x) - sum(x) ** 2 / n) / n)
    else:
        return 0


def user_defined(uri: PredicateLabel) -> bool:
    """
    Is this resource user defined?
    """
    return (
        not uri.startswith(W3C)
        and not uri.startswith(HEDWIG)
        and not anonymous_uri(uri)
    )


def anonymous_uri(uri: PredicateLabel) -> bool:
    return not uri.startswith("http")
