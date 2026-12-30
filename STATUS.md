# Status: done

- **Tests:** `34 passed`
- **Demo:** `uv run partmatch demo`

| # | Criterion | Evidence |
|---|---|---|
| 1 | Lists from different tools | `test_lists_from_different_tools`, `test_a_shop_number_is_not_taken_for_the_part_number`, `test_odd_files_do_not_crash` |
| 2 | Ordering codes ignored, longer numbers kept apart | `test_ordering_codes_are_ignored`, `test_a_longer_number_is_another_part` |
| 3 | One typing slip | `test_one_slip_is_found_with_less_certainty`, `test_what_counts_as_one_slip` |
| 4 | Package and voltage decide | `test_voltage_picks_the_variant`, `test_package_words` |
| 5 | Unknown parts never accepted | `test_unknown_parts_are_never_accepted` (five cases, not a proof) |
| 6 | Answer hidden, owners kept apart | `test_the_matcher_ignores_the_answer`, `test_one_owner_is_never_on_both_sides` |
| 7 | Compared on held-out projects | `study/results.json`, README table |

## Known gaps

- The bar aimed for 98% right and got 95.2% on new projects. 99% could not be shown.
- About 8 of the 12 accepted errors look like answer key misses, judged by reading them. They still count as errors.
- An early version was run once on part of the test projects while the download was unfinished. After the full run, a voltage reading bug was fixed and the study was rerun. The headline numbers barely moved.
