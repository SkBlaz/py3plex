"""NumPy array contracts without an implicit, unbounded dtype parameter."""

from typing import TYPE_CHECKING, Union

import numpy as np
import scipy.sparse as sp

RealScalar = Union[
    np.int8, np.int16, np.int32, np.int64,
    np.uint8, np.uint16, np.uint32, np.uint64,
    np.float16, np.float32, np.float64, np.longdouble,
]
InexactScalar = Union[
    np.float16, np.float32, np.float64, np.longdouble,
    np.complex64, np.complex128, np.clongdouble,
]
Score = Union[float, RealScalar]
NumericScalar = Union[RealScalar, np.bool_, InexactScalar]

if TYPE_CHECKING:
    from numpy.typing import NDArray

    FloatArray = NDArray[np.float64]
    Float32Array = NDArray[np.float32]
    LabelArray = NDArray[np.int32]
    IntArray = NDArray[np.int_]
    BoolArray = NDArray[np.bool_]
    ObjectArray = NDArray[np.object_]
    RealArray = Union[
        NDArray[np.int8], NDArray[np.int16], NDArray[np.int32], NDArray[np.int64],
        NDArray[np.uint8], NDArray[np.uint16], NDArray[np.uint32], NDArray[np.uint64],
        NDArray[np.float16], NDArray[np.float32], NDArray[np.float64], NDArray[np.longdouble],
    ]
    InexactArray = Union[
        NDArray[np.float16], NDArray[np.float32], NDArray[np.float64], NDArray[np.longdouble],
        NDArray[np.complex64], NDArray[np.complex128], NDArray[np.clongdouble],
    ]
    NumericArray = Union[RealArray, BoolArray, InexactArray]
    SparseMatrix = sp.spmatrix[NumericScalar]
else:
    FloatArray = np.ndarray
    Float32Array = np.ndarray
    LabelArray = np.ndarray
    IntArray = np.ndarray
    BoolArray = np.ndarray
    ObjectArray = np.ndarray
    RealArray = np.ndarray
    InexactArray = np.ndarray
    NumericArray = np.ndarray
    SparseMatrix = sp.spmatrix
