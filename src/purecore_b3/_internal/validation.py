"""Checks the data classes run when they are built."""

from __future__ import annotations

from typing import get_type_hints

from purecore_b3._internal.utils.typing import type_checker, validate_type


@type_checker
def validate_fields(cls_instance: object) -> None:
    """Refuse a field of the wrong type, which a generated constructor would accept.

    Parameters
    ----------
    cls_instance : object
        The object being built.
    """
    for str_name, obj_hint in get_type_hints(type(cls_instance)).items():
        validate_type(getattr(cls_instance, str_name), expected_type=obj_hint, param_name=str_name)


@type_checker
def store_fields(cls_instance: object, *, dict_values: dict[str, object]) -> None:
    """Replace fields of a frozen object while it is being built.

    Parameters
    ----------
    cls_instance : object
        The object being built.
    dict_values : dict[str, object]
        The new value of each field.
    """
    vars(cls_instance).update(dict_values)


@type_checker
def require(bool_condition: bool, *, message: str) -> None:
    """Raise when a condition does not hold.

    Parameters
    ----------
    bool_condition : bool
        What must be true.
    message : str
        The problem, for the caller.

    Raises
    ------
    ValueError
        If the condition is false.
    """
    if not bool_condition:
        raise ValueError(message)
