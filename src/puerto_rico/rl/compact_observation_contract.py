"""Frozen compact-observation contracts for the Stage F.10 design.

The formal Observation v2 schema remains the 447-dimensional input used by
the protected D0/V2 checkpoints.  This module defines two opt-in candidate
encoders only.  Their group-local PCA statistics are copied from the Stage
F8.3 6,763-row frozen reference and are deliberately stored as constants so
future training cannot refit them online.
"""

from __future__ import annotations

from collections.abc import Mapping, Sequence
from dataclasses import dataclass
from types import MappingProxyType
from typing import Any, Final

import numpy as np

from puerto_rico.rl.action_codec import ActionCodec
from puerto_rico.rl.observation import OBSERVATION_SCHEMA_VERSION
from puerto_rico.rl.observation_v3_candidate import (
    build_candidate_relational_features,
    validate_candidate_input,
)
from puerto_rico.rl.ppo import (
    PPOConfig,
    SharedActorCritic,
    encode_policy_observation,
    require_torch,
)

F10_COMPACT_CONTRACT_PROTOCOL: Final[str] = "stage_f10_compact_observation_candidate_contract_v1"
F10_CANDIDATE_SCHEMA_VERSION: Final[int] = 1
F10_SOURCE_RELATIONAL_WIDTH: Final[int] = 17
F10_REFERENCE_ROWS: Final[int] = 6_763
F10_REFERENCE_NPY_SHA256: Final[str] = (
    "20BB6CAAAF5459696389BBCED79F3BB166B4CA28201DE548AA0541AD70E880CD"
)
F10_REFERENCE_FLOAT64_SHA256: Final[str] = (
    "385A04F17028C896697AD3D25F6E84916E9A50149D1C495C89C2DB4D97674EAA"
)
F10_F8_3_DIAGNOSTIC_DIGEST: Final[str] = (
    "C5E0C13DCB20077D438CF0032B8A9190C11906B621509D17A80583294F7324FE"
)

C11_CANDIDATE_ID: Final[str] = "observation-v3c11-groupwise-fullrank-v1"
C9_CANDIDATE_ID: Final[str] = "observation-v3c9-r3-fullrank-pca-v1"
CANDIDATE_IDS: Final[tuple[str, ...]] = (C11_CANDIDATE_ID, C9_CANDIDATE_ID)

GROUP_SLICES: Final[Mapping[str, tuple[int, int]]] = MappingProxyType(
    {
        "R2": (0, 4),
        "R3": (4, 11),
        "R4": (11, 17),
    }
)


@dataclass(frozen=True, slots=True)
class CompactCandidateSpec:
    """Immutable schema and transform binding for one F10 candidate."""

    candidate_id: str
    label: str
    group_modes: Mapping[str, str]
    group_widths: Mapping[str, int]
    relational_width: int
    input_width: int
    source_relational_width: int = F10_SOURCE_RELATIONAL_WIDTH
    reference_rows: int = F10_REFERENCE_ROWS
    reference_float64_sha256: str = F10_REFERENCE_FLOAT64_SHA256


_C11_GROUP_MODES: Final[Mapping[str, str]] = MappingProxyType(
    {"R2": "LOCAL_PCA_FULL_RANK", "R3": "LOCAL_PCA_FULL_RANK", "R4": "LOCAL_PCA_FULL_RANK"}
)
_C9_GROUP_MODES: Final[Mapping[str, str]] = MappingProxyType(
    {"R2": "RAW", "R3": "LOCAL_PCA_FULL_RANK", "R4": "RAW"}
)
_C11_GROUP_WIDTHS: Final[Mapping[str, int]] = MappingProxyType({"R2": 4, "R3": 6, "R4": 5})
_C9_GROUP_WIDTHS: Final[Mapping[str, int]] = MappingProxyType({"R2": 4, "R3": 6, "R4": 6})

