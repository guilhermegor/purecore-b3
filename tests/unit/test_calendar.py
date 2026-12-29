"""The terms of the closeout, checked against B3's instrument file of 2026-12-23."""

from datetime import date, datetime
import importlib.util
from itertools import pairwise
from pathlib import Path
import subprocess
import sys
from types import ModuleType

import numpy as np
import pytest
import yaml

from purecore_b3 import UncoveredPositionError
from purecore_b3._internal.utils import dates
from purecore_b3.calendar import CloseoutTerms, count_closeout_terms
from purecore_b3.curves import interpolate_curve


PATH_ROOT = Path(__file__).resolve().parents[2]
DATE_SESSION = date(2026, 12, 23)


@pytest.mark.parametrize(
    ("date_maturity", "int_rate_days", "int_sessions"),
    [
        (date(2027, 2, 1), 26, 24),
        (date(2027, 1, 4), 6, 4),
        (date(2028, 1, 3), 257, 253),
    ],
    ids=["DOLG27", "DI1F27", "DI1F28"],
)
def test_today_matches_the_counters_of_b3(
    *, date_maturity: date, int_rate_days: int, int_sessions: int
) -> None:
    """``WDRWL_DAYS`` is the rate's and ``WRKG_DAYS`` is the sessions'.

    Parameters
    ----------
    date_maturity : date
        Maturity of the contract.
    int_rate_days : int
        B3's ``WDRWL_DAYS``.
    int_sessions : int
        B3's ``WRKG_DAYS``.
    """
    cls_terms = count_closeout_terms(DATE_SESSION, maturity=date_maturity, last_day=10)
    assert (cls_terms.rate_business_days[0], cls_terms.trading_sessions[0]) == (
        int_rate_days,
        int_sessions,
    )


@pytest.mark.parametrize(
    ("date_session", "list_fallen"),
    [
        (DATE_SESSION, [2, 3, 4, 6, 7, 8, 9, 10, 11, 12]),
        (date(2026, 12, 18), [1, 2, 3, 5, 6, 7, 9, 10, 11, 12]),
    ],
)
def test_a_business_day_without_a_session_counts_for_the_rate(
    *, date_session: date, list_fallen: list[int]
) -> None:
    """24 and 31 December take a day of the rate and no day of the scenarios.

    Parameters
    ----------
    date_session : date
        The calculation date.
    list_fallen : list[int]
        Rate days gone on D+1 to D+10.
    """
    cls_terms = count_closeout_terms(date_session, maturity=date(2027, 2, 1), last_day=10)
    int_today = cls_terms.rate_business_days[0]
    assert [int_today - int_left for int_left in cls_terms.rate_business_days[1:]] == list_fallen


def test_each_day_is_one_session_less() -> None:
    """Day ``t`` of the scenarios is the ``t``-th session."""
    cls_terms = count_closeout_terms(DATE_SESSION, maturity=date(2027, 2, 1), last_day=10)
    assert [int_a - int_b for int_a, int_b in pairwise(cls_terms.trading_sessions)] == [1] * 10


def test_dates_are_the_sessions_after_the_calculation_date() -> None:
    """The weekend, 24 and 25 December have no session."""
    cls_terms = count_closeout_terms(DATE_SESSION, maturity=date(2027, 2, 1), last_day=2)
    assert cls_terms.dates == (DATE_SESSION, date(2026, 12, 28), date(2026, 12, 29))


def test_nothing_is_left_from_the_maturity_on() -> None:
    """The terms stop at zero and are never negative."""
    cls_terms = count_closeout_terms(DATE_SESSION, maturity=date(2026, 12, 28), last_day=3)
    assert cls_terms == CloseoutTerms(
        dates=cls_terms.dates,
        trading_sessions=(1, 0, 0, 0),
        rate_business_days=(2, 0, 0, 0),
        calendar_days=(5, 0, 0, 0),
    )


def test_a_maturity_on_a_business_day_without_a_session_is_counted() -> None:
    """24 December counts for the rate and has no session."""
    cls_terms = count_closeout_terms(DATE_SESSION, maturity=date(2026, 12, 24), last_day=1)
    assert (cls_terms.rate_business_days, cls_terms.trading_sessions) == ((1, 0), (0, 0))


def test_a_closeout_crosses_into_the_next_year() -> None:
    """The sessions after the maturity's year are still counted."""
    cls_terms = count_closeout_terms(date(2026, 12, 30), maturity=date(2026, 12, 30), last_day=1)
    assert cls_terms.dates[1] == date(2027, 1, 4)


@pytest.mark.parametrize(
    ("date_session", "date_maturity", "int_last_day", "str_message"),
    [
        (date(2026, 12, 24), date(2027, 2, 1), 10, "no trading session on the calculation date"),
        (DATE_SESSION, date(2026, 12, 22), 10, "maturity is before"),
        (date(2000, 12, 28), date(2027, 2, 1), 10, "2001 to 2099"),
        (DATE_SESSION, date(2100, 1, 4), 10, "2001 to 2099"),
        (date(2099, 12, 30), date(2099, 12, 30), 10, "2001 to 2099"),
        (DATE_SESSION, date(2027, 2, 1), 0, "last_day must be positive"),
        (DATE_SESSION, date(2026, 12, 25), 10, "2026-12-25: the maturity is not a business day"),
        (DATE_SESSION, date(2027, 1, 30), 10, "2027-01-30: the maturity is not a business day"),
    ],
)
def test_a_wrong_input_raises(
    *, date_session: date, date_maturity: date, int_last_day: int, str_message: str
) -> None:
    """A term counted from a wrong input would give a wrong margin with no error.

    Parameters
    ----------
    date_session : date
        The calculation date.
    date_maturity : date
        Maturity of the contract.
    int_last_day : int
        Last day of the closeout.
    str_message : str
        What the message says.
    """
    with pytest.raises(ValueError, match=str_message):
        count_closeout_terms(date_session, maturity=date_maturity, last_day=int_last_day)


