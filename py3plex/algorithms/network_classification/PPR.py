# set of routines for validation of the PPR-based classification

from __future__ import annotations

from typing import Any, Optional, Sequence

import time

import numpy as np

# evaluate_oracle_F1 from benchmark_classification is only used in commented code
# from py3plex.algorithms.general.benchmark_classification import evaluate_oracle_F1
import pandas as pd
from sklearn.metrics import f1_score
from sklearn.model_selection import StratifiedShuffleSplit
from sklearn.svm import SVC

from py3plex.algorithms.node_ranking import run_PPR


def construct_PPR_matrix(
    graph_matrix: Any,
    parallel: bool = False,
) -> np.ndarray:
    """
    PPR matrix is the matrix of features used for classification --- this is the spatially intense version of the classifier
    """

    # initialize the vectors
    graph_matrix = graph_matrix
    n = graph_matrix.shape[1]
    vectors = np.zeros((n, n))
    results = run_PPR(graph_matrix, parallel=parallel)

    # get the results in batches
    for result in results:
        if result is not None:

            # individual batches
            if isinstance(result, list):
                for ppr in result:
                    vectors[ppr[0], :] = ppr[1]
            else:
                ppr = result
                vectors[ppr[0], :] = ppr[1]

    return vectors


def construct_PPR_matrix_targets(
    graph_matrix: Any,
    targets: Sequence[Any],
    parallel: bool = False,
) -> np.ndarray:

    n = graph_matrix.shape[1]
    vectors = np.empty((len(targets), n))
    tar_map = dict(zip(targets, range(len(targets))))
    results = run_PPR(graph_matrix, targets=targets, parallel=parallel)
    for result in results:
        vectors[tar_map[result[0]], :] = vectors[1]

    return vectors
    # deal with that now..


def validate_ppr(
    core_network: Any,
    labels: np.ndarray,
    dataset_name: str = "test",
    repetitions: int = 5,
    random_seed: int = 123,
    multiclass_classifier: Optional[Any] = None,
    target_nodes: Optional[Sequence[Any]] = None,
    parallel: bool = False,
) -> pd.DataFrame:
    """
    The main validation class --- use this to obtain CV results!
    """

    if multiclass_classifier is None:
        multiclass_classifier = SVC(kernel="linear", C=1, probability=True)

    rows = []
    for _k in range(repetitions):

        # this is relevant for supra-adjacency-based tasks..
        if target_nodes is not None:
            print("Subnetwork ranking in progress..")
            vectors = construct_PPR_matrix_targets(
                core_network, target_nodes, parallel=parallel
            )
            labels = labels[target_nodes]

        else:
            vectors = construct_PPR_matrix(core_network, parallel=parallel)

        # remove single instance-single target!
        nz = np.count_nonzero(labels, axis=0)
        wnz = np.argwhere(nz > 2).T[0]
        labels = labels[:, wnz]

        for j in np.arange(0.1, 0.5, 0.1):

            # run the training..
            print("Train size:{}, method {}".format(j, "PPR"))
            print(vectors.shape, labels.shape)
            rs = StratifiedShuffleSplit(
                n_splits=10, test_size=0.5, random_state=random_seed
            )

            micros = []
            macros = []

            times = []
            new_train_y = []

            for y in labels:
                new_train_y.append(list(y).index(1))

            onedim_labels = np.array(new_train_y)
            for X_train, X_test in rs.split(vectors, new_train_y):
                start = time.time()
                train_x = vectors[X_train]
                test_x = vectors[X_test]

                labels[X_train]
                labels[X_test]

                train_labels_first = onedim_labels[X_train]
                test_labels_second = onedim_labels[X_test]

                clf = multiclass_classifier
                clf.fit(train_x, train_labels_first)
                preds = clf.predict(test_x)

                mi = f1_score(test_labels_second, preds, average="micro")
                ma = f1_score(test_labels_second, preds, average="macro")

                #                mi,ma = evaluate_oracle_F1(probs,tmp_lab)

                # train the model
                end = time.time()
                elapsed = end - start
                micros.append(mi)
                macros.append(ma)
                times.append(elapsed)
            outarray = {
                "percent_train": np.round(1 - j, 1),
                "micro_F": np.mean(micros),
                "macro_F": np.mean(macros),
                "setting": "PPR",
                "dataset": dataset_name,
                "time": np.mean(times),
            }
            rows.append(outarray)

    df = pd.DataFrame(rows).reset_index()
    return df
