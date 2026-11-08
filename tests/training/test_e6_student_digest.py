"""The fast complete-image digest must preserve types, bits and alias independence."""

import copy

import pytest
from scripts.e6_student_digest import typed_digest


def image(leaf):
    return dict(
        codec="typed",
        policy_id="E6",
        asset_manifest_sha256="frozen",
        seat=0,
        boundary=None,
        queue_decision=None,
        vm=leaf,
    )


def test_equal_images_with_different_alias_sharing_have_equal_digest():
    alias = [1, ("str", "same string value")]
    shared = image([alias, alias])
    separate = image([copy.deepcopy(alias), copy.deepcopy(alias)])
    assert typed_digest(shared) == typed_digest(separate)


@pytest.mark.parametrize(
    "a,b",
    [
        (0, False),
        (0, 0.0),
        (0.0, -0.0),
        ([1], (1,)),
        (("int", 0), ("bool", False)),
        ("Single", "float"),
    ],
)
def test_no_typed_leaf_or_float_sign_is_omitted(a, b):
    assert typed_digest(image(a)) != typed_digest(image(b))


def test_noncanonical_capture_schema_is_rejected():
    with pytest.raises(ValueError, match="canonical"):
        typed_digest({"vm": 0})