def test_a_date_with_a_time_raises() -> None:
    """A time, maybe in another time zone, could move the date."""
    with pytest.raises(TypeError, match="without a time"):
        count_closeout_terms(datetime(2026, 12, 23, 22), maturity=date(2027, 2, 1), last_day=10)


def test_importing_does_not_load_pandas() -> None:
    """Only a caller of the calendar module pays for the calendar library."""
    str_code = (
        f"import sys; sys.path.insert(0, {str(PATH_ROOT / 'src')!r}); "
        "import purecore_b3.core0; print('pandas' in sys.modules)"
    )
    cls_run = subprocess.run(  # noqa: S603 -- our own code in this interpreter
        [sys.executable, "-c", str_code],
        capture_output=True,
        text=True,
        encoding="utf-8",
        check=True,
    )
    assert cls_run.stdout.strip() == "False"


@pytest.fixture
def cls_gate() -> ModuleType:
    """Load ``bin/check_layer_imports.py`` as a module.

    Returns
    -------
    ModuleType
        The gate.
    """
    cls_spec = importlib.util.spec_from_file_location(
        "_layer_gate", PATH_ROOT / "bin" / "check_layer_imports.py"
    )
    cls_module = importlib.util.module_from_spec(cls_spec)  # type: ignore[arg-type]
    cls_spec.loader.exec_module(cls_module)  # type: ignore[union-attr]
    return cls_module


@pytest.mark.parametrize(
    "str_source",
    [
        "from purecalendars.br.b3 import DatesBRB3\n",
        "def f():\n    from purecalendars.br.b3 import DatesBRB3\n",
    ],
    ids=["top", "inside_a_function"],
)
def test_a_public_module_cannot_import_the_calendar_library(
    *, cls_gate: ModuleType, tmp_path: Path, str_source: str
) -> None:
    """The project's own layer policy refuses it outside ``_internal/utils``.

    Parameters
    ----------
    cls_gate : ModuleType
        The layer gate.
    tmp_path : Path
        Folder of the test.
    str_source : str
        A module that imports the library.
    """
    path_file = tmp_path / "calendar.py"
    path_file.write_text(str_source, encoding="utf-8")
    dict_policy = yaml.safe_load((PATH_ROOT / ".layer-policy.yaml").read_text(encoding="utf-8"))
    assert cls_gate.find_file_problems(
        path_file, str_layer="__root__", dict_policy=dict_policy, set_first_party={"purecore_b3"}
    )


def test_the_curve_refuses_the_days_from_the_maturity_on() -> None:
    """A term of zero is outside every curve, so those days are not interpolated."""
    cls_terms = count_closeout_terms(DATE_SESSION, maturity=date(2026, 12, 29), last_day=3)
    with pytest.raises(UncoveredPositionError, match="a term of 0 days"):
        interpolate_curve(
            np.ones((1, 4, 2)), vertex_days=[1, 10], target_days=cls_terms.rate_business_days
        )


@pytest.mark.parametrize(
    ("date_maturity", "list_factors"),
    [(date(2026, 12, 29), [1.5, 1.5, 1, 1]), (DATE_SESSION, [1, 1, 1, 1])],
    ids=["matures_inside", "no_term_left"],
)
def test_the_recipe_of_the_page_gives_one_from_the_maturity_on(
    *, date_maturity: date, list_factors: list[float]
) -> None:
    """The code block of ``docs/api/calendar.md`` runs as written, also with no term left.

    Parameters
    ----------
    date_maturity : date
        Maturity of the contract.
    list_factors : list[float]
        Factor of each column.
    """
    str_page = (PATH_ROOT / "docs" / "api" / "calendar.md").read_text(encoding="utf-8")
    dict_names: dict[str, object] = {
        "np": np,
        "interpolate_curve": interpolate_curve,
        "terms": count_closeout_terms(DATE_SESSION, maturity=date_maturity, last_day=3),
        "values": np.full((1, 4, 2), 1.5),
        "vertex_days": [1, 10],
    }
    exec(str_page.split("```python\n")[1].split("```")[0], dict_names)  # noqa: S102 -- our page
    assert dict_names["factors"][0].tolist() == pytest.approx(list_factors)  # type: ignore[index]


def test_a_numpy_last_day_is_accepted() -> None:
    """The type policy takes a NumPy integer where ``int`` is annotated."""
    cls_terms = count_closeout_terms(DATE_SESSION, maturity=date(2027, 2, 1), last_day=np.int64(3))
    assert cls_terms.trading_sessions == (24, 23, 22, 21)


def test_the_joined_years_are_not_kept_without_a_limit() -> None:
    """A worker that sees many maturities does not keep every range of years."""
    assert dates._join_years.cache_info().maxsize is not None
