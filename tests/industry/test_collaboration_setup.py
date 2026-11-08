"""Setup guards: consistent dependencies alone do not prove a locked environment."""
from importlib import metadata

import pytest

from scripts.check_industry_collaboration import check_locked_environment


def lock(tmp_path, text):
    path = tmp_path / 'synthetic_fixture.lock.txt'
    path.write_text(text, encoding='utf-8')
    return path


def test_all_pinned_packages_are_checked(tmp_path):
    seen = []

    def lookup(name):
        seen.append(name)
        return {'example-a': '1.0', 'example-b': '2.0'}[name]

    assert check_locked_environment(lock(tmp_path, '# synthetic_fixture\nexample-a==1.0\nexample-b==2.0\n'), lookup) == 2
    assert seen == ['example-a', 'example-b']


def test_missing_locked_package_cannot_pass(tmp_path):
    def missing(name):
        raise metadata.PackageNotFoundError(name)

    with pytest.raises(ValueError, match='Missing locked package'):
        check_locked_environment(lock(tmp_path, 'example-a==1.0\n'), missing)


def test_incompatible_pinned_version_cannot_pass(tmp_path):
    with pytest.raises(ValueError, match='differs from the lock'):
        check_locked_environment(lock(tmp_path, 'example-a==1.0\n'), lambda name: '2.0')


@pytest.mark.parametrize('text', ['', '# synthetic_fixture\n', 'example-a>=1.0\n', 'example-a==1.0\nExample_A==1.0\n'])
def test_invalid_or_empty_lock_cannot_pass(tmp_path, text):
    with pytest.raises(ValueError):
        check_locked_environment(lock(tmp_path, text), lambda name: '1.0')