CANDIDATE_SPECS: Final[Mapping[str, CompactCandidateSpec]] = MappingProxyType(
    {
        C11_CANDIDATE_ID: CompactCandidateSpec(
            candidate_id=C11_CANDIDATE_ID,
            label="C11_GROUPWISE_COMPACT_FULL_RANK",
            group_modes=_C11_GROUP_MODES,
            group_widths=_C11_GROUP_WIDTHS,
            relational_width=15,
            input_width=447 + 15,
        ),
        C9_CANDIDATE_ID: CompactCandidateSpec(
            candidate_id=C9_CANDIDATE_ID,
            label="C9_R3_PCA_COMPACT",
            group_modes=_C9_GROUP_MODES,
            group_widths=_C9_GROUP_WIDTHS,
            relational_width=16,
            input_width=447 + 16,
        ),
    }
)


def _readonly_array(values: Sequence[Any]) -> np.ndarray[Any, Any]:
    array = np.asarray(values, dtype=np.float64)
    array.setflags(write=False)
    return array


# These values are the exact float64 mean and V^T rows emitted by the F8.3
# fit_pca() procedure over the frozen 6,763-row relational reference.  R3 has
# numerical rank six because its seventh coordinate is constant zero.
FROZEN_GROUP_MEANS: Final[Mapping[str, np.ndarray[Any, Any]]] = MappingProxyType(
    {
        "R2": _readonly_array(
            [0.5533047531080478, 0.6649785598107348, 0.736300469092605, 0.38357762847788124]
        ),
        "R3": _readonly_array(
            [
                -0.0013401938510614441,
                -0.06210021449011422,
                -0.13532579500283526,
                -0.187985990818358,
                -0.2200411470326273,
                -0.22068489572727376,
                0.0,
            ]
        ),
        "R4": _readonly_array(
            [
                0.6473951490650194,
                0.3491054265858347,
                0.32278574597072307,
                0.3281088274434423,
                -0.12173456545961456,
                0.08895683446105855,
            ]
        ),
    }
)

FROZEN_GROUP_BASES: Final[Mapping[str, np.ndarray[Any, Any]]] = MappingProxyType(
    {
        "R2": _readonly_array(
            [
                [-0.7322935204791825, -0.5492201399127087, 0.02023385093554363, 0.4021119608452202],
                [
                    -0.03201536905894023,
                    -0.024011515235375227,
                    0.9892180754501991,
                    -0.14087605361709196,
                ],
                [
                    -0.32050149923902516,
                    -0.24037614283478384,
                    -0.14504547727841302,
                    -0.9046877408600639,
                ],
                [
                    -0.6000000041614686,
                    0.7999999968788982,
                    -1.1290302556797215e-08,
                    -1.2161996757586265e-08,
                ],
            ]
        ),
        "R3": _readonly_array(
            [
                [
                    -0.007244752947861706,
                    -0.08548073383641237,
                    -0.2901511324235458,
                    -0.4715822829414287,
                    -0.5450234623748278,
                    -0.6237086290308569,
                    0.0,
                ],
                [
                    0.00046230314184682233,
                    -0.10354263571663826,
                    -0.9451235336502062,
                    0.07017581900241653,
                    0.19635898361429557,
                    0.22921326093074315,
                    0.0,
                ],
                [
                    -0.012068090411355833,
                    -0.8499509015286127,
                    0.14544652451813747,
                    -0.38325926562339807,
                    0.3263888347457988,
                    0.05353315381340851,
                    0.0,
                ],
                [
                    0.013285065200515565,
                    0.4998948547132901,
                    -0.005240910637410543,
                    -0.6235447584351045,
                    0.5905960104622445,
                    -0.11085784042490915,
                    -0.0,
                ],
                [
                    -0.0026894665635243723,
                    0.09676922584070596,
                    0.03703512610537871,
                    -0.48681471304081725,
                    -0.4571378617332581,
                    0.7370843192410782,
                    0.0,
                ],
                [
                    -0.999808949168077,
                    0.017212869711570288,
                    -0.0002594022468707975,
                    0.0010997963437500884,
                    0.009177764663561268,
                    0.0005235207491784793,
                    -0.0,
                ],
            ]
        ),
        "R4": _readonly_array(
            [
                [
                    -0.08656248158295464,
                    -0.8050714979768967,
                    0.3332513746066112,
                    0.4718201233703001,
                    -0.09182441405277965,
                    -0.047585600941239675,
                ],
                [
                    0.014426925195839478,
                    0.0799818406631477,
                    -0.7434342162746912,
                    0.6634523756115438,
                    -0.013576014064002865,
                    0.01862718988730206,
                ],
                [
                    0.7267243521499474,
                    -0.1083259627399779,
                    0.053110788777764026,
                    0.055215173962217326,
                    0.5171210352154507,
                    0.4322656190424151,
                ],
                [
                    0.49905269367056465,
                    0.019473883672481446,
                    0.007612177114106575,
                    -0.027086060786588623,
                    -0.8467008985001997,
                    0.18130958425981705,
                ],
                [
                    -0.46380699169372924,
                    0.00396341105574029,
                    0.006087112328284543,
                    -0.010050523384025598,
                    -0.08406778361924827,
                    0.8818514090420073,
                ],
            ]
        ),
    }
)


