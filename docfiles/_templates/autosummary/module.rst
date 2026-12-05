{{ fullname | escape | underline }}

.. automodule:: {{ fullname }}
   :members:
   :show-inheritance:{% if fullname == "py3plex.algorithms.network_classification" %}
   :exclude-members: label_propagation, label_propagation_normalization, normalize_initial_matrix_freq, normalize_amplify_freq, normalize_exp, validate_label_propagation
{% elif fullname == "py3plex.uncertainty" %}
   :exclude-members: StatSeries, StatMatrix, CommunityStats, ResamplingStrategy, UncertaintyMode, UncertaintyConfig
{% elif fullname == "py3plex.wrappers.benchmark_nodes" %}
   :exclude-members: set_fit_request, set_partial_fit_request, set_predict_request, set_score_request
{% endif %}
