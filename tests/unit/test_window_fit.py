from smart_racing.arcade_ui.app import MIN_WINDOW_SIZE, fit_window_size


def test_saved_size_that_fits_is_kept():
    assert fit_window_size((1600, 900), (2560, 1400)) == ((1600, 900), False)


def test_oversized_window_is_clamped_and_maximised_on_high_dpi_screen():
    # 1920x1200 at 150 % scaling: 1280x752 logical work area above the taskbar.
    size, maximise = fit_window_size((1600, 900), (1280, 752))
    assert maximise
    assert size[0] <= 1280 and size[1] <= 752


def test_never_below_minimum_and_unknown_desktop_keeps_request():
    size, maximise = fit_window_size((1600, 900), (900, 500))
    assert maximise and size == MIN_WINDOW_SIZE
    assert fit_window_size((1600, 900), None) == ((1600, 900), False)