def candidate_spec(candidate_id: str) -> CompactCandidateSpec:
    """Return a candidate spec, rejecting unknown experiment arms."""

    try:
        return CANDIDATE_SPECS[candidate_id]
    except KeyError as exc:
        raise ValueError(f"unknown compact observation candidate: {candidate_id!r}") from exc


def candidate_input_width(candidate_id: str) -> int:
    """Return the complete MLP input width for one compact candidate."""

    return candidate_spec(candidate_id).input_width


def _as_relational_batch(relational: np.ndarray[Any, Any]) -> tuple[np.ndarray[Any, Any], bool]:
    values = np.asarray(relational, dtype=np.float64)
    was_vector = values.ndim == 1
    if was_vector:
        values = values.reshape(1, -1)
    if values.ndim != 2 or values.shape[1] != F10_SOURCE_RELATIONAL_WIDTH:
        raise ValueError(
            f"relational input must have shape (17,) or (batch, 17), got {values.shape}"
        )
    if not np.isfinite(values).all():
        raise ValueError("relational input contains NaN or Inf")
    return values, was_vector


def encode_compact_relational(
    relational: np.ndarray[Any, Any], candidate_id: str
) -> np.ndarray[Any, Any]:
    """Apply the frozen groupwise transform without padding back to 17 dims."""

    spec = candidate_spec(candidate_id)
    values, was_vector = _as_relational_batch(relational)
    outputs: list[np.ndarray[Any, Any]] = []
    for group, (start, end) in GROUP_SLICES.items():
        source = values[:, start:end]
        width = spec.group_widths[group]
        if spec.group_modes[group] == "RAW":
            output = source
        elif spec.group_modes[group] == "LOCAL_PCA_FULL_RANK":
            mean = FROZEN_GROUP_MEANS[group]
            basis = FROZEN_GROUP_BASES[group][:width]
            output = (source - mean) @ basis.T
        else:  # pragma: no cover - specs are immutable module constants
            raise ValueError(f"unsupported compact transform mode: {spec.group_modes[group]!r}")
        if output.shape[1] != width:
            raise ValueError(f"{group} output width drifted: {output.shape[1]} != {width}")
        outputs.append(output)
    encoded = np.concatenate(outputs, axis=1).astype(np.float32, copy=False)
    if encoded.shape[1] != spec.relational_width or not np.isfinite(encoded).all():
        raise ValueError("compact relational output is malformed or non-finite")
    return encoded[0] if was_vector else encoded


