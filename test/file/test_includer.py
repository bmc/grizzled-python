import logging
import os
from io import StringIO
from pathlib import Path
from tempfile import TemporaryDirectory

import pytest

from grizzled.file.includer import Includer, MaxNestingExceededError
from grizzled.text import strip_margin


@pytest.fixture
def log() -> logging.Logger:
    """Fixture that provides a logger for the tests.

    :returns: A logger instance named 'test'.
    """
    return logging.getLogger('test')


def test_simple(log: logging.Logger) -> None:
    """Test that a simple include works correctly."""
    outer = '''|First non-blank line.
               |Second non-blank line.
               |%include "inner.txt"
               |Last line.
               |'''
    inner = '''|Inner line 1
               |Inner line 2
               |'''
    expected = strip_margin(
        '''|First non-blank line.
           |Second non-blank line.
           |Inner line 1
           |Inner line 2
           |Last line.
           |'''
    )
    with TemporaryDirectory() as dir:
        outer_path = Path(dir) / "outer.txt"
        all = (
            (outer, outer_path),
            (inner, Path(dir) / "inner.txt"),
        )
        for text, path in all:
            log.debug(f'writing "{path}"')
            with open(path, mode='w', encoding='utf-8') as f:
                f.write(strip_margin(text))

        with outer_path.open(mode="r", encoding="utf-8") as f:
            inc = Includer(f)
            lines = [line for line in inc]
            res = ''.join(lines)
            assert res == expected

def test_nested(log: logging.Logger) -> None:
    """Test that nested includes work correctly."""
    outer = '''|First non-blank line.
               |Second non-blank line.
               |%include "nested1.txt"
               |Last line.
               |'''
    nested1 = '''|Nested 1 line 1
                 |%include "nested2.txt"
                 |Nested 1 line 3
                 |'''
    nested2 = '''|Nested 2 line 1
                 |Nested 2 line 2
                 |'''
    expected = strip_margin(
        '''|First non-blank line.
           |Second non-blank line.
           |Nested 1 line 1
           |Nested 2 line 1
           |Nested 2 line 2
           |Nested 1 line 3
           |Last line.
           |'''
    )
    with TemporaryDirectory() as dir:
        outer_path = os.path.join(dir, "outer.txt")
        all = (
            (outer, outer_path),
            (nested1, os.path.join(dir, "nested1.txt")),
            (nested2, os.path.join(dir, "nested2.txt")),
        )
        for text, path in all:
            with open(path, mode='w', encoding='utf-8') as f:
                f.write(strip_margin(text))

        with Path(outer_path).open(mode="r", encoding="utf-8") as f:
            inc = Includer(f)
            lines = [line for line in inc]
            res = ''.join(lines)
            assert res == expected

def test_overflow(log: logging.Logger) -> None:
    """Test that exceeding the maximum nesting level raises an exception."""
    outer = '''|First non-blank line.
               |Second non-blank line.
               |%include "outer.txt"
               |Last line.
               |'''
    with TemporaryDirectory() as dir:
        outer_path = os.path.join(dir, "outer.txt")
        with open(outer_path, mode='w', encoding='utf-8') as f:
            f.write(strip_margin(outer))

        try:
            with Path(outer_path).open(mode="r", encoding="utf-8") as f:
                Includer(f, max_nest_level=10)
            raise AssertionError("Expected max-nesting exception")
        except MaxNestingExceededError as e:
            print(e)


def _expand_nested(
    before_include: str | None, after_include: str | None
) -> tuple[str, str]:
    """Expand a two-level nested include with the given markers.

    :param before_include: Text to insert before each included file.
    :param after_include: Text to insert after each included file.
    :returns: A (text, dir) tuple, where text is the fully expanded text
        and dir is the (now deleted) directory that held the files.
    """
    outer = '''|Outer line 1
               |%include "nested1.txt"
               |Outer line 3
               |'''
    nested1 = '''|Nested 1 line 1
                 |%include "nested2.txt"
                 |Nested 1 line 3
                 |'''
    nested2 = '''|Nested 2 line 1
                 |'''
    with TemporaryDirectory() as dir:
        outer_path = Path(dir) / "outer.txt"
        all = (
            (outer, outer_path),
            (nested1, Path(dir) / "nested1.txt"),
            (nested2, Path(dir) / "nested2.txt"),
        )
        for text, path in all:
            with open(path, mode='w', encoding='utf-8') as f:
                f.write(strip_margin(text))

        with outer_path.open(mode="r", encoding="utf-8") as f:
            inc = Includer(
                f,
                before_include=before_include,
                after_include=after_include,
            )
            return (inc.read(), dir)


