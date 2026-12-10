"""Loading a saved artifact must not depend on the Keras version that loads it.

Keras 3.16 refuses the legacy `OrthogonalInitializer` name these artifacts carry,
and every scheduled prediction failed with it on 7 December 2026.
"""

from __future__ import annotations

import keras
import numpy as np
import pytest

from idx_signal import config, model_registry


def test_reference_artifact_loads_when_keras_rejects_the_legacy_initializer(
    reference_assets, monkeypatch
):
    path = config.artifact_file("ADRO", 1)
    window = np.array([2600.0])
    expected = model_registry._load_lstm_file(path, "LSTM_ADRO_Target_1.h5", 1)
    expected_price = expected.predict(window.reshape(1, 1, 1), verbose=0).reshape(-1)[0]

    def refuse(*args, **kwargs):
        raise ValueError(
            "Could not deserialize 'keras.initializers.OrthogonalInitializer' "
            "because it is not a KerasSaveable subclass"
        )

    monkeypatch.setattr(keras.models, "load_model", refuse)
    fallback = model_registry._load_lstm_file(path, "LSTM_ADRO_Target_1.h5", 1)

    assert tuple(fallback.input_shape[-2:]) == (1, 1)
    fallback_price = fallback.predict(window.reshape(1, 1, 1), verbose=0).reshape(-1)[0]
    assert fallback_price == pytest.approx(expected_price, rel=1e-6)