def encode_compact_observation(
    observation: Mapping[str, Any], candidate_id: str, *, validate: bool = True
) -> np.ndarray[Any, Any]:
    """Encode one rules-visible V2 observation for a candidate arm."""

    if validate:
        validate_candidate_input(observation)
    base = encode_policy_observation(observation)
    raw_relational = build_candidate_relational_features(observation, validate=False)
    compact = encode_compact_relational(raw_relational, candidate_id)
    encoded = np.concatenate((base, compact), dtype=np.float32)
    spec = candidate_spec(candidate_id)
    if encoded.shape != (spec.input_width,) or not np.isfinite(encoded).all():
        raise ValueError("compact policy observation is malformed or non-finite")
    return encoded


def encode_compact_observations(
    observations: Sequence[Mapping[str, Any]], candidate_id: str, *, validate: bool = True
) -> np.ndarray[Any, Any]:
    """Encode a batch with the same scalar transform as the single-row path."""

    items = tuple(observations)
    spec = candidate_spec(candidate_id)
    if not items:
        return np.empty((0, spec.input_width), dtype=np.float32)
    if validate:
        for observation in items:
            validate_candidate_input(observation)
    base = np.stack([encode_policy_observation(item) for item in items]).astype(
        np.float32, copy=False
    )
    raw = np.stack([build_candidate_relational_features(item, validate=False) for item in items])
    compact = encode_compact_relational(raw, candidate_id)
    encoded = np.concatenate((base, compact), axis=1).astype(np.float32, copy=False)
    if encoded.shape != (len(items), spec.input_width) or not np.isfinite(encoded).all():
        raise ValueError("compact policy observation batch is malformed or non-finite")
    return encoded


def validate_compact_observation_vector(vector: np.ndarray[Any, Any], candidate_id: str) -> None:
    """Validate the fixed dtype and width expected by a candidate policy."""

    values = np.asarray(vector)
    expected = candidate_input_width(candidate_id)
    if values.shape != (expected,):
        raise ValueError(
            f"invalid compact observation shape {values.shape}, expected {(expected,)}"
        )
    if values.dtype != np.dtype(np.float32):
        raise ValueError(f"compact observation dtype must be float32, got {values.dtype}")
    if not np.isfinite(values).all():
        raise ValueError("compact observation contains NaN or Inf")


def build_compact_policy(config: PPOConfig, candidate_id: str) -> Any:
    """Build the candidate's otherwise-identical 128-128 shared MLP."""

    require_torch()
    config.validate()
    if config.hidden_dims != (128, 128):
        raise ValueError("F10 compact candidates require the 128-128 hidden network")
    return SharedActorCritic(
        candidate_input_width(candidate_id),
        ActionCodec.action_space_size,
        config.hidden_dims,
    )


def initialize_compact_from_v2(v2_model: Any, compact_model: Any, candidate_id: str) -> None:
    """Copy V2 parameters and zero only the candidate's new input columns."""

    torch = require_torch()
    expected_width = candidate_input_width(candidate_id)
    source = v2_model.state_dict()
    target = compact_model.state_dict()
    source_weight = source.get("trunk.0.weight")
    target_weight = target.get("trunk.0.weight")
    if source_weight is None or target_weight is None:
        raise ValueError("shared MLP first layer is missing")
    if source_weight.shape[1] != 447 or target_weight.shape[1] != expected_width:
        raise ValueError("unexpected V2/compact first-layer width")
    with torch.no_grad():
        for key, value in source.items():
            if key == "trunk.0.weight":
                target[key].zero_()
                target[key][:, :447].copy_(value)
            else:
                if target[key].shape != value.shape:
                    raise ValueError(f"V2/compact parameter shape mismatch for {key}")
                target[key].copy_(value)
        compact_model.load_state_dict(target)