def test_before_and_after_include(log: logging.Logger) -> None:
    """Test that both markers surround each (nested) included file."""
    expected = strip_margin(
        '''|Outer line 1
           |BEGIN
           |Nested 1 line 1
           |BEGIN
           |Nested 2 line 1
           |END
           |Nested 1 line 3
           |END
           |Outer line 3
           |'''
    )
    text, _ = _expand_nested("BEGIN", "END")
    assert text == expected


def test_before_include_only(log: logging.Logger) -> None:
    """Test that only the "before" marker is inserted."""
    expected = strip_margin(
        '''|Outer line 1
           |BEGIN
           |Nested 1 line 1
           |BEGIN
           |Nested 2 line 1
           |Nested 1 line 3
           |Outer line 3
           |'''
    )
    text, _ = _expand_nested("BEGIN", None)
    assert text == expected


def test_after_include_only(log: logging.Logger) -> None:
    """Test that only the "after" marker is inserted."""
    expected = strip_margin(
        '''|Outer line 1
           |Nested 1 line 1
           |Nested 2 line 1
           |END
           |Nested 1 line 3
           |END
           |Outer line 3
           |'''
    )
    text, _ = _expand_nested(None, "END")
    assert text == expected


def _expected_with_file_names(dir: str) -> str:
    """Build the expected expansion when markers contain the file name.

    :param dir: The directory that held the included files.
    :returns: The expected expanded text.
    """
    nested1 = os.path.join(dir, "nested1.txt")
    nested2 = os.path.join(dir, "nested2.txt")
    return strip_margin(
        f'''|Outer line 1
            |BEGIN {nested1}
            |Nested 1 line 1
            |BEGIN {nested2}
            |Nested 2 line 1
            |END {nested2}
            |Nested 1 line 3
            |END {nested1}
            |Outer line 3
            |'''
    )


def test_file_token_substitution(log: logging.Logger) -> None:
    """Test that $FILE and ${FILE} are replaced with the included file."""
    text, dir = _expand_nested("BEGIN $FILE", "END ${FILE}")
    assert text == _expected_with_file_names(dir)


def test_braced_file_token_substitution(log: logging.Logger) -> None:
    """Test the ${FILE} and $FILE forms in the opposite markers."""
    text, dir = _expand_nested("BEGIN ${FILE}", "END $FILE")
    assert text == _expected_with_file_names(dir)


def test_other_tokens_left_alone(log: logging.Logger) -> None:
    """Test that tokens other than $FILE and ${FILE} are not substituted."""
    text, dir = _expand_nested(
        "BEGIN $FILE $HOME ${OTHER} $5 $",
        "END ${FILE} $FILENAME ${FILE_} $",
    )
    nested1 = os.path.join(dir, "nested1.txt")
    nested2 = os.path.join(dir, "nested2.txt")
    expected = strip_margin(
        f'''|Outer line 1
            |BEGIN {nested1} $HOME ${{OTHER}} $5 $
            |Nested 1 line 1
            |BEGIN {nested2} $HOME ${{OTHER}} $5 $
            |Nested 2 line 1
            |END {nested2} $FILENAME ${{FILE_}} $
            |Nested 1 line 3
            |END {nested1} $FILENAME ${{FILE_}} $
            |Outer line 3
            |'''
    )
    assert text == expected


