"""Complete typed-image hashing without reference-sharing-dependent pickle memo."""

import hashlib
import io
import pickle


def typed_digest(value):
    """Hash the complete canonical capture layout, including every typed leaf.

    Input is the fixed-order built-in image produced by the existing typed codec,
    not arbitrary dictionaries or live VM objects. Memo suppression makes equal
    images independent of Python alias sharing while preserving scalar types,
    tuple/list distinctions and floating-point bits. No field is excluded.
    """
    if tuple(value) != (
        "codec",
        "policy_id",
        "asset_manifest_sha256",
        "seat",
        "boundary",
        "queue_decision",
        "vm",
    ):
        raise ValueError("typed digest requires the canonical codec capture layout")
    stream = io.BytesIO()
    writer = pickle.Pickler(stream, protocol=5)
    writer.fast = True
    writer.dump(value)
    return hashlib.sha256(b"e6-complete-typed-image-v1\0" + stream.getvalue()).hexdigest()
