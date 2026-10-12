# Deferred items

- engine/tests/test_ta_synthesis.py::test_zon09_ratio_never_read_by_production_code fails: engine/ta/catalog.py:241-242 (plan 25-01) reads zone_distance_ratio. Out of scope for 25-02.
- Seen in full-suite run during 25-04 (not caused by it; tools added in 25-03): test_idx_data_no_general_query.py::test_tool_count_is_explicit and test_phase8_coverage.py::test_idx_data_exposes_exactly_the_documented_sixteen_tools (tool count now 18, assertions expect 16); test_ta_tier1_walk_forward.py::test_no_tier1_test_is_integration_marked_outside_allowlist (new integration test in test_ta_evidence_check.py needs allowlisting, or the allowlist needs amending).