@pytest.mark.parametrize(
    ("before_include", "after_include", "expected"),
    [
        (
            None,
            None,
            '''|Outer line 1
               |Nested 1 line 1
               |Nested 2 line 1
               |Outer line 3
               |''',
        ),
        (
            "BEGIN",
            "END",
            '''|Outer line 1
               |BEGIN
               |Nested 1 line 1
               |BEGIN
               |Nested 2 line 1
               |END
               |END
               |Outer line 3
               |''',
        ),
    ],
)
def test_include_without_trailing_newline(
    log: logging.Logger,
    before_include: str | None,
    after_include: str | None,
    expected: str,
) -> None:
    """Test that an included file's unterminated last line gets a newline.

    nested1.txt ends with an include directive that has no newline, and
    nested2.txt's only line has no newline.
    """
    with TemporaryDirectory() as dir:
        outer_path = Path(dir) / "outer.txt"
        all = (
            (
                'Outer line 1\n%include "nested1.txt"\nOuter line 3\n',
                outer_path,
            ),
            (
                'Nested 1 line 1\n%include "nested2.txt"',
                Path(dir) / "nested1.txt",
            ),
            ("Nested 2 line 1", Path(dir) / "nested2.txt"),
        )
        for text, path in all:
            with open(path, mode='w', encoding='utf-8') as f:
                f.write(text)

        with outer_path.open(mode="r", encoding="utf-8") as f:
            inc = Includer(
                f,
                before_include=before_include,
                after_include=after_include,
            )
            assert inc.read() == strip_margin(expected)


# ---------------------------------------------------------------------------
# includes()
# ---------------------------------------------------------------------------


def _write_files(dir: str, files: dict[str, str]) -> None:
    """Write the specified files (relative to dir).

    :param dir: The directory in which to write the files.
    :param files: A map of file names to (margin-stripped) contents.
    """
    for name, text in files.items():
        with open(Path(dir) / name, mode='w', encoding='utf-8') as f:
            f.write(strip_margin(text))


def _includes_for(
    files: dict[str, str], keep_duplicates: bool = False
) -> tuple[list[str], str]:
    """Expand "outer.txt" from the given files and return its includes.

    :param files: A map of file names to (margin-stripped) contents. Must
        contain "outer.txt".
    :param keep_duplicates: Passed through to `Includer.includes()`.
    :returns: A (includes, dir) tuple, where dir is the real path of the
        (now deleted) directory that held the files.
    """
    with TemporaryDirectory() as dir:
        _write_files(dir, files)
        with (Path(dir) / "outer.txt").open(encoding="utf-8") as f:
            inc = Includer(f)
            return (
                inc.includes(keep_duplicates=keep_duplicates),
                os.path.realpath(dir),
            )


def test_includes_none(log: logging.Logger) -> None:
    """Test that a file with no include directives has no includes."""
    files = {"outer.txt": '''|Line 1
                             |Line 2
                             |'''}
    includes, _ = _includes_for(files)
    assert includes == []
    includes, _ = _includes_for(files, keep_duplicates=True)
    assert includes == []


def test_includes_nested_order(log: logging.Logger) -> None:
    """Test that nested includes are listed in the order encountered."""
    files = {
        "outer.txt": '''|%include "a.txt"
                        |Outer
                        |%include "c.txt"
                        |''',
        "a.txt": '''|A
                    |%include "b.txt"
                    |''',
        "b.txt": '''|B
                    |''',
        "c.txt": '''|C
                    |''',
    }
    includes, dir = _includes_for(files)
    expected = [os.path.join(dir, n) for n in ("a.txt", "b.txt", "c.txt")]
    assert includes == expected


def _duplicate_files() -> dict[str, str]:
    """Files in which "a.txt" (and, through it, "b.txt") is included twice,
    and "b.txt" is also included directly.

    :returns: A map of file names to contents.
    """
    return {
        "outer.txt": '''|%include "a.txt"
                        |%include "b.txt"
                        |%include "a.txt"
                        |''',
        "a.txt": '''|A
                    |%include "b.txt"
                    |''',
        "b.txt": '''|B
                    |''',
    }


def test_includes_removes_duplicates(log: logging.Logger) -> None:
    """Test that, by default, each file appears once, at its first use."""
    includes, dir = _includes_for(_duplicate_files())
    expected = [os.path.join(dir, n) for n in ("a.txt", "b.txt")]
    assert includes == expected


def test_includes_keep_duplicates(log: logging.Logger) -> None:
    """Test that keep_duplicates=True retains every include, in order."""
    includes, dir = _includes_for(_duplicate_files(), keep_duplicates=True)
    names = ("a.txt", "b.txt", "b.txt", "a.txt", "b.txt")
    assert includes == [os.path.join(dir, n) for n in names]


