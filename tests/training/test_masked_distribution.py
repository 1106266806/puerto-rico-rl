import pytest

torch = pytest.importorskip("torch")

from puerto_rico.rl.ppo import masked_categorical, select_masked_action  # noqa: E402


def test_illegal_logits_are_never_sampled() -> None:
    logits = torch.tensor([[1.0, 100.0, -1.0]])
    mask = torch.tensor([[True, False, True]])
    distribution = masked_categorical(logits, mask)
    samples = distribution.sample((128,))
    assert bool(torch.all((samples == 0) | (samples == 2)))


def test_all_false_mask_is_a_hard_failure() -> None:
    with pytest.raises(ValueError, match="all-false"):
        masked_categorical(torch.zeros(3), torch.zeros(3, dtype=torch.bool))


def test_sampling_and_log_prob_share_the_masked_distribution() -> None:
    action, log_prob, entropy = select_masked_action(
        torch.tensor([0.0, 2.0, 1.0]), torch.tensor([True, False, True])
    )
    assert int(action) in (0, 2)
    assert torch.isfinite(log_prob)
    assert torch.isfinite(entropy)
