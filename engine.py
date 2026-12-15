import os
from prepare_models import ROOT, prepare, layer_config
from bert.normalization import normalize_document

TYPES = "ageism aporophobia body_shame capacitism lgbtphobia political racism religious_intolerance sexism xenophobia".split()
FIELDS = {
    1: "binary_label binary_score hate_probability binary_original_content_tokens binary_truncated_policy_b binary_model_repo binary_model_revision status inferred_at".split(),
    2: [
        "multilabel_labels",
        *["score_" + c for c in TYPES],
        "multilabel_original_content_tokens",
        "multilabel_truncated_policy_b",
        "multilabel_model_repo",
        "multilabel_model_revision",
        "multilabel_inferred_at",
        "multilabel_below_threshold",
    ],
    3: "layer3_label layer3_confidence layer3_probabilities layer3_decision layer3_protocol layer3_status layer3_inferred_at".split(),
    4: "layer4_labels layer4_details layer4_decision layer4_hypothesis_set layer4_model_revision layer4_status layer4_inferred_at".split(),
}


def load(layer, progress=print):
    path = prepare(layer, progress)
    progress("Carregando modelo")
    import torch

    device = os.getenv("RADAR_DEVICE", "auto")
    if device not in ("auto", "cpu", "cuda"):
        raise ValueError("RADAR_DEVICE deve ser auto, cpu ou cuda.")
    if device == "cuda" and not torch.cuda.is_available():
        raise RuntimeError(
            "CUDA indisponível. Verifique o driver e a instalação do PyTorch."
        )
    torch.set_num_threads(min(6, os.cpu_count() or 1))
    if layer <= 2:
        from bert.models import EnsembleClassifier, resolve_device

        key = "BINARY" if layer == 1 else "MULTILABEL"
        model = EnsembleClassifier(str(path), None, None, resolve_device(device), key)
        return model.classify
    from nli.models import Layer3Model, Layer4Model

    config = layer_config(layer)
    if layer == 3:
        model = Layer3Model(ROOT / "nli" / config["artifact_dir"], path, device)
        return lambda texts: model.predict(texts, 8)
    model = Layer4Model({**config, "model_id": str(path)}, device)
    return lambda texts: model.predict(texts, 16)


def result(layer, p, now):
    if layer <= 2:
        from bert import config as cfg

        key = "binary" if layer == 1 else "multilabel"
        tail = [
            p["original_content_tokens"],
            p["truncated_policy_b"],
            getattr(cfg, key.upper() + "_REPO_DEFAULT"),
            getattr(cfg, key.upper() + "_REVISION_DEFAULT"),
        ]
        if layer == 1:
            values = [
                p["label"],
                p["score"],
                p["hate_probability"],
                *tail,
                "ok",
                now,
            ]
        else:
            labels = p["labels"]
            scores = p["scores"]
            # Preserve every positive prediction. Break fallback ties in model order.
            selected = labels or [max(TYPES, key=scores.__getitem__)]
            values = [selected, *[scores[c] for c in TYPES], *tail, now, not labels]
    elif layer == 3:
        values = [
            p["label"],
            p["confidence"],
            p["probabilities"],
            p["decision"],
            p["protocol_id"],
            "ok",
            now,
        ]
    else:
        values = [
            p["labels"],
            p["details"],
            p["decision"],
            p["hypothesis_set_id"],
            p["model_revision"],
            "ok",
            now,
        ]
    return dict(zip(FIELDS[layer], values, strict=True))
