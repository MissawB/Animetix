"""`CrossFrameAttentionProcessor` : l'ancrage inter-images délègue au processeur
d'ORIGINE de la couche, jamais à lui-même.

Le défaut qu'il garde : l'ancienne version appelait `attn.processor.__call__`,
or après `unet.set_attn_processor(proc)` ce `attn.processor` EST le processeur
inter-images. Chaque niveau reconcaténait l'image d'ancrage (la clé doublait
à chaque appel) jusqu'à saturer n'importe quel GPU -- « Tried to allocate
10.00 GiB » sur un L4 de 24 Go comme « 11.9 GiB » sur 8 Go (mesuré le
2026-09-12, traceback avec `image_gen_mixin.py:51` empilé sur lui-même).
FateZero n'a donc jamais pu rendre une vidéo, sur aucune carte.
"""

from unittest.mock import MagicMock

import torch
from adapters.inference.image_gen_mixin import CrossFrameAttentionProcessor


def _attn_wired_like_diffusers(processor):
    """Après `set_attn_processor`, la couche pointe sur le processeur posé."""
    attn = MagicMock()
    attn.processor = processor
    return attn


def test_self_attention_gets_the_anchor_frame_and_the_base_processor_runs_once():
    base = MagicMock(name="base_processor")
    processor = CrossFrameAttentionProcessor(base)
    attn = _attn_wired_like_diffusers(processor)
    batch, seq, ch = 3, 10, 32
    hidden = torch.randn(batch, seq, ch)

    processor(attn, hidden)

    base.assert_called_once()
    args = base.call_args.args
    assert args[0] is attn
    assert torch.equal(args[1], hidden)
    encoder = args[2]
    assert encoder.shape == (batch, seq * 2, ch)
    assert torch.equal(encoder[:, :seq, :], hidden)
    assert torch.equal(encoder[:, seq:, :], hidden[0:1].expand(batch, -1, -1))


def test_cross_attention_passes_the_text_embeddings_through_untouched():
    """Le texte (attn2) n'a pas d'« image d'ancrage » : il passe tel quel."""
    base = MagicMock(name="base_processor")
    processor = CrossFrameAttentionProcessor(base)
    attn = _attn_wired_like_diffusers(processor)
    hidden = torch.randn(2, 10, 32)
    text = torch.randn(2, 77, 32)

    processor(attn, hidden, text, None, temb=None)

    base.assert_called_once()
    assert base.call_args.args[2] is text
    assert base.call_args.kwargs == {"temb": None}


def test_does_not_recurse_into_itself_when_the_layer_points_back_to_it():
    """Le cas réel : `attn.processor` est le processeur inter-images lui-même.
    L'ancienne version récursait sans fin ; la clé doublait à chaque niveau."""
    calls: list[int] = []

    def base(attn, hidden_states, encoder_hidden_states, attention_mask, **kw):
        calls.append(encoder_hidden_states.shape[1])
        return hidden_states

    processor = CrossFrameAttentionProcessor(base)
    attn = _attn_wired_like_diffusers(processor)

    out = processor(attn, torch.randn(4, 8, 16))

    assert calls == [16], "un seul passage, une seule concaténation"
    assert out.shape == (4, 8, 16)


def test_refuses_to_wrap_itself():
    """Se donner soi-même pour base recréerait la récursion : refusé à la
    construction, pas découvert à la première vidéo."""
    import pytest

    base = MagicMock()
    outer = CrossFrameAttentionProcessor(base)
    with pytest.raises(ValueError):
        CrossFrameAttentionProcessor(outer)
