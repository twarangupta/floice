from floice import updater


def test_parse_version():
    assert updater.parse_version("v0.2.0") == (0, 2, 0)
    assert updater.parse_version("0.10.1") == (0, 10, 1)
    assert updater.parse_version("1.0.0-beta") == (1, 0, 0)


def test_is_newer():
    assert updater.is_newer("0.2.0", "0.1.1")
    assert updater.is_newer("0.10.0", "0.9.9")
    assert not updater.is_newer("0.1.1", "0.1.1")
    assert not updater.is_newer("0.1.0", "0.1.1")


def test_source_install_opens_page():
    # Tests run from source, so updating means opening the releases page.
    assert updater.install_kind() == "source"
    assert updater.asset_name("source") is None
    assert updater.asset_name("mac") == "Floice-Mac.dmg"
    assert updater.asset_name("installer") == "Floice-Windows-Setup.exe"
