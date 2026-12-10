import shutil
from datetime import date
from pathlib import Path

import pytest

from progress_monitor import db
from progress_monitor.db import connect
from progress_monitor.importer import import_workbook
from progress_monitor.repository import Repository

REF = next((Path(__file__).resolve().parents[1] / "reference").glob("*.xlsx"), None)
TODAY = date(2026, 12, 10)


@pytest.fixture(scope="session")
def workbook_path():
    if REF is None:
        pytest.skip("Workbook referensi tidak tersedia di reference/")
    return REF


@pytest.fixture(scope="session")
def template_db(workbook_path, tmp_path_factory):
    """Impor sekali per sesi; tiap test mendapat salinan database."""
    path = tmp_path_factory.mktemp("tpl") / "template.db"
    conn = connect(":memory:")
    res = import_workbook(Repository(conn), workbook_path, today=TODAY)
    db.backup(conn, path)
    conn.close()
    return path, res


@pytest.fixture()
def imported(template_db, tmp_path):
    path, res = template_db
    target = tmp_path / "monitoring.db"
    shutil.copy(path, target)
    return Repository(connect(target)), res
