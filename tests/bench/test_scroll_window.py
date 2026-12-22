"""El resumen del banco de desplazamiento, con tiempos inventados."""

from bench.scroll_window import percentile, spread, summarize


def test_percentile_takes_the_high_value_of_a_short_list():
    assert percentile([5.0, 1.0, 9.0], 0.99) == 9.0
    assert percentile([float(n) for n in range(200)], 0.99) == 198.0


def test_summary_counts_late_frames_and_hitches():
    walk = {"intervals": [16.0, 17.0, 30.0, 51.0], "draws": [5.0, 7.0], "blank": 2}
    row = summarize("Hacia abajo", [walk], 16.0)
    assert row.split(" | ")[1:8] == ["4", "24", "51", "51", "2 (50.0%)", "1", "2"]


def test_no_jump_had_to_wait():
    assert spread([]) == "ninguno"
