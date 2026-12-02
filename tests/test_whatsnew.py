from floice import __version__, whatsnew


def test_changelog_has_notes_for_this_version():
    # Every release needs a few short lines in CHANGELOG.md; Floice shows them after updating.
    entries = whatsnew.load()
    versions = [v for v, _d, _p in entries]
    assert __version__ in versions, f"Add a '## {__version__}' section to CHANGELOG.md"
    assert versions[0] == __version__, "The newest version goes first in CHANGELOG.md"
    assert all(points for _v, _d, points in entries)


def test_parse_and_between():
    text = "# x\n\n## 0.3.1 (2 Dec)\n\n- a\n- b\n\n## 0.3.0\n- c\n\n## 0.2.0 (1 Dec)\n- d\n"
    entries = whatsnew.parse(text)
    assert entries[0] == ("0.3.1", "2 Dec", ["a", "b"])
    assert [v for v, _d, _p in whatsnew.between(entries, "0.2.0", "0.3.1")] == ["0.3.1", "0.3.0"]
    assert whatsnew.between(entries, "0.3.1", "0.3.1") == []
