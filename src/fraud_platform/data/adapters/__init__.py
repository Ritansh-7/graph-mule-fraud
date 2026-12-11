"""Dataset adapters: raw dataset → canonical transaction schema.

Each adapter knows one source format and emits the canonical columns defined
in docs/datasets/dataset_strategy.md. Adapters never merge datasets.
"""