def transfer_v2_optimizer_state(
    v2_optimizer: Any, compact_optimizer: Any, candidate_id: str
) -> None:
    """Transfer Adam state and zero-pad only the new first-layer columns."""

    torch = require_torch()
    expected_width = candidate_input_width(candidate_id)
    old_parameters = list(v2_optimizer.param_groups[0]["params"])
    new_parameters = list(compact_optimizer.param_groups[0]["params"])
    if len(old_parameters) != len(new_parameters):
        raise ValueError("V2/compact optimizer parameter counts differ")
    compact_optimizer.state.clear()
    for old_parameter, new_parameter in zip(old_parameters, new_parameters, strict=True):
        old_state = v2_optimizer.state.get(old_parameter)
        if old_state is None:
            continue
        new_state: dict[str, Any] = {}
        for name, value in old_state.items():
            if not isinstance(value, torch.Tensor):
                new_state[name] = value
            elif value.ndim == 0:
                new_state[name] = value.detach().clone()
            elif tuple(value.shape) == tuple(new_parameter.shape):
                new_state[name] = value.detach().clone()
            elif (
                old_parameter.ndim == 2
                and new_parameter.ndim == 2
                and old_parameter.shape[0] == new_parameter.shape[0]
                and old_parameter.shape[1] == 447
                and new_parameter.shape[1] == expected_width
            ):
                padded = torch.zeros_like(new_parameter, memory_format=torch.preserve_format)
                padded[:, :447].copy_(value)
                new_state[name] = padded
            else:
                raise ValueError(f"cannot transfer optimizer state {name} with shape {value.shape}")
        compact_optimizer.state[new_parameter] = new_state


def candidate_manifest() -> dict[str, Any]:
    """Return a JSON-safe manifest for report and execution handoff tooling."""

    return {
        "protocol": F10_COMPACT_CONTRACT_PROTOCOL,
        "candidate_schema_version": F10_CANDIDATE_SCHEMA_VERSION,
        "formal_observation_schema_version": OBSERVATION_SCHEMA_VERSION,
        "formal_v2_input_width": 447,
        "source_relational_width": F10_SOURCE_RELATIONAL_WIDTH,
        "reference_rows": F10_REFERENCE_ROWS,
        "reference_npy_sha256": F10_REFERENCE_NPY_SHA256,
        "reference_float64_sha256": F10_REFERENCE_FLOAT64_SHA256,
        "f8_3_diagnostic_digest": F10_F8_3_DIAGNOSTIC_DIGEST,
        "candidates": {
            spec.candidate_id: {
                "label": spec.label,
                "group_modes": dict(spec.group_modes),
                "group_widths": dict(spec.group_widths),
                "relational_width": spec.relational_width,
                "input_width": spec.input_width,
                "lossless_on_frozen_reference": True,
                "online_refit": False,
            }
            for spec in CANDIDATE_SPECS.values()
        },
    }


__all__ = [
    "C9_CANDIDATE_ID",
    "C11_CANDIDATE_ID",
    "CANDIDATE_IDS",
    "CANDIDATE_SPECS",
    "F10_CANDIDATE_SCHEMA_VERSION",
    "F10_COMPACT_CONTRACT_PROTOCOL",
    "F10_F8_3_DIAGNOSTIC_DIGEST",
    "F10_REFERENCE_FLOAT64_SHA256",
    "F10_REFERENCE_NPY_SHA256",
    "F10_REFERENCE_ROWS",
    "F10_SOURCE_RELATIONAL_WIDTH",
    "FROZEN_GROUP_BASES",
    "FROZEN_GROUP_MEANS",
    "GROUP_SLICES",
    "CompactCandidateSpec",
    "build_compact_policy",
    "candidate_input_width",
    "candidate_manifest",
    "candidate_spec",
    "encode_compact_observation",
    "encode_compact_observations",
    "encode_compact_relational",
    "initialize_compact_from_v2",
    "transfer_v2_optimizer_state",
    "validate_compact_observation_vector",
]