def test_includes_absolute_path(log: logging.Logger) -> None:
    """Test that an absolute include path is reported as-is."""
    with TemporaryDirectory() as dir:
        abs_path = os.path.join(os.path.realpath(dir), "abs.txt")
        _write_files(dir, {"abs.txt": '''|Absolute
                                         |'''})
        inc = Includer(StringIO(f'%include "{abs_path}"\n'))
        assert inc.includes() == [abs_path]


def test_includes_unnamed_source(
    log: logging.Logger, monkeypatch: pytest.MonkeyPatch
) -> None:
    """Test that, for a source with no name, relative includes are resolved
    against (and reported relative to) the current directory.
    """
    with TemporaryDirectory() as dir:
        _write_files(dir, {"rel.txt": '''|Relative
                                         |'''})
        monkeypatch.chdir(dir)
        inc = Includer(StringIO('%include "rel.txt"\n'))
        assert inc.includes() == [os.path.join(os.getcwd(), "rel.txt")]


def test_includes_unaffected_by_reading(log: logging.Logger) -> None:
    """Test that includes() is independent of the read position, and that
    calling it does not move the read position.
    """
    with TemporaryDirectory() as dir:
        _write_files(dir, _duplicate_files())
        with (Path(dir) / "outer.txt").open(encoding="utf-8") as f:
            inc = Includer(f)
            before = inc.includes()
            assert inc.tell() == 0
            inc.read()
            assert inc.includes() == before


def test_includes_returns_copy(log: logging.Logger) -> None:
    """Test that mutating the returned list does not affect the Includer."""
    with TemporaryDirectory() as dir:
        _write_files(dir, _duplicate_files())
        with (Path(dir) / "outer.txt").open(encoding="utf-8") as f:
            inc = Includer(f)
            for keep in (False, True):
                first = inc.includes(keep_duplicates=keep)
                first.clear()
                assert len(inc.includes(keep_duplicates=keep)) > 0


def test_includes_closed(log: logging.Logger) -> None:
    """Test that includes() on a closed Includer raises ValueError."""
    inc = Includer(StringIO("No includes\n"))
    inc.close()
    with pytest.raises(ValueError):
        inc.includes()


def test_includes_normalizes_paths(log: logging.Logger) -> None:
    """Test that different references to the same file (a "./" prefix,
    a ".." detour, and a symbolic link) are normalized to its real path,
    and are therefore treated as duplicates.
    """
    files = {
        "outer.txt": '''|%include "a.txt"
                        |%include "./a.txt"
                        |%include "sub/../a.txt"
                        |%include "link.txt"
                        |''',
        "a.txt": '''|A
                    |''',
    }
    with TemporaryDirectory() as dir:
        _write_files(dir, files)
        os.mkdir(Path(dir) / "sub")
        os.symlink(Path(dir) / "a.txt", Path(dir) / "link.txt")
        with (Path(dir) / "outer.txt").open(encoding="utf-8") as f:
            inc = Includer(f)
            a_path = os.path.join(os.path.realpath(dir), "a.txt")
            assert inc.includes(keep_duplicates=False) == [a_path]
            assert inc.includes(keep_duplicates=True) == [a_path] * 4


def test_includes_default_keeps_duplicates(log: logging.Logger) -> None:
    """Test that includes() keeps duplicates by default."""
    with TemporaryDirectory() as dir:
        _write_files(dir, _duplicate_files())
        with (Path(dir) / "outer.txt").open(encoding="utf-8") as f:
            inc = Includer(f)
            assert inc.includes() == inc.includes(keep_duplicates=True)
            assert len(inc.includes()) == 5


# ---------------------------------------------------------------------------
# normalize_include_paths
# ---------------------------------------------------------------------------

_SAME_FILE_REFS = ("a.txt", "./a.txt", "sub/../a.txt", "link.txt")


