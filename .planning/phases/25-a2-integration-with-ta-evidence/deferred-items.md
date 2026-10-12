# Deferred items

- engine/tests/test_ta_synthesis.py::test_zon09_ratio_never_read_by_production_code fails: engine/ta/catalog.py:241-242 (plan 25-01) reads zone_distance_ratio. Out of scope for 25-02.