def _includes_with_aliases(
    normalize: bool | None, keep_duplicates: bool
) -> tuple[list[str], str]:
    """Expand a file that includes "a.txt" via several different references
    (see _SAME_FILE_REFS), and return the resulting includes.

    :param normalize: Value for the normalize_include_paths constructor
        argument, or None to use the default.
    :param keep_duplicates: Passed through to `Includer.includes()`.
    :returns: A (includes, dir) tuple, where dir is the (now deleted)
        directory that held the files, as returned by TemporaryDirectory
        (i.e., not passed through realpath).
    """
    outer = "".join(f'%include "{ref}"\n' for ref in _SAME_FILE_REFS)
    with TemporaryDirectory() as dir:
        _write_files(dir, {"outer.txt": outer, "a.txt": "A\n"})
        os.mkdir(Path(dir) / "sub")
        os.symlink(Path(dir) / "a.txt", Path(dir) / "link.txt")
        with open(os.path.join(dir, "outer.txt"), encoding="utf-8") as f:
            if normalize is None:
                inc = Includer(f)
            else:
                inc = Includer(f, normalize_include_paths=normalize)
            return (inc.includes(keep_duplicates=keep_duplicates), dir)


@pytest.mark.parametrize("normalize", [None, True])
def test_normalize_include_paths_true(
    log: logging.Logger, normalize: bool | None
) -> None:
    """Test that normalization (explicit or default) maps every reference
    to the same real path.
    """
    keep, dir = _includes_with_aliases(normalize, keep_duplicates=True)
    a_path = os.path.join(os.path.realpath(dir), "a.txt")
    assert keep == [a_path] * len(_SAME_FILE_REFS)
    unique, dir = _includes_with_aliases(normalize, keep_duplicates=False)
    assert unique == [os.path.join(os.path.realpath(dir), "a.txt")]


def test_normalize_include_paths_false(log: logging.Logger) -> None:
    """Test that, without normalization, each reference is reported as
    encountered (joined to the including file's directory), so different
    references to the same file are not treated as duplicates.
    """
    for keep in (True, False):
        includes, dir = _includes_with_aliases(False, keep_duplicates=keep)
        expected = [os.path.join(dir, ref) for ref in _SAME_FILE_REFS]
        assert includes == expected


def test_normalize_include_paths_false_removes_exact_duplicates(
    log: logging.Logger,
) -> None:
    """Test that, without normalization, identical references are still
    removed when keep_duplicates is False.
    """
    with TemporaryDirectory() as dir:
        _write_files(dir, _duplicate_files())
        with open(os.path.join(dir, "outer.txt"), encoding="utf-8") as f:
            inc = Includer(f, normalize_include_paths=False)
            names = ("a.txt", "b.txt", "b.txt", "a.txt", "b.txt")
            assert inc.includes() == [os.path.join(dir, n) for n in names]
            assert inc.includes(keep_duplicates=False) == [
                os.path.join(dir, n) for n in ("a.txt", "b.txt")
            ]


@pytest.mark.parametrize(
    ("normalize", "expect_absolute"), [(True, True), (False, False)]
)
def test_normalize_include_paths_relative_source(
    log: logging.Logger,
    monkeypatch: pytest.MonkeyPatch,
    normalize: bool,
    expect_absolute: bool,
) -> None:
    """Test a source opened via a relative path: normalization yields an
    absolute path; no normalization yields the relative path.
    """
    with TemporaryDirectory() as dir:
        _write_files(
            dir, {"outer.txt": '%include "a.txt"\n', "a.txt": "A\n"}
        )
        monkeypatch.chdir(dir)
        with open("outer.txt", encoding="utf-8") as f:
            inc = Includer(f, normalize_include_paths=normalize)
            if expect_absolute:
                expected = os.path.join(os.path.realpath(dir), "a.txt")
            else:
                expected = "a.txt"
            assert inc.includes() == [expected]


@pytest.mark.parametrize("normalize", [True, False])
def test_normalize_include_paths_does_not_affect_content(
    log: logging.Logger, normalize: bool
) -> None:
    """Test that normalization changes neither the expanded text nor the
    $FILE substitution in the before/after markers.
    """
    with TemporaryDirectory() as dir:
        _write_files(
            dir, {"outer.txt": '%include "./a.txt"\n', "a.txt": "A\n"}
        )
        with open(os.path.join(dir, "outer.txt"), encoding="utf-8") as f:
            inc = Includer(
                f,
                before_include="BEGIN $FILE",
                normalize_include_paths=normalize,
            )
            joined = os.path.join(dir, "./a.txt")
            assert inc.read() == f"BEGIN {joined}\nA\n"
